"""The case engine API. Every route needs the logged-in user, and every query is filtered by that
user: someone else's case or file is simply a 404."""
import os
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import config
from app.database import get_db
from app.deps import ai_rate_limit, get_current_user
from app.errors import ai_unavailable
from app.models import Case, CaseEvidence, Draft, User, utcnow
from app.schemas import (
    AnalysisOut,
    AnswersIn,
    CaseCreate,
    CaseEvidenceOut,
    CaseListItem,
    CaseOut,
    DraftFromCase,
    DraftOut,
    EvidencePatch,
    FactsModel,
    FilingGuideOut,
    QuestionOut,
    TemplateOut,
)
from app.services import case_engine as engine
from app.services import templates, uploads

router = APIRouter(tags=["cases"])
MAX_BYTES = config.MAX_UPLOAD_MB * 1024 * 1024


# ---------- helpers ----------
def _get_case_or_404(db: Session, case_id: int, user_id: int) -> Case:
    case = db.scalar(
        select(Case).options(selectinload(Case.evidence)).where(Case.id == case_id, Case.user_id == user_id)
    )
    if case is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    return case


def _facts(case: Case) -> dict:
    """Stored facts with every expected key present, even for older rows."""
    merged = engine.empty_facts()
    for key, value in (case.facts or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged


def _evidence_dicts(case: Case) -> list:
    return [
        {"id": e.id, "filename": e.filename, "kind": e.kind, "status": e.status, "extracted": e.extracted or {}}
        for e in case.evidence
    ]


def _serialize(case: Case) -> CaseOut:
    facts = _facts(case)
    return CaseOut(
        id=case.id,
        title=case.title,
        status=case.status,
        problem=case.problem,
        language=case.language,
        facts=FactsModel.model_validate(facts),
        questions=[QuestionOut.model_validate(q) for q in engine.missing_questions(facts, case.language)],
        evidence_hints=engine.evidence_hints(facts.get("category"), case.language),
        evidence=[CaseEvidenceOut.model_validate(e) for e in case.evidence],
        analysis=AnalysisOut.model_validate(case.analysis) if case.analysis else None,
        draft_ids=list(case.draft_ids or []),
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def _invalidate_analysis(case: Case, *, has_evidence: bool) -> None:
    """The facts or the proof changed, so the earlier analysis no longer describes this case (it could
    still say that a deleted bill proves the overcharge). Clear it: the person analyses again, and a
    draft can only be made from an analysis that matches the current case."""
    if case.analysis is None:
        return
    case.analysis = None
    if case.status in ("analysed", "drafted"):
        # drafts that already exist stay listed; the case just needs a fresh analysis
        case.status = "drafted" if case.draft_ids else ("evidence" if has_evidence else "intake")


def _case_dir(user_id: int, case_id: int) -> str:
    return os.path.join(config.UPLOAD_DIR, str(user_id), "cases", str(case_id))


def _remove_file(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _remove_empty_dirs(user_id: int, case_id: int) -> None:
    for path in (_case_dir(user_id, case_id), os.path.join(config.UPLOAD_DIR, str(user_id), "cases")):
        try:
            os.rmdir(path)  # only succeeds when empty
        except OSError:
            pass


# ---------- cases ----------
@router.post("/cases", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(body: CaseCreate, db: Session = Depends(get_db), user: User = Depends(ai_rate_limit)):
    try:
        facts, queries = engine.extract_facts(body.problem, body.language)
    except Exception as exc:  # nothing is saved if the AI fails
        raise ai_unavailable(exc)
    case = Case(
        user_id=user.id,
        title=engine.make_title(facts, body.problem, body.language),
        status="intake",
        problem=body.problem,
        language=body.language,
        facts=facts,
        meta={"queries": queries},
        draft_ids=[],
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return _serialize(case)


@router.get("/cases", response_model=list[CaseListItem])
def list_cases(
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Case).where(Case.user_id == user.id).order_by(Case.updated_at.desc(), Case.id.desc()).limit(limit)
    return db.scalars(stmt).all()


@router.get("/cases/{case_id}", response_model=CaseOut)
def get_case(case_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _serialize(_get_case_or_404(db, case_id, user.id))


@router.delete("/cases/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_case(case_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    case = _get_case_or_404(db, case_id, user.id)
    paths = [e.stored_path for e in case.evidence]
    db.delete(case)
    db.commit()  # rows first: if this fails, no file has been touched
    for path in paths:
        _remove_file(path)
    _remove_empty_dirs(user.id, case_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/cases/{case_id}/answers", response_model=CaseOut)
def answer_questions(
    case_id: int, body: AnswersIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    case = _get_case_or_404(db, case_id, user.id)
    before = _facts(case)
    try:
        facts = engine.apply_answers(before, body.answers)
    except engine.AnswerError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    if facts != before:
        _invalidate_analysis(case, has_evidence=bool(case.evidence))
    case.facts = facts  # a new object, so the change is saved
    case.title = engine.make_title(facts, case.problem, case.language)
    case.updated_at = utcnow()
    db.commit()
    db.refresh(case)
    return _serialize(case)


# ---------- evidence ----------
@router.post("/cases/{case_id}/evidence", response_model=CaseEvidenceOut, status_code=status.HTTP_201_CREATED)
def upload_evidence(
    case_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(ai_rate_limit),
):
    case = _get_case_or_404(db, case_id, user.id)
    if len(case.evidence) >= config.MAX_EVIDENCE_PER_CASE:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"You can add up to {config.MAX_EVIDENCE_PER_CASE} files to one case"
        )
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BYTES + 1024 * 1024:
        raise HTTPException(413, f"File too large (max {config.MAX_UPLOAD_MB} MB)")
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"File too large (max {config.MAX_UPLOAD_MB} MB)")
    try:
        stored_bytes, mime, kind, extension = uploads.prepare(data)
    except uploads.UploadProblem as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    name = os.path.basename((file.filename or "upload").replace("\\", "/"))[:255] or "upload"

    folder = _case_dir(user.id, case.id)
    os.makedirs(folder, exist_ok=True)
    stored_path = os.path.join(folder, f"{uuid.uuid4().hex}.{extension}")
    with open(stored_path, "wb") as handle:
        handle.write(stored_bytes)

    # The AI reads the file. If it cannot, the file is still kept (status "failed") so the person can see and remove it.
    read_status, extracted = engine.read_evidence(stored_bytes, mime, name, case.language)
    evidence = CaseEvidence(
        case_id=case.id, filename=name, stored_path=stored_path, mime=mime, size_bytes=len(stored_bytes),
        kind=kind, status=read_status, extracted=extracted,
    )
    db.add(evidence)
    _invalidate_analysis(case, has_evidence=True)
    if case.status == "intake":
        case.status = "evidence"
    case.updated_at = utcnow()
    try:
        db.commit()
    except Exception:
        db.rollback()
        _remove_file(stored_path)
        raise
    db.refresh(evidence)
    return evidence


def _get_evidence_or_404(case: Case, evidence_id: int) -> CaseEvidence:
    for item in case.evidence:
        if item.id == evidence_id:
            return item
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Evidence not found")


@router.patch("/cases/{case_id}/evidence/{evidence_id}", response_model=CaseEvidenceOut)
def correct_evidence(
    case_id: int, evidence_id: int, body: EvidencePatch,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    """The person corrects what was read from their proof."""
    case = _get_case_or_404(db, case_id, user.id)
    evidence = _get_evidence_or_404(case, evidence_id)
    corrected = engine.normalize_extracted(body.extracted.model_dump())
    if corrected != (evidence.extracted or {}):
        _invalidate_analysis(case, has_evidence=True)
    evidence.extracted = corrected
    case.updated_at = utcnow()
    db.commit()
    db.refresh(evidence)
    return evidence


@router.get("/cases/{case_id}/evidence/{evidence_id}/file")
def evidence_file(
    case_id: int, evidence_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    case = _get_case_or_404(db, case_id, user.id)
    evidence = _get_evidence_or_404(case, evidence_id)
    if not os.path.isfile(evidence.stored_path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The file is no longer available")
    return FileResponse(
        evidence.stored_path, media_type=evidence.mime,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/cases/{case_id}/evidence/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evidence(
    case_id: int, evidence_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    case = _get_case_or_404(db, case_id, user.id)
    evidence = _get_evidence_or_404(case, evidence_id)
    path = evidence.stored_path
    remaining = len(case.evidence) - 1
    _invalidate_analysis(case, has_evidence=remaining > 0)
    if remaining == 0 and case.status == "evidence":
        case.status = "intake"  # no proof left: back to the first step
    db.delete(evidence)
    case.updated_at = utcnow()
    db.commit()
    _remove_file(path)
    _remove_empty_dirs(user.id, case.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- analysis ----------
@router.post("/cases/{case_id}/analyze", response_model=CaseOut)
def analyze_case(case_id: int, db: Session = Depends(get_db), user: User = Depends(ai_rate_limit)):
    case = _get_case_or_404(db, case_id, user.id)
    try:
        analysis = engine.build_analysis(
            _facts(case), _evidence_dicts(case), (case.meta or {}).get("queries") or [], case.language
        )
    except Exception as exc:
        raise ai_unavailable(exc)
    case.analysis = analysis
    if case.status != "drafted":
        case.status = "analysed"
    case.updated_at = utcnow()
    db.commit()
    db.refresh(case)
    return _serialize(case)


# ---------- documents ----------
@router.get("/templates", response_model=list[TemplateOut])
def list_templates(
    language: Literal["en", "hi"] = "en", user: User = Depends(get_current_user)
):
    return templates.list_templates(language)


@router.post("/cases/{case_id}/draft", response_model=DraftOut, status_code=status.HTTP_201_CREATED)
def create_draft_from_case(
    case_id: int, body: DraftFromCase, db: Session = Depends(get_db), user: User = Depends(ai_rate_limit)
):
    case = _get_case_or_404(db, case_id, user.id)
    if not case.analysis or not case.analysis.get("can_proceed"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Analyse the case first: a draft can only be made after a successful analysis")
    template = templates.get_template(body.template_id)
    if template is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown document type")
    try:
        built = engine.build_draft(
            case.id, _facts(case), case.analysis, _evidence_dicts(case), template,
            body.overrides, case.language, user.name,
        )
    except Exception as exc:
        raise ai_unavailable(exc)
    draft = Draft(
        user_id=user.id, draft_type=template["draft_type"], title=built["title"] or "Untitled draft",
        content=built["content"], details=built["details"],
    )
    db.add(draft)
    db.flush()  # gives the draft its id
    case.draft_ids = [*list(case.draft_ids or []), draft.id]
    case.status = "drafted"
    case.updated_at = utcnow()
    db.commit()
    db.refresh(draft)
    return draft


@router.get("/cases/{case_id}/filing-guide", response_model=FilingGuideOut)
def get_filing_guide(case_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    case = _get_case_or_404(db, case_id, user.id)
    guide = engine.filing_guide(_facts(case).get("category") or "other", case.language)
    if guide is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no filing guide for this kind of case")
    return guide
