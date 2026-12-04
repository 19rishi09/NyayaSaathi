"""The shapes the AI model must answer in (validated before anything is used).
They are deliberately forgiving about numbers (a model may answer "₹40" or 40): case_engine
cleans every value afterwards, so nothing from the model is trusted as it arrives."""
from typing import Any, Optional

from pydantic import BaseModel, Field


class FactsOut(BaseModel):
    category: str = "other"
    summary: str = ""
    user_name: Optional[str] = None
    opposite_party: Optional[str] = None
    event_date: Optional[str] = None
    amount_paid: Optional[Any] = None
    amount_claimed: Optional[Any] = None
    extra: dict[str, Any] = Field(default_factory=dict)
    search_queries: list[str] = Field(default_factory=list)


class ItemOut(BaseModel):
    name: Optional[str] = ""
    quantity: Optional[Any] = None
    price_charged: Optional[Any] = None
    mrp_printed: Optional[Any] = None


class EvidenceOut(BaseModel):
    document_type: str = "other"
    fields: dict[str, Any] = Field(default_factory=dict)
    items: list[ItemOut] = Field(default_factory=list)
    notes: str = ""


class PickOut(BaseModel):
    candidate: int
    why_applies: str = ""
    quote: str = ""
    confidence: str = "low"


class MatchOut(BaseModel):
    picks: list[PickOut] = Field(default_factory=list)


class AnswerOut(BaseModel):
    answer: str
    picks: list[PickOut] = Field(default_factory=list)


class NarrativeOut(BaseModel):
    facts_narrative: str
    suggested_relief: list[str] = Field(default_factory=list)


class ClauseOut(BaseModel):
    clause: str
    risk_level: str = "low"
    reason: str = ""


class DocSummaryOut(BaseModel):
    summary: str
    flagged_clauses: list[ClauseOut] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
