"""Request and response shapes (what the frontend sends and receives)."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.services.parsing import parse_amount


def _strip_nul(value):
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {_strip_nul(k): _strip_nul(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_strip_nul(v) for v in value]
    return value


class CleanRequest(BaseModel):
    """Base for everything the frontend sends. PostgreSQL cannot store the NUL character, so drop it."""

    @model_validator(mode="before")
    @classmethod
    def remove_nul_characters(cls, data):
        return _strip_nul(data)


# ---------- Auth ----------
class SignupRequest(CleanRequest):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Name must be at least 2 characters")
        return v

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password is too long (max 72 bytes)")
        return v


    @field_validator("email")
    @classmethod
    def email_fits_column(cls, v: str) -> str:
        if len(v) > 255:
            raise ValueError("Email is too long")
        return v


class LoginRequest(CleanRequest):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class ProfileUpdate(CleanRequest):
    name: str = Field(min_length=2, max_length=100)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Name must be at least 2 characters")
        return v


class PasswordChange(CleanRequest):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def password_fits_bcrypt(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password is too long (max 72 bytes)")
        return v


class DeleteAccount(CleanRequest):
    password: str = Field(min_length=1, max_length=200)


class StatsOut(BaseModel):
    chats: int
    messages: int
    documents: int
    drafts: int
    cases: int = 0


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Chat ----------
class Citation(BaseModel):
    act: str
    section: str
    title: str
    excerpt: str


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    role: Literal["user", "assistant"]
    text: str
    citations: list[Citation] = []
    created_at: datetime


class AskRequest(CleanRequest):
    chat_id: Optional[int] = None  # leave empty to start a new chat
    question: str = Field(min_length=3, max_length=2000)

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, v):
        return v.strip() if isinstance(v, str) else v


class AskResponse(BaseModel):
    chat_id: int
    user_message: MessageOut
    assistant_message: MessageOut


class ChatSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class ChatDetail(ChatSummary):
    messages: list[MessageOut] = []


class ChatRename(CleanRequest):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be blank")
        return v


# ---------- Documents ----------
class FlaggedClause(BaseModel):
    clause: str
    risk_level: Literal["low", "medium", "high"]
    reason: str


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    size_bytes: int
    status: str
    summary: Optional[str] = None
    flagged_clauses: list[FlaggedClause] = []
    next_steps: list[str] = []
    uploaded_at: datetime


# ---------- Drafts ----------
class DraftGenerateRequest(CleanRequest):
    draft_type: Literal[
        "rti", "consumer_complaint", "legal_notice_to_seller", "rti_first_appeal", "legal_metrology_complaint"
    ]
    details: dict[str, str] = {}

    @field_validator("details")
    @classmethod
    def limit_details(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 30:
            raise ValueError("Too many fields")
        for key, value in v.items():
            if len(key) > 60:
                raise ValueError("Field name is too long")
            if len(value) > 5000:
                raise ValueError(f"'{key}' is too long (max 5000 characters)")
        return v


class DraftUpdate(CleanRequest):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    content: Optional[str] = Field(default=None, min_length=1, max_length=100_000)

    @field_validator("title", "content")
    @classmethod
    def not_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.strip():
            raise ValueError("This field cannot be blank")
        return v


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    draft_type: str
    title: str
    content: str
    details: dict = {}
    created_at: datetime


# ---------- What the AI service must return (validated before anything is saved) ----------
def _none_to_empty_list(value):
    return [] if value is None else value


class AIAnswer(BaseModel):
    """Result of ai_service.answer_question. A missing/None citations list means 'no sources found'."""

    answer: str = Field(min_length=1)
    citations: list[Citation] = []

    @field_validator("citations", mode="before")
    @classmethod
    def citations_default(cls, v):
        return _none_to_empty_list(v)


class AIDocumentAnalysis(BaseModel):
    """Result of ai_service.analyze_document."""

    summary: Optional[str] = None
    flagged_clauses: list[FlaggedClause] = []
    next_steps: list[str] = []

    @field_validator("flagged_clauses", "next_steps", mode="before")
    @classmethod
    def lists_default(cls, v):
        return _none_to_empty_list(v)


class AIDraft(BaseModel):
    """Result of ai_service.generate_draft."""

    title: str = Field(min_length=1)
    content: str = Field(min_length=1)


# ---------- Cases (see the CASE API CONTRACT in the project docs) ----------
DocType = Literal["bill", "product_label", "shop_board", "notice", "other"]


class CaseCreate(CleanRequest):
    problem: str = Field(min_length=10, max_length=4000)
    language: Literal["en", "hi"] = "en"

    @field_validator("problem", mode="before")
    @classmethod
    def strip_problem(cls, v):
        return v.strip() if isinstance(v, str) else v


class CaseListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    status: str
    updated_at: datetime


class PartiesModel(BaseModel):
    user: Optional[str] = None
    opposite_party: Optional[str] = None


class DatesModel(BaseModel):
    event: Optional[str] = None


class AmountsModel(BaseModel):
    paid: Optional[float] = None
    claimed: Optional[float] = None


class FactsModel(BaseModel):
    category: Optional[str] = None
    summary: str = ""
    parties: PartiesModel = PartiesModel()
    dates: DatesModel = DatesModel()
    amounts: AmountsModel = AmountsModel()
    extra: dict[str, str] = {}


class QuestionOut(BaseModel):
    id: str
    text: str
    field: str


class ItemModel(BaseModel):
    name: str = ""
    quantity: Optional[float] = None
    price_charged: Optional[float] = None
    mrp_printed: Optional[float] = None

    @field_validator("quantity", "price_charged", "mrp_printed", mode="before")
    @classmethod
    def number_or_empty(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        number = parse_amount(v)
        if number is None:
            raise ValueError("must be a number")
        return number


class ExtractedModel(BaseModel):
    document_type: DocType = "other"
    fields: dict[str, str] = {}
    items: list[ItemModel] = []
    notes: str = ""

    @field_validator("fields")
    @classmethod
    def limit_fields(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 30:
            raise ValueError("Too many fields")
        for key, value in v.items():
            if len(key) > 60 or len(value) > 300:
                raise ValueError("A field name or value is too long")
        return v

    @field_validator("items")
    @classmethod
    def limit_items(cls, v: list) -> list:
        if len(v) > 30:
            raise ValueError("Too many items")
        return v

    @field_validator("notes")
    @classmethod
    def limit_notes(cls, v: str) -> str:
        if len(v) > 1000:
            raise ValueError("Notes are too long")
        return v


class ExtractedIn(CleanRequest, ExtractedModel):
    pass


class EvidencePatch(CleanRequest):
    extracted: ExtractedIn


class CaseEvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    case_id: int
    filename: str
    kind: Literal["photo", "pdf"]
    status: Literal["processed", "failed"]
    extracted: ExtractedModel
    uploaded_at: datetime


class SectionOut(BaseModel):
    act: str
    act_id: int
    section: str
    heading: str
    excerpt: str
    why_applies: str
    confidence: Literal["high", "medium", "low"]


class VerificationOut(BaseModel):
    id: str
    label: str
    status: Literal["supported", "contradicted", "unverified"]
    detail: str
    evidence_id: Optional[int] = None


class ForumOut(BaseModel):
    name: str
    portal_name: str = ""
    portal_url: str = ""
    notes: str = ""
    verified: bool = False


class RecommendedDocOut(BaseModel):
    template_id: str
    title: str
    reason: str = ""


class AnalysisOut(BaseModel):
    can_proceed: bool
    abstained_reason: Optional[str] = None
    sections: list[SectionOut] = []
    verification: list[VerificationOut] = []
    forum: Optional[ForumOut] = None
    limitation_note: Optional[str] = None
    recommended_documents: list[RecommendedDocOut] = []
    disclaimer: str
    generated_at: str


class CaseOut(BaseModel):
    id: int
    title: str
    status: Literal["intake", "evidence", "analysed", "drafted"]
    problem: str
    language: Literal["en", "hi"]
    facts: FactsModel
    questions: list[QuestionOut] = []
    evidence_hints: list[str] = []
    evidence: list[CaseEvidenceOut] = []
    analysis: Optional[AnalysisOut] = None
    draft_ids: list[int] = []
    created_at: datetime
    updated_at: datetime


class AnswersIn(CleanRequest):
    answers: dict[str, str]

    @field_validator("answers")
    @classmethod
    def limit_answers(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 10:
            raise ValueError("Too many answers")
        for key, value in v.items():
            if len(key) > 60 or len(value) > 500:
                raise ValueError("An answer is too long")
        return v


class TemplateFieldOut(BaseModel):
    key: str
    label: str
    type: Literal["text", "textarea", "date", "number"]
    help: str = ""


class TemplateOut(BaseModel):
    id: str
    title: str
    draft_type: str
    description: str
    required_fields: list[TemplateFieldOut]


class DraftFromCase(CleanRequest):
    template_id: str = Field(min_length=1, max_length=60)
    overrides: dict[str, str] = {}

    @field_validator("overrides")
    @classmethod
    def limit_overrides(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 30:
            raise ValueError("Too many fields")
        for key, value in v.items():
            if len(key) > 60 or len(value) > 5000:
                raise ValueError("A field is too long (max 5000 characters)")
        return v


class FilingGuideOut(BaseModel):
    portal_name: str
    portal_url: str
    verified: bool = False
    steps: list[str] = []
    documents_to_upload: list[str] = []
    fee_note: Optional[str] = None
    helpline: Optional[str] = None


# ---------- Lawyer directory and free legal help ----------
class KeyLabel(BaseModel):
    key: str
    label: str


class LawyerOut(BaseModel):
    id: int
    name: str
    specialties: list[KeyLabel] = []
    city: str
    state: Optional[str] = None
    years_experience: Optional[int] = None
    languages: list[str] = []
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    address: Optional[str] = None
    bio: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    coords_exact: bool = False
    bar_council_no: Optional[str] = None
    verified: bool = False
    is_demo: bool = False


class LawyerListOut(BaseModel):
    total: int
    items: list[LawyerOut]


class LawyerOptionsOut(BaseModel):
    specialties: list[KeyLabel]
    cities: list[str]
    languages: list[KeyLabel]


class LegalAidOut(BaseModel):
    id: str
    kind: Literal["legal_aid", "helpline", "emergency"]
    name: str
    description: str
    phone: Optional[str] = None
    website: Optional[str] = None
    verified: bool = False
