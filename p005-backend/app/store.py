"""Short SQL transactions. A scan never holds a DB connection while reading the web."""

import hashlib
import json
import math
import time
from pathlib import Path
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import make_url

from .network import now
from .types import Policy, Problem

meta = sa.MetaData()


def table(name, *columns):
    return sa.Table(name, meta, *columns)


def pk():
    return sa.Column("id", sa.String(255), primary_key=True)


def string(name, **kw):
    return sa.Column(name, sa.String(512), nullable=False, **kw)


def body(name="body"):
    return sa.Column(name, sa.JSON, nullable=False)


keys = table(
    "idempotency_keys",
    sa.Column("idempotency_key", sa.String(255), primary_key=True),
    string("digest"),
    string("owner"),
    string("state"),
    string("audit_id"),
    sa.Column("expires", sa.Float),
    sa.Column("response", sa.JSON),
)
audits = table(
    "audits",
    pk(),
    string("state"),
    string("created", index=True),
    string("domain", index=True),
    string("source"),
    body("request"),
    sa.Column("report", sa.JSON),
)
events = table(
    "audit_events",
    sa.Column("seq", sa.Integer, primary_key=True),
    string("audit_id", index=True),
    body(),
)
patches = table(
    "patches",
    sa.Column("audit_id", sa.String(255), primary_key=True),
    sa.Column("id", sa.String(80), primary_key=True),
    body(),
    sa.Column("current", sa.Text, nullable=False),
    sa.Column("staged", sa.Boolean, nullable=False),
    sa.Column("ignored", sa.Boolean, nullable=False),
)
approvals = table(
    "approvals",
    pk(),
    string("audit_id", index=True),
    string("created"),
    body(),
    body("bundle"),
)
policies = table("patrol_policies", pk(), body())
jobs = table(
    "patrol_jobs",
    pk(),
    string("state", index=True),
    body("request"),
    sa.Column("attempts", sa.Integer, nullable=False),
    sa.Column("due", sa.Float, nullable=False),
    string("reason"),
)
alerts = table(
    "patrol_alerts",
    pk(),
    string("audit_id"),
    string("domain"),
    string("created"),
    body(),
)


def unique(prefix):
    return prefix + "_" + uuid4().hex


def audit_id(key):
    return "audit_" + hashlib.sha256(("audit:" + key).encode()).hexdigest()[:32]


