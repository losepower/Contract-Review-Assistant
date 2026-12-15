"""Validated report contract. An unresolved review never becomes an approval."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CATEGORIES = ("Governing Law", "Renewal Term", "Notice Period To Terminate Renewal")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(StrictModel):
    chunk_id: str
    page: int = Field(ge=1)
    section: str | None = None
    quote: str = Field(min_length=1)
    citation_verified: bool


class Finding(StrictModel):
    category: Literal["Governing Law", "Renewal Term", "Notice Period To Terminate Renewal"]
    status: Literal["present", "not_found", "ambiguous", "parse_error"]
    attributes: dict[str, str | float | bool | None]
    evidence: list[Evidence]
    triggered_rules: list[str]
    policy_status: Literal["flagged", "no_flag", "unknown"]
    reason: str

    @model_validator(mode="after")
    def evidence_required(self):
        if self.status == "present" and not self.evidence:
            raise ValueError("Present findings require evidence")
        if self.evidence and not all(e.citation_verified for e in self.evidence):
            raise ValueError("Unverified citations must not enter a report")
        if self.status != "present" and self.policy_status != "unknown":
            raise ValueError("Unresolved findings require unknown policy status")
        return self


class ReviewReport(StrictModel):
    schema_version: str = "0.1"
    version: Literal["B0", "V1", "V2"] = "B0"
    contract_id: str
    source_pdf: str
    document_sha256: str
    policy_version: str
    findings: list[Finding]
    review_status: Literal["complete_within_scope", "incomplete"]
    recommendation: Literal["manual_review", "negotiate", "no_flag_within_scope"]
    latency_s: float = Field(ge=0)
    model_calls: int = 0
    model_cost_usd: float = 0.0
    limitations: list[str]

    @model_validator(mode="after")
    def enforce_scope(self):
        if [f.category for f in self.findings] != list(CATEGORIES):
            raise ValueError("Exactly the three ordered review categories are required")
        unresolved = any(f.status != "present" or f.policy_status == "unknown" for f in self.findings)
        expected_status = "incomplete" if unresolved else "complete_within_scope"
        expected_recommendation = ("manual_review" if unresolved else
                                   "negotiate" if any(f.triggered_rules for f in self.findings)
                                   else "no_flag_within_scope")
        if self.review_status != expected_status or self.recommendation != expected_recommendation:
            raise ValueError("Recommendation is inconsistent with findings")
        return self
