import asyncio
import base64
import hmac
import threading
from concurrent.futures import ThreadPoolExecutor

import sqlalchemy as sa
from conftest import BASE, REQ, FixtureFetcher, approval, create
from fastapi.testclient import TestClient

from app.main import create_app
from app.patrol import tick
from app.store import alerts, audits, jobs
from app.types import Report


def test_complete_report_replay_and_history(setup):
    c, _, db = setup
    res = create(c)
    assert res.status_code == 201, res.text
    report = Report.model_validate(res.json()["data"])
    assert report.scannedSkuCount == 2 and len(report.dimensions) == 4
    assert report.overallScore == round(
        sum(d.weight * d.score for d in report.dimensions) / 100
    )
    assert len(report.buyerIntents) == 2 and all(
        len(x.agents) == 4 for x in report.buyerIntents
    )
    assert [(a.outcome, a.httpStatus) for a in report.buyerIntents[0].agents] == [
        ("BLOCKED", 403),
        ("PASSED", 200),
        ("SKIPPED", 200),
        ("BLOCKED", 0),
    ]
    assert "0 / 3" in report.buyerIntents[0].agents[0].parsedFields
    assert (
        len(report.auditTrail.promptHash) == 71
        and report.auditTrail.modelVersion == "deterministic-template-v1"
    )
    assert report.auditTrail.ipiGuardrailStatus.startswith("INTERCEPTED_")
    assert {p.artifactType for p in report.patches} == {
        "SECURITY_SANITIZER",
        "SHOPIFY_CSV",
        "WAF_EXPRESSION",
        "JSON_LD",
        "PROTOCOL_MANIFEST",
    }
    assert create(c).json() == res.json()
    assert (
        create(c, body={**REQ, "maxSkus": 4}).json()["error"]["code"]
        == "IDEMPOTENCY_KEY_REUSED"
    )
    url = BASE + "/audits/" + report.id
    stream = c.get(url + "/events")
    assert stream.headers["content-type"].startswith("text/event-stream")
    assert [
        line[7:] for line in stream.text.splitlines() if line.startswith("event: ")
    ] == ["WAF_PROBE", "SCHEMA_EXTRACT", "AGENT_SIMULATION", "PATCH_SYNTHESIS"]
    assert c.get(BASE + "/audits?page=2&pageSize=1").json() == {
        "data": [],
        "pagination": {"page": 2, "pageSize": 1, "totalItems": 1, "totalPages": 1},
    }
    with TestClient(create_app(db, start_worker=False)) as reopened:
        assert reopened.get(url).json() == res.json()
    assert (
        create(c, "woo", {**REQ, "platform": "WOOCOMMERCE", "maxSkus": 1}).json()[
            "data"
        ]["scannedSkuCount"]
        == 1
    )


def test_approval_snapshot_and_revert(setup):
    c, _, _ = setup
    r = create(c).json()["data"]
    patch = r["patches"][0]
    url = BASE + "/audits/" + r["id"]
    purl = url + "/patches/" + patch["patchId"]
    assert (
        c.patch(purl, json={"currentContent": "edited", "staged": False}).json()[
            "data"
        ]["currentContent"]
        == "edited"
    )
    assert not c.patch(purl, json={"ignored": True}).json()["data"]["staged"]
    assert (
        c.patch(purl, json={"revertToDefault": True}).json()["data"]["currentContent"]
        == patch["defaultContent"]
    )
    body = approval(r)
    url2 = url + "/approvals"
    result = c.post(url2, json=body, headers={"Idempotency-Key": "approve"})
    assert result.status_code == 201
    receipt = result.json()["data"]
    assert receipt["writeBackExecuted"] is False
    assert (
        c.post(url2, json=body, headers={"Idempotency-Key": "approve"}).json()
        == result.json()
    )
    assert (
        c.post(
            url2,
            json={**body, "operatorNote": "other"},
            headers={"Idempotency-Key": "approve"},
        ).status_code
        == 422
    )
    assert c.get(url).json()["data"]["auditTrail"]["approvals"] == [receipt]
    c.patch(purl, json={"currentContent": "later"})
    archive = url + "/exports/" + receipt["approvalId"]
    assert c.get(archive + ".json").json()["patches"] == body["patches"]
    assert "本地编辑内容" in c.get(archive + ".csv").text
    assert (
        c.post(
            url2, json={**body, "patches": []}, headers={"Idempotency-Key": "empty"}
        ).json()["error"]["code"]
        == "EMPTY_APPROVAL_SET"
    )
    assert c.post(url2, json=body).status_code == 400
    assert create(c).json()["data"]["auditTrail"]["approvals"] == []