def canonical(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def not_found(code="AUDIT_NOT_FOUND"):
    return Problem(404, code, "未找到对应记录。")


class Store:
    def __init__(self, url):
        u = make_url(url)
        if u.drivername in ("postgres", "postgresql"):
            u = u.set(drivername="postgresql+psycopg")
        self.sqlite = u.get_backend_name() == "sqlite"
        if self.sqlite and u.database and u.database != ":memory:":
            Path(u.database).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.engine = sa.create_engine(
            u, connect_args={"timeout": 10} if self.sqlite else {}, pool_pre_ping=True
        )
        self.insert = sqlite.insert if self.sqlite else postgresql.insert
        meta.create_all(self.engine)
        with self.engine.begin() as c:
            c.execute(
                self.insert(policies)
                .values(id="main", body=Policy().model_dump())
                .on_conflict_do_nothing()
            )

    def claim(self, key, scope, request, aid, source):
        if not key or not key.strip() or len(key) > 250:
            raise Problem(
                400,
                "MISSING_IDEMPOTENCY_KEY",
                "请提供 1 至 250 个字符的 Idempotency-Key。",
            )
        digest, owner = canonical([scope, request]), unique("claim")
        with self.engine.begin() as c:
            where = keys.c.idempotency_key == key
            fresh = c.execute(
                self.insert(keys)
                .values(
                    idempotency_key=key,
                    digest=digest,
                    owner=owner,
                    state="IN_PROGRESS",
                    audit_id=aid,
                    expires=time.time() + 240,
                )
                .on_conflict_do_nothing()
            ).rowcount
            if not fresh:
                row = (
                    c.execute(sa.select(keys).where(where).with_for_update())
                    .mappings()
                    .one()
                )
                if row["digest"] != digest:
                    raise Problem(
                        422, "IDEMPOTENCY_KEY_REUSED", "相同幂等键绑定了不同的请求。"
                    )
                if row["state"] == "SUCCEEDED":
                    return None, row["response"]
                if row["state"] == "IN_PROGRESS" and row["expires"] > time.time():
                    raise Problem(
                        409,
                        "AUDIT_IN_FLIGHT",
                        "请求仍在执行。",
                        auditId=aid,
                        eventsUrl=f"/api/v1/audits/{aid}/events",
                    )
                c.execute(
                    keys.update()
                    .where(where)
                    .values(owner=owner, state="IN_PROGRESS", expires=time.time() + 240)
                )
            if scope == "create":
                stmt = self.insert(audits).values(
                    id=aid,
                    state="RUNNING",
                    created=now(),
                    domain=request["domain"],
                    source=source,
                    request=request,
                )
                c.execute(
                    stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={"state": "RUNNING", "created": now()},
                    )
                )
                c.execute(events.delete().where(events.c.audit_id == aid))
        return owner, None

    def event(self, aid, stage):
        with self.engine.begin() as c:
            c.execute(
                events.insert().values(
                    audit_id=aid, body={"stage": stage, "ts": now(), "auditId": aid}
                )
            )

    def finish_key(self, c, key, owner, response):
        count = c.execute(
            keys.update()
            .where(
                keys.c.idempotency_key == key,
                keys.c.owner == owner,
                keys.c.state == "IN_PROGRESS",
            )
            .values(state="SUCCEEDED", response=response)
        ).rowcount
        if not count:
            raise Problem(409, "AUDIT_IN_FLIGHT", "运行租约已变更。")

    def fail(self, key, owner, aid=None, trail=None):
        with self.engine.begin() as c:
            changed = c.execute(
                keys.update()
                .where(
                    keys.c.idempotency_key == key,
                    keys.c.owner == owner,
                    keys.c.state == "IN_PROGRESS",
                )
                .values(state="FAILED")
            ).rowcount
            if changed and aid:
                c.execute(
                    audits.update()
                    .where(audits.c.id == aid)
                    .values(state="FAILED", report=trail)
                )

    def save(self, report, key, owner, source):
        aid = report["id"]
        with self.engine.begin() as c:
            self.finish_key(c, key, owner, {"data": report})
            if source == "patrol":
                previous = c.execute(
                    sa.select(audits.c.report)
                    .where(
                        audits.c.domain == report["domain"], audits.c.state == "DONE"
                    )
                    .order_by(audits.c.created.desc(), audits.c.id.desc())
                    .limit(1)
                ).scalar()
                threshold = self.policy(c)["alertThreshold"]

                def denied(r):
                    return {
                        call["ua"]
                        for call in r["auditTrail"]["toolCalls"]
                        if call["status"] == 403
                    }

                reasons = []
                if report["overallScore"] < threshold and (
                    not previous or previous["overallScore"] >= threshold
                ):
                    reasons.append("SCORE_BELOW_THRESHOLD")
                if denied(report) - (denied(previous) if previous else set()):
                    reasons.append("NEW_HTTP_403")
                if reasons:
                    c.execute(
                        alerts.insert().values(
                            id=unique("alert"),
                            audit_id=aid,
                            domain=report["domain"],
                            created=now(),
                            body=reasons,
                        )
                    )
            c.execute(
                audits.update()
                .where(audits.c.id == aid)
                .values(report=report, state="DONE", domain=report["domain"])
            )
            for p in report["patches"]:
                c.execute(
                    patches.insert().values(
                        audit_id=aid,
                        id=p["patchId"],
                        body=p,
                        current=p["currentContent"],
                        staged=p["staged"],
                        ignored=p["ignored"],
                    )
                )

    def detail(self, c, aid):
        row = c.execute(
            sa.select(audits.c.state, audits.c.report).where(audits.c.id == aid)
        ).one_or_none()
        if not row:
            raise not_found()
        if row.state != "DONE":
            if row.state == "FAILED":
                raise Problem(
                    409, "AUDIT_FAILED", "体检未完成，可用原幂等键重试。", auditId=aid
                )
            raise Problem(409, "AUDIT_IN_FLIGHT", "体检仍在执行。", auditId=aid)
        report = row.report
        report["patches"] = [
            self.patch_view(p)
            for p in c.execute(
                sa.select(patches)
                .where(patches.c.audit_id == aid)
                .order_by(patches.c.id)
            ).mappings()
        ]
        report["auditTrail"]["approvals"] = list(
            c.execute(
                sa.select(approvals.c.body)
                .where(approvals.c.audit_id == aid)
                .order_by(approvals.c.created.desc(), approvals.c.id.desc())
            ).scalars()
        )
        return report

    @staticmethod
    def patch_view(row):
        return {
            **row["body"],
            "currentContent": row["current"],
            "staged": row["staged"],
            "ignored": row["ignored"],
        }

    def edit(self, aid, pid, edit):
        with self.engine.begin() as c:
            if not c.scalar(sa.select(audits.c.id).where(audits.c.id == aid)):
                raise not_found()
            match = (patches.c.audit_id == aid) & (patches.c.id == pid)
            row = c.execute(sa.select(patches).where(match)).mappings().one_or_none()
            if not row:
                raise not_found("PATCH_NOT_FOUND")
            values = edit.model_dump(exclude_unset=True)
            revert = values.pop("revertToDefault", False)
            if "currentContent" in values:
                values["current"] = values.pop("currentContent")
            if revert:
                values["current"] = row["body"]["defaultContent"]
            if values:
                row = (
                    c.execute(
                        patches.update()
                        .where(match)
                        .values(**values)
                        .returning(patches)
                    )
                    .mappings()
                    .one()
                )
            return self.patch_view(row)

    def policy(self, c):
        return c.scalar(sa.select(policies.c.body).where(policies.c.id == "main"))

    def list_reports(self, page, size):
        with self.engine.connect() as c:
            match = audits.c.state == "DONE"
            count = c.scalar(
                sa.select(sa.func.count()).select_from(audits).where(match)
            )
            ids = c.execute(
                sa.select(audits.c.id)
                .where(match)
                .order_by(audits.c.created.desc(), audits.c.id.desc())
                .offset((page - 1) * size)
                .limit(size)
            ).scalars()
            return {
                "data": [self.detail(c, i) for i in ids],
                "pagination": {
                    "page": page,
                    "pageSize": size,
                    "totalItems": count,
                    "totalPages": math.ceil(count / size),
                },
            }
