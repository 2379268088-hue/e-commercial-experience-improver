import asyncio
import base64
import hmac
import json
import logging
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import sqlalchemy as sa
from dotenv import load_dotenv
from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from .analysis import csv_text, dump, provider
from .network import Fetcher, SitePacer, now, target
from .patrol import enqueue, worker
from .service import Auditor
from .store import Store, alerts, approvals, audits, events, not_found, policies, unique
from .types import (
    RULESET,
    ApprovalInput,
    AuditInput,
    Edit,
    Envelope,
    History,
    Patch,
    Policy,
    Problem,
    Receipt,
    Report,
)

PREFIX = "/api/v1"
log = logging.getLogger(__name__)


def create_app(
    db_url=None, *, fetch_factory=Fetcher, model_factory=provider, start_worker=True
):
    @asynccontextmanager
    async def lifespan(app):
        load_dotenv(".env", override=False)
        store = Store(
            db_url
            or os.getenv("DATABASE_URL")
            or "sqlite:///./data/ece_improver.sqlite3"
        )
        auditor = Auditor(store, SitePacer(), fetch_factory, model_factory)
        app.state.store, app.state.auditor = store, auditor
        task = asyncio.create_task(worker(store, auditor)) if start_worker else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            store.engine.dispose()

    app = FastAPI(title="E-commercial experience improver", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:4173", "http://localhost:4173"],
        allow_origin_regex=r"http://(?:localhost|127\.0\.0\.1)(?::\d+)?",
        allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "Idempotency-Key", "Last-Event-ID"],
        expose_headers=["Content-Disposition"],
    )

    @app.exception_handler(Problem)
    async def problem(_, exc):
        return JSONResponse(exc.body, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        fields = [".".join(map(str, e["loc"])) for e in exc.errors()]
        error = Problem(
            422, "VALIDATION_ERROR", "请求参数不符合接口约定。", fields=fields
        )
        return JSONResponse(error.body, status_code=error.status)

    @app.exception_handler(HTTPException)
    async def http_error(_, exc):
        return JSONResponse(
            Problem(exc.status_code, "HTTP_ERROR", str(exc.detail)).body,
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def internal(_, exc):
        log.exception("Unexpected application error")
        return JSONResponse(
            Problem(500, "INTERNAL_ERROR", "后端处理失败，请检查服务日志。").body,
            status_code=500,
        )

    @app.get(PREFIX + "/health")
    async def health():
        return {
            "status": "ok",
            "service": "e-commercial-experience-improver",
            "rulesetVersion": RULESET,
        }

    @app.post(PREFIX + "/audits", status_code=201, response_model=Envelope[Report])
    async def create(req: AuditInput, idempotency_key: str | None = Header(None)):
        return await app.state.auditor.run(req, idempotency_key)

    @app.get(PREFIX + "/audits", response_model=History)
    async def history(
        page: int = Query(1, ge=1, le=10000000), pageSize: int = Query(20, ge=1, le=100)
    ):
        return app.state.store.list_reports(page, pageSize)

    @app.get(PREFIX + "/audits/{aid}", response_model=Envelope[Report])
    async def detail(aid: str):
        store = app.state.store
        with store.engine.connect() as c:
            return {"data": store.detail(c, aid)}

    @app.get(PREFIX + "/audits/{aid}/events")
    async def stream(aid: str, request: Request, last_event_id: int = Header(0, ge=0)):
        engine = app.state.store.engine
        with engine.connect() as c:
            if not c.scalar(sa.select(audits.c.id).where(audits.c.id == aid)):
                raise not_found()

        async def generate():
            cursor = last_event_id
            while not await request.is_disconnected():
                with engine.connect() as c:
                    state = c.scalar(
                        sa.select(audits.c.state).where(audits.c.id == aid)
                    )
                    rows = c.execute(
                        sa.select(events.c.seq, events.c.body)
                        .where(events.c.audit_id == aid, events.c.seq > cursor)
                        .order_by(events.c.seq)
                    ).all()
                for seq, data in rows:
                    cursor = seq
                    yield f"id: {seq}\nevent: {data['stage']}\ndata: {json.dumps(data)}\n\n"
                if state != "RUNNING":
                    if state == "FAILED":
                        yield 'event: error\ndata: {"code":"AUDIT_FAILED"}\n\n'
                    break
                await asyncio.sleep(0.4)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.patch(PREFIX + "/audits/{aid}/patches/{pid}", response_model=Envelope[Patch])
    async def edit(aid: str, pid: str, body: Edit):
        return {"data": app.state.store.edit(aid, pid, body)}

    @app.post(
        PREFIX + "/audits/{aid}/approvals",
        status_code=201,
        response_model=Envelope[Receipt],
    )
    async def approve(
        aid: str, body: ApprovalInput, idempotency_key: str | None = Header(None)
    ):
        store = app.state.store
        key = idempotency_key
        owner, cached = store.claim(
            key, "approve:" + aid, body.model_dump(), aid, "approval"
        )
        if cached:
            return cached
        try:
            with store.engine.begin() as c:
                report = store.detail(c, aid)
                if not body.patches:
                    raise Problem(422, "EMPTY_APPROVAL_SET", "至少选择一个补丁。")
                known = {p["patchId"]: p for p in report["patches"]}
                ids = {p.patchId for p in body.patches}
                if (
                    target(body.domain, input_domain=True).host != report["domain"]
                    or len(ids) != len(body.patches)
                    or any(
                        p.patchId not in known
                        or any(
                            getattr(p, k) != known[p.patchId][k]
                            for k in ("artifactType", "targetFileOrLocation")
                        )
                        for p in body.patches
                    )
                ):
                    raise Problem(
                        422,
                        "INVALID_APPROVAL_SET",
                        "请核对体检域名、补丁编号、类型与目标位置。",
                    )
                receipt = Receipt(
                    approvalId=unique("appr"),
                    auditId=aid,
                    approvedAt=now(),
                    idempotencyKey=key,
                    approvedPatchCount=len(ids),
                    operatorNote=body.operatorNote,
                ).model_dump()
                archive = {
                    "receipt": receipt,
                    "domain": report["domain"],
                    "patches": [p.model_dump() for p in body.patches],
                }
                c.execute(
                    approvals.insert().values(
                        id=receipt["approvalId"],
                        audit_id=aid,
                        created=receipt["approvedAt"],
                        body=receipt,
                        bundle=archive,
                    )
                )
                result = {"data": receipt}
                store.finish_key(c, key, owner, result)
                return result
        except BaseException:
            store.fail(key, owner)
            raise

    @app.get(PREFIX + "/audits/{aid}/exports/{approval_id}.{ext}")
    async def export(aid: str, approval_id: str, ext: str):
        with app.state.store.engine.connect() as c:
            archive = c.scalar(
                sa.select(approvals.c.bundle).where(
                    approvals.c.id == approval_id, approvals.c.audit_id == aid
                )
            )
        if not archive or ext not in ("json", "csv"):
            raise not_found("EXPORT_NOT_FOUND")
        if ext == "csv":
            columns = ["patchId", "artifactType", "targetFileOrLocation", "content"]
            content = "\ufeff" + csv_text(
                [columns] + [[p[k] for k in columns] for p in archive["patches"]]
            )
        else:
            content = dump(archive)
        return Response(
            content,
            media_type="application/json" if ext == "json" else "text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{archive["receipt"]["approvalId"]}.{ext}"'
            },
        )

    @app.get(PREFIX + "/patrol-policies")
    async def policy():
        store = app.state.store
        with store.engine.connect() as c:
            return {"data": store.policy(c)}

    @app.put(PREFIX + "/patrol-policies")
    async def set_policy(body: Policy):
        value = {**body.model_dump(), "updatedAt": now()}
        with app.state.store.engine.begin() as c:
            c.execute(
                policies.update().where(policies.c.id == "main").values(body=value)
            )
        return {"data": value}

    @app.get(PREFIX + "/patrol-alerts")
    async def get_alerts(limit: int = Query(50, ge=1, le=100)):
        with app.state.store.engine.connect() as c:
            return {
                "data": [
                    {
                        "auditId": r.audit_id,
                        "domain": r.domain,
                        "ts": r.created,
                        "reasons": r.body,
                    }
                    for r in c.execute(
                        sa.select(alerts).order_by(alerts.c.created.desc()).limit(limit)
                    )
                ]
            }

    @app.post(PREFIX + "/webhooks/shopify/products-update", status_code=202)
    async def webhook(request: Request):
        secret = os.getenv("SHOPIFY_WEBHOOK_SECRET")
        if not secret:
            raise Problem(401, "INVALID_WEBHOOK_SIGNATURE", "尚未配置 Webhook 签名。")
        payload = bytearray()
        async for chunk in request.stream():
            payload.extend(chunk)
            if len(payload) > 2_000_000:
                raise Problem(413, "PAYLOAD_TOO_LARGE", "Webhook 超过大小上限。")
        signature = request.headers.get("X-Shopify-Hmac-Sha256", "")
        expected = base64.b64encode(hmac.digest(secret.encode(), payload, "sha256"))
        if not hmac.compare_digest(expected, signature.encode()):
            raise Problem(401, "INVALID_WEBHOOK_SIGNATURE", "Shopify 签名校验失败。")
        store = app.state.store
        with store.engine.begin() as c:
            if not store.policy(c)["enabled"]:
                return {"data": {"queued": False, "reason": "PATROL_DISABLED"}}
            # Shopify authenticates the body, not the shop-domain header. Bind the tenant
            # locally instead of taking an arbitrary scan target from that header.
            declared = request.headers.get("X-Shopify-Shop-Domain", "").lower()
            shop = os.getenv("SHOPIFY_WEBHOOK_SHOP_DOMAIN", "").strip().lower()
            enrolled = list(
                c.execute(
                    sa.select(audits.c.domain, audits.c.request)
                    .where(audits.c.state == "DONE", audits.c.source == "manual")
                    .order_by(audits.c.created.desc())
                ).all()
            )
            shops = {}
            for domain, req in enrolled:
                if req["platform"] == "SHOPIFY":
                    shops.setdefault(domain, req)
            if not shop and len(shops) == 1:
                shop = next(iter(shops))
            domain = os.getenv("SHOPIFY_STOREFRONT_DOMAIN", "").strip().lower() or shop
            if not shop or declared != shop or domain not in shops:
                raise Problem(
                    422, "UNKNOWN_SHOP", "请绑定 Webhook 店铺并先完成一次手动体检。"
                )
            # The immutable signed product ID and updated_at distinguish deliveries.
            try:
                product = json.loads(payload)
                product_id = product["id"]
                updated = product["updated_at"]
                if (
                    type(product_id) is not int
                    or not isinstance(updated, str)
                    or not updated
                ):
                    raise ValueError
            except (TypeError, KeyError, ValueError):
                raise Problem(
                    422, "INVALID_WEBHOOK_EVENT", "商品更新事件缺少 id 或 updated_at。"
                ) from None
            jid = enqueue(
                store,
                c,
                f"webhook:{shop}:{product_id}:{updated}",
                shops[domain],
                "webhook",
            )
            return {"data": {"queued": True, "jobId": jid}}

    @app.api_route(
        PREFIX + "/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    async def unknown_api(rest: str):
        raise not_found("ENDPOINT_NOT_FOUND")

    public_dir = Path(__file__).resolve().parents[2] / "public"
    if public_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(public_dir), html=True), name="public")

    return app


app = create_app()
