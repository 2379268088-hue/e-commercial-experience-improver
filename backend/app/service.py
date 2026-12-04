import asyncio

from .analysis import (
    PROMPT_HASH,
    patches,
    provider,
    review_patches,
    sample_preview,
    simulate,
)
from .network import Fetcher, now, target
from .scanner import collect, dimensions
from .store import audit_id, unique
from .types import RULESET, Problem, Report, Trail


class Auditor:
    def __init__(self, store, pacer, fetch_factory=Fetcher, model_factory=provider):
        self.store, self.pacer = store, pacer
        self.fetch_factory, self.model_factory = fetch_factory, model_factory
        self.active = asyncio.Semaphore(4)

    async def run(self, req, key, source="manual"):
        origin = target(req.domain, input_domain=True)
        aid = audit_id(key or "")
        payload = req.model_dump()
        owner, cached = self.store.claim(key, "create", payload, aid, source)
        if cached:
            return cached
        fetch = self.fetch_factory(origin, self.pacer)
        run_id = unique("run")
        model = None

        async def phase(name):
            self.store.event(aid, name)

        try:
            async with asyncio.timeout(170), self.active:
                model = self.model_factory()
                ev = await collect(fetch, req, phase, model=model)
                dims = dimensions(ev)
                score = round(sum(d.weight * d.score for d in dims) / 100)
                await phase("AGENT_SIMULATION")
                intents = await simulate(ev, model)
                await phase("PATCH_SYNTHESIS")
                preview = sample_preview(ev)
                drafts = await review_patches(
                    model, patches(ev, dims, preview, req.platform)
                )
                weakest = min(dims, key=lambda d: d.score)
                trail = Trail(
                    runId=run_id,
                    modelVersion=model.version,
                    promptHash=PROMPT_HASH,
                    rulesetVersion=RULESET,
                    sandboxMode="READ_ONLY_AGENTIC_ZERO_CHECKOUT"
                    if ev.agent_findings.ran
                    else "READ_ONLY_ZERO_CHECKOUT",
                    ipiGuardrailStatus=f"INTERCEPTED_{ev.cleaner.hits}_PAYLOAD"
                    if ev.cleaner.hits
                    else "PASSED",
                    toolCalls=fetch.calls,
                    approvals=[],
                )
                report = Report(
                    id=aid,
                    presetLabel=f"{origin.host} ({score}分)",
                    domain=origin.host,
                    platform=req.platform,
                    scannedSkuCount=len(ev.samples),
                    maxSkuLimit=req.maxSkus,
                    scannedAt=now(),
                    overallScore=score,
                    riskLevel="HIGH"
                    if score < 60
                    else "MEDIUM"
                    if score < 80
                    else "LOW",
                    riskHeadline=f"{weakest.name}得分最低（{weakest.score}/100）。"
                    if score < 100
                    else "四项检查均达到满分。",
                    estimatedRiskNote=" ".join(
                        ev.notes
                        + [
                            "分数反映本次公开页面可核实的证据。成交影响需要店铺订单数据验证。"
                        ]
                    ),
                    dimensions=dims,
                    buyerIntents=intents,
                    comparisonSkus=[preview],
                    patches=drafts,
                    auditTrail=trail,
                )
                data = report.model_dump()
                self.store.save(data, key, owner, source)
                return {"data": data}
        except BaseException as error:
            self.store.fail(
                key,
                owner,
                aid,
                {
                    "runId": run_id,
                    "modelVersion": model.version if model else "unavailable",
                    "promptHash": PROMPT_HASH,
                    "rulesetVersion": RULESET,
                    "sandboxMode": "READ_ONLY_ZERO_CHECKOUT",
                    "ipiGuardrailStatus": "INCOMPLETE",
                    "toolCalls": [c.model_dump() for c in fetch.calls],
                },
            )
            if isinstance(error, TimeoutError):
                raise Problem(
                    504, "AUDIT_TIMEOUT", "体检超过总时限，可稍后重试。", auditId=aid
                ) from None
            raise
