"""Persistent single-worker queue for webhook and interval-based rechecks."""

import asyncio
import hashlib
import logging
import time

import sqlalchemy as sa

from .store import audits, jobs
from .types import AuditInput

logger = logging.getLogger(__name__)


def enqueue(store, c, identity, req, reason):
    jid = hashlib.sha256(identity.encode()).hexdigest()
    c.execute(
        store.insert(jobs)
        .values(
            id=jid,
            state="QUEUED",
            request=req,
            attempts=0,
            due=time.time(),
            reason=reason,
        )
        .on_conflict_do_nothing()
    )
    return jid


def schedule(store, c, policy):
    if policy["cadence"] == "WEBHOOK_ONLY":
        return
    seconds = 86400 if policy["cadence"] == "DAILY_PRE_BFCM" else 7 * 86400
    # Look up the most recent completed run for each manually enrolled store.
    recent = (
        sa.select(audits.c.domain, sa.func.max(audits.c.created).label("last"))
        .where(audits.c.state == "DONE")
        .group_by(audits.c.domain)
        .subquery()
    )
    from datetime import UTC, datetime

    cutoff = datetime.fromtimestamp(time.time() - seconds, UTC).isoformat(
        timespec="milliseconds"
    )
    due = (
        sa.select(audits.c.domain, audits.c.request, recent.c.last)
        .join(
            recent,
            (audits.c.domain == recent.c.domain) & (audits.c.created == recent.c.last),
        )
        .where(recent.c.last <= cutoff)
    )
    for domain, req, last in c.execute(due):
        enqueue(store, c, "timer:" + domain + ":" + last, req, "timer")


async def tick(store, auditor):
    with store.engine.begin() as c:
        policy = store.policy(c)
        if not policy["enabled"]:
            return False
        schedule(store, c, policy)
        # A claim carries a lease long enough for the scanner's hard timeout.
        ready = jobs.c.state.in_(["QUEUED", "RUNNING"]) & (jobs.c.due <= time.time())
        row = (
            c.execute(sa.select(jobs).where(ready).order_by(jobs.c.due).limit(1))
            .mappings()
            .first()
        )
        if not row:
            return False
        claimed = c.execute(
            jobs.update()
            .where(jobs.c.id == row["id"], ready)
            .values(
                state="RUNNING", attempts=jobs.c.attempts + 1, due=time.time() + 260
            )
        ).rowcount
        if not claimed:
            return False
    try:
        await auditor.run(
            AuditInput.model_validate(row["request"]), "patrol:" + row["id"], "patrol"
        )
        state = "DONE"
    except Exception:
        state = "FAILED" if row["attempts"] >= 2 else "QUEUED"
        logger.exception("Patrol run failed for job %s", row["id"])
    with store.engine.begin() as c:
        c.execute(
            jobs.update()
            .where(jobs.c.id == row["id"])
            .values(state=state, due=time.time() + 30 * (row["attempts"] + 1))
        )
    return True


async def worker(store, auditor):
    while True:
        try:
            worked = await tick(store, auditor)
        except Exception:
            logger.exception("Patrol worker tick failed")
            worked = False
        await asyncio.sleep(0.5 if worked else 10)