def test_validation_cors(setup):
    c, _, _ = setup
    assert c.get(BASE + "/health").json()["status"] == "ok"
    assert c.post(BASE + "/audits", json=REQ).status_code == 400
    for change in (
        {"platform": "ANY"},
        {"maxSkus": 51},
        {"sandboxReadOnly": False},
        {"domain": "http://localhost"},
    ):
        r = create(c, body={**REQ, **change})
        assert r.status_code == 422 and "details" in r.json()["error"]
    assert c.get(BASE + "/audits/absent/events").status_code == 404
    opts = c.options(
        BASE + "/audits",
        headers={
            "Origin": "http://127.0.0.1:4173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "idempotency-key,content-type",
        },
    )
    assert opts.headers["access-control-allow-origin"] == "http://127.0.0.1:4173"


def test_simultaneous_create_and_live_progress(setup):
    c, app, _ = setup
    entered, release = threading.Event(), threading.Event()

    class Slow(FixtureFetcher):
        async def get(self, path, *a, **kw):
            if path == "/robots.txt":
                entered.set()
                await asyncio.to_thread(release.wait, 4)
            return await super().get(path, *a, **kw)

    app.state.auditor.fetch_factory = Slow
    with ThreadPoolExecutor(2) as pool:
        future = pool.submit(create, c)
        assert entered.wait(2)
        duplicate = create(c)
        assert (
            duplicate.status_code == 409
            and duplicate.json()["error"]["code"] == "AUDIT_IN_FLIGHT"
        )
        url = duplicate.json()["error"]["details"]["eventsUrl"]
        with app.state.store.engine.connect() as conn:
            from app.store import events

            assert conn.scalar(sa.select(events.c.body))["stage"] == "WAF_PROBE"
        release.set()
        assert future.result().status_code == 201
        assert "PATCH_SYNTHESIS" in c.get(url).text


def test_webhook_queue_and_alerts(setup, monkeypatch):
    c, app, _ = setup
    create(c)
    store = app.state.store
    url = BASE + "/webhooks/shopify/products-update"
    monkeypatch.setenv("SHOPIFY_WEBHOOK_SECRET", "test-only")
    payload = b'{"id":1,"updated_at":"2026-12-03T00:00:00Z"}'
    headers = {
        "X-Shopify-Hmac-Sha256": base64.b64encode(
            hmac.digest(b"test-only", payload, "sha256")
        ).decode(),
        "X-Shopify-Shop-Domain": "store.example",
    }
    assert c.post(url, content=payload + b" ", headers=headers).status_code == 401
    assert not c.post(url, content=payload, headers=headers).json()["data"]["queued"]
    score = create(c).json()["data"]["overallScore"]
    c.put(
        BASE + "/patrol-policies",
        json={"enabled": True, "cadence": "WEBHOOK_ONLY", "alertThreshold": score},
    )
    assert (
        c.post(
            url,
            content=payload,
            headers={**headers, "X-Shopify-Shop-Domain": "other.example"},
        ).status_code
        == 422
    )
    assert c.post(url, content=payload, headers=headers).status_code == 202
    assert c.post(url, content=payload, headers=headers).status_code == 202

    class Degraded(FixtureFetcher):
        async def get(self, path, ua="P005-Auditor/1.4", **kw):
            page = await super().get(path, ua, **kw)
            if ua.startswith("ChatGPT-User"):
                page.status = self.calls[-1].status = 403
            return page

    app.state.auditor.fetch_factory = Degraded
    assert c.portal.call(tick, store, app.state.auditor)
    assert not c.portal.call(tick, store, app.state.auditor)
    with store.engine.connect() as conn:
        assert conn.execute(sa.select(jobs.c.state)).scalars().all() == ["DONE"]
        assert conn.execute(sa.select(alerts.c.body)).scalars().all() == [
            ["SCORE_BELOW_THRESHOLD", "NEW_HTTP_403"]
        ]


def test_scheduled_patrol_due_once(setup):
    c, app, _ = setup
    create(c)
    c.put(
        BASE + "/patrol-policies",
        json={"enabled": True, "cadence": "WEEKLY_AND_WEBHOOK", "alertThreshold": 80},
    )
    store = app.state.store
    with store.engine.begin() as conn:
        conn.execute(audits.update().values(created="2020-01-01T00:00:00.000+00:00"))
    assert c.portal.call(tick, store, app.state.auditor)
    assert not c.portal.call(tick, store, app.state.auditor)
    assert not c.get(BASE + "/patrol-alerts").json()["data"]
