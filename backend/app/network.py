"""Public origin selection, DNS pinning, read-only transport and request evidence."""

import asyncio
import socket
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit

import httpx

from .types import Call, Problem

AUDITOR = "ECEImprover/1.4 (read-only storefront inspection)"
IMAGE_CDNS = (
    "cdn.shopify.com",
    "shopifycdn.com",
    "i0.wp.com",
    "i1.wp.com",
    "i2.wp.com",
)
ALLOWED_IMAGE_TYPES = {
    "image/png": "image/png",
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
    "image/webp": "image/webp",
    "image/gif": "image/gif",
}
TRANSITION = tuple(
    map(ip_network, ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32"))
)
FAKE_IP_NET = ip_network("198.18.0.0/15")


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def invalid():
    return Problem(
        422,
        "INVALID_TARGET_DOMAIN",
        "只支持公开 HTTP(S) 店铺，目标地址未通过安全校验。",
    )


def target(raw, *, input_domain=False):
    raw = raw.strip()
    if not raw or "\\" in raw or any(ord(c) <= 32 or ord(c) == 127 for c in raw):
        raise invalid()
    if input_domain and "://" not in raw:
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
        url = httpx.URL(raw)
        host = url.raw_host.decode().lower().rstrip(".")
        if (
            url.scheme not in ("http", "https")
            or not host
            or "@" in parts.netloc
            or "%" in host
            or url.port not in (None, 80, 443)
            or host.split(".")[-1] in ("localhost", "local", "internal", "onion")
        ):
            raise invalid()
        try:
            addr = ip_address(host)
        except ValueError:
            if "." not in host or len(host) > 253:
                raise invalid()
        else:
            public(addr)
        return url.copy_with(host=host, fragment=None)
    except (ValueError, UnicodeError, httpx.InvalidURL):
        raise invalid() from None


def public(addr):
    if (
        not addr.is_global
        or addr.is_multicast
        or addr.is_reserved
        or getattr(addr, "ipv4_mapped", None)
        or any(addr in n for n in TRANSITION)
    ):
        raise invalid()


async def _doh_addresses(host: str):
    """Resolve true public A records via 1.1.1.1 DoH when local OS DNS uses TUN Fake-IP."""
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=4) as client:
            resp = await client.get(
                "https://1.1.1.1/dns-query",
                params={"name": host, "type": "A"},
                headers={"Accept": "application/dns-json"},
            )
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError):
        return []
    result = []
    for ans in data.get("Answer") or []:
        if isinstance(ans, dict) and ans.get("type") in (1, 28):
            try:
                result.append(ip_address(ans["data"]))
            except ValueError:
                continue
    return result


async def resolve(url):
    records = await asyncio.get_running_loop().getaddrinfo(
        url.raw_host.decode(),
        url.port or (443 if url.scheme == "https" else 80),
        type=socket.SOCK_STREAM,
    )
    addresses = [ip_address(r[4][0]) for r in records]
    if not addresses:
        raise OSError("empty DNS response")
    if all(addr in FAKE_IP_NET for addr in addresses):
        doh = await _doh_addresses(url.raw_host.decode())
        if doh:
            addresses = doh
    for addr in addresses:
        try:
            public(addr)
        except Problem:
            raise Problem(
                422,
                "INVALID_TARGET_DOMAIN",
                "店铺域名解析到了非公网地址。请检查系统 DNS 或代理的地址映射。",
                host=url.host,
                reason="NON_PUBLIC_DNS",
            ) from None
    return str(addresses[0])


class SitePacer:
    """One process-wide start slot per store, shared by interactive and patrol scans."""

    def __init__(self):
        self.slots = {}

    async def wait(self, host):
        host = host.removeprefix("www.")
        while True:
            clock = time.monotonic()
            wait = self.slots.get(host, 0) - clock
            if wait <= 0:
                self.slots[host] = clock + 0.5
                if len(self.slots) > 1024:
                    self.slots = {k: v for k, v in self.slots.items() if v > clock}
                return
            await asyncio.sleep(wait)


@dataclass
class Page:
    url: str
    status: int = 0
    text: str = ""
    headers: dict = field(default_factory=dict)
    ms: int = 0
    note: str = ""

    @property
    def blocked(self):
        hard_markers = (
            "cf-chl-",
            "/cdn-cgi/challenge-platform/",
            "<title>just a moment",
            "verify you are human",
        )
        captcha_widgets = ("g-recaptcha-response", "h-captcha-response")
        head = self.text[:64000].lower()
        return (
            self.status in (401, 403, 429, 503)
            or self.headers.get("cf-mitigated") == "challenge"
            or any(marker in head for marker in hard_markers)
            or (len(self.text) < 16000 and any(w in head for w in captcha_widgets))
        )

    @property
    def ok(self):
        return 200 <= self.status < 300 and not self.blocked and not self.note


