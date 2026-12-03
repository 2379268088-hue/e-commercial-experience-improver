"""Versioned wire contract shared by the API, analyzer and archive."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

RULESET = "p005-det-rules-v1.4.0"
Platform = Literal["SHOPIFY", "WOOCOMMERCE"]
DimensionKey = Literal[
    "ACCESSIBILITY", "STRUCTURED_DATA", "CHECKOUT_PROTOCOL", "RETURN_POLICY"
]
Artifact = Literal[
    "JSON_LD",
    "WAF_EXPRESSION",
    "PROTOCOL_MANIFEST",
    "SECURITY_SANITIZER",
    "SHOPIFY_CSV",
]
Outcome = Literal["BLOCKED", "SKIPPED", "PARTIAL", "PASSED"]
Score = Annotated[int, Field(ge=0, le=100)]
Probability = Annotated[float, Field(ge=0, le=1)]
Content = Annotated[str, Field(max_length=64000)]


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class AuditInput(Wire):
    domain: str = Field(min_length=1, max_length=2048)
    platform: Platform
    maxSkus: int = Field(default=50, ge=1, le=50)
    sandboxReadOnly: bool = True

    @model_validator(mode="after")
    def read_only(self):
        if not self.sandboxReadOnly:
            raise ValueError("仅支持只读体检")
        return self


class Edit(Wire):
    currentContent: Content | None = None
    staged: bool | None = None
    ignored: bool | None = None
    revertToDefault: bool = False

    @model_validator(mode="after")
    def non_null(self):
        if any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError("更新字段不能为 null")
        return self


class ApprovedPatch(Wire):
    patchId: str = Field(max_length=80)
    artifactType: Artifact
    targetFileOrLocation: str = Field(max_length=512)
    content: Content


class ApprovalInput(Wire):
    domain: str = Field(max_length=2048)
    operatorNote: str = Field(default="", max_length=2000)
    patches: list[ApprovedPatch] = Field(max_length=100)


class Receipt(Wire):
    approvalId: str
    auditId: str
    approvedAt: str
    idempotencyKey: str
    approvedPatchCount: int
    operatorNote: str
    writeBackExecuted: Literal[False] = False
    exportMode: Literal["READ_ONLY_LOCAL_BUNDLE"] = "READ_ONLY_LOCAL_BUNDLE"


class Policy(Wire):
    enabled: bool = False
    cadence: Literal["WEEKLY_AND_WEBHOOK", "DAILY_PRE_BFCM", "WEBHOOK_ONLY"] = (
        "WEEKLY_AND_WEBHOOK"
    )
    alertThreshold: Score = 75


class Dimension(Wire):
    key: DimensionKey
    name: str
    score: Score
    weight: int
    status: Literal["FAIL", "WARN", "PASS"]
    summary: str


class AgentResult(Wire):
    agentId: str
    agentName: str
    channelShareNote: str
    mode: str
    httpStatus: int
    latencyMs: int
    outcome: Outcome
    outcomeLabel: str
    parsedFields: str
    detail: str
    confidence: Probability


class Intent(Wire):
    id: str
    query: str
    agents: list[AgentResult]


class View(Wire):
    confidence: Probability
    decision: str
    reason: str
    parsedJson: dict[str, Any]


class Comparison(Wire):
    skuId: str
    title: str
    urlPath: str
    priceUsd: float
    categoryLabel: str
    humanHighlights: list[str]
    agentBefore: View
    agentAfter: View


class Patch(Wire):
    patchId: str
    dimensionKey: DimensionKey
    severity: Literal["CRITICAL", "MAJOR", "MINOR"]
    severityLabel: str
    title: str
    impactScope: str
    targetFileOrLocation: str
    artifactType: Artifact
    staged: bool = True
    ignored: bool = False
    defaultContent: Content
    currentContent: Content


class Call(Wire):
    ts: str
    method: Literal["GET", "HEAD"]
    target: str
    ua: str
    status: int
    durationMs: int
    note: str = ""


class Trail(Wire):
    runId: str
    modelVersion: str
    promptHash: str
    rulesetVersion: str
    sandboxMode: str
    ipiGuardrailStatus: str
    toolCalls: list[Call]
    approvals: list[Receipt]


class Report(Wire):
    id: str
    presetLabel: str
    domain: str
    platform: Platform
    scannedSkuCount: int
    maxSkuLimit: int
    scannedAt: str
    overallScore: Score
    riskLevel: Literal["HIGH", "MEDIUM", "LOW"]
    riskHeadline: str
    estimatedRiskNote: str
    dimensions: list[Dimension]
    buyerIntents: list[Intent]
    comparisonSkus: list[Comparison]
    patches: list[Patch]
    auditTrail: Trail


class Envelope[T](Wire):
    data: T


class Pagination(Wire):
    page: int
    pageSize: int
    totalItems: int
    totalPages: int


class History(Wire):
    data: list[Report]
    pagination: Pagination


class Problem(Exception):
    def __init__(self, status, code, message, **details):
        super().__init__(message)
        self.status = status
        self.body = {"error": {"code": code, "message": message, "details": details}}