class Fetcher:
    def __init__(self, origin, pacer, *, transport=None, resolver=resolve):
        self.origin = target(str(origin))
        self.pacer = pacer
        self.transport = transport
        self.resolver = resolver
        self.calls = []
        self.bytes_left = 24 * 1024 * 1024

    async def get(self, path, ua=AUDITOR, *, allow_redirect=None):
        url = target(str(self.origin.join(path)))
        for hop in range(5):
            if url.host.removeprefix("www.") != self.origin.host.removeprefix("www."):
                return Page(str(url), note="跨店链接未跟随")
            if hop and (
                url.query
                or any(
                    word in url.path.casefold().split("/")
                    for word in (
                        "cart",
                        "checkout",
                        "account",
                        "admin",
                        "wp-admin",
                        "logout",
                        "orders",
                        "add-to-cart",
                    )
                )
            ):
                return Page(str(url), note="跳转超出只读采集范围")
            if hop and allow_redirect and not allow_redirect(str(url)):
                return Page(str(url), note="robots.txt 禁止跳转")
            if self.bytes_left <= 0:
                return Page(str(url), note="已用完下载预算")
            stamp, start = now(), time.monotonic()
            page = Page(str(url))
            try:
                async with asyncio.timeout(8):
                    addr = await self.resolver(url)
                    await self.pacer.wait(url.host)
                    # An isolated pool prevents sharing TLS connections between names.
                    async with httpx.AsyncClient(
                        transport=self.transport,
                        trust_env=False,
                        timeout=5,
                        follow_redirects=False,
                    ) as client:
                        headers = {
                            "Host": url.netloc.decode(),
                            "User-Agent": ua,
                            "Accept-Encoding": "identity",
                        }
                        pinned = url.copy_with(host=addr)
                        async with client.stream(
                            "GET",
                            pinned,
                            headers=headers,
                            extensions={"sni_hostname": url.raw_host.decode()},
                        ) as response:
                            page.status = response.status_code
                            page.headers = dict(response.headers)
                            if response.is_redirect:
                                pass
                            elif (
                                response.headers.get("content-encoding", "identity")
                                != "identity"
                            ):
                                page.note = "收到未请求的压缩编码"
                            else:
                                buf = bytearray()
                                async for chunk in response.aiter_raw(chunk_size=16384):
                                    self.bytes_left -= len(chunk)
                                    if (
                                        len(buf) + len(chunk) > 2_000_000
                                        or self.bytes_left < 0
                                    ):
                                        page.note = "响应超过采集预算"
                                        break
                                    buf.extend(chunk)
                                if not page.note:
                                    page.text = buf.decode("utf-8", errors="replace")
            except (httpx.HTTPError, OSError, TimeoutError) as error:
                page.note = type(error).__name__
            finally:
                page.ms = round((time.monotonic() - start) * 1000)
                self.calls.append(
                    Call(
                        ts=stamp,
                        method="GET",
                        target=str(url),
                        ua=ua,
                        status=page.status,
                        durationMs=page.ms,
                        note=page.note,
                    )
                )
            if page.status not in (301, 302, 303, 307, 308) or not page.headers.get(
                "location"
            ):
                return page
            url = target(str(url.join(page.headers["location"])))
        return Page(str(url), note="重定向过多")

    def _allowed_asset_host(self, host: str) -> bool:
        h = host.removeprefix("www.")
        base = self.origin.host.removeprefix("www.")
        if h == base or h.endswith("." + base):
            return True
        return any(h == cdn or h.endswith("." + cdn) for cdn in IMAGE_CDNS)

    async def get_bytes(self, raw_url: str, ua: str = AUDITOR, *, max_bytes: int = 1_500_000):
        """Read-only, SSRF-pinned binary image fetch for multimodal inspection."""
        try:
            url = target(str(self.origin.join(raw_url)))
        except Problem:
            return None, "", "无效图片地址"
        for hop in range(3):
            if not self._allowed_asset_host(url.host):
                return None, "", "跨站图片未跟随"
            if self.bytes_left <= 0:
                return None, "", "已用完下载预算"
            stamp, start = now(), time.monotonic()
            status, note = 0, ""
            try:
                async with asyncio.timeout(10):
                    addr = await self.resolver(url)
                    await self.pacer.wait(url.host)
                    async with httpx.AsyncClient(
                        transport=self.transport,
                        trust_env=False,
                        timeout=6,
                        follow_redirects=False,
                    ) as client:
                        headers = {
                            "Host": url.netloc.decode(),
                            "User-Agent": ua,
                            "Accept": "image/png,image/jpeg,image/webp,image/gif;q=0.9",
                            "Accept-Encoding": "identity",
                        }
                        pinned = url.copy_with(host=addr)
                        async with client.stream(
                            "GET",
                            pinned,
                            headers=headers,
                            extensions={"sni_hostname": url.raw_host.decode()},
                        ) as response:
                            status = response.status_code
                            if response.is_redirect and response.headers.get("location"):
                                loc = response.headers["location"]
                                self.calls.append(
                                    Call(
                                        ts=stamp,
                                        method="GET",
                                        target=str(url),
                                        ua=ua,
                                        status=status,
                                        durationMs=round((time.monotonic() - start) * 1000),
                                        note="redirect",
                                    )
                                )
                                url = target(str(url.join(loc)))
                                continue
                            ctype = response.headers.get("content-type", "").split(";")[0].strip().lower()
                            media = ALLOWED_IMAGE_TYPES.get(ctype)
                            if not (200 <= status < 300) or not media:
                                note = f"非支持图片类型 ({ctype or status})"
                                return None, "", note
                            buf = bytearray()
                            async for chunk in response.aiter_raw(chunk_size=16384):
                                self.bytes_left -= len(chunk)
                                if len(buf) + len(chunk) > max_bytes or self.bytes_left < 0:
                                    note = "图片超过体积上限"
                                    return None, "", note
                                buf.extend(chunk)
                            return bytes(buf), media, ""
            except (httpx.HTTPError, OSError, TimeoutError, Problem) as error:
                note = type(error).__name__
                return None, "", note
            finally:
                if not (status in (301, 302, 303, 307, 308) and not note):
                    self.calls.append(
                        Call(
                            ts=stamp,
                            method="GET",
                            target=str(url),
                            ua=ua,
                            status=status,
                            durationMs=round((time.monotonic() - start) * 1000),
                            note=note,
                        )
                    )
        return None, "", "图片重定向过多"
