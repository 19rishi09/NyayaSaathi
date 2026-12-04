import os
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.deps import ai_rate_limit, get_current_user
from app.errors import ai_unavailable
from app.models import Document, User
from app.schemas import AIDocumentAnalysis, DocumentOut
from app.services import ai_service

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_BYTES = config.MAX_UPLOAD_MB * 1024 * 1024


def _get_doc_or_404(db: Session, doc_id: int, user_id: int) -> Document:
    doc = db.scalar(select(Document).where(Document.id == doc_id, Document.user_id == user_id))
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(ai_rate_limit),
):
    # Reject obviously oversized requests early (the real size is re-checked below)
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BYTES + 1024 * 1024:
        raise HTTPException(
            413, f"File too large (max {config.MAX_UPLOAD_MB} MB)"
        )
    original_name = os.path.basename((file.filename or "document.pdf").replace("\\", "/"))
    if not original_name.lower().endswith(".pdf"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only PDF files are supported")
    if len(original_name) > 255:  # the database column is 255 characters
        original_name = original_name[:251] + ".pdf"

    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(
            413, f"File too large (max {config.MAX_UPLOAD_MB} MB)"
        )
    if not data.startswith(b"%PDF-"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File does not look like a valid PDF")

    user_dir = os.path.join(config.UPLOAD_DIR, str(user.id))
    os.makedirs(user_dir, exist_ok=True)
    stored_path = os.path.join(user_dir, f"{uuid.uuid4().hex}.pdf")
    with open(stored_path, "wb") as f:
        f.write(data)

    # ---- the AI/RAG hook: see app/services/ai_service.py ----
    try:
        analysis = AIDocumentAnalysis.model_validate(ai_service.analyze_document(stored_path, original_name))
    except Exception as exc:
        try:
            os.remove(stored_path)  # do not leave an orphan file behind
        except OSError:
            pass
        raise ai_unavailable(exc)

    doc = Document(
        user_id=user.id,
        filename=original_name,
        stored_path=stored_path,
        size_bytes=len(data),
        status="processed",
        summary=analysis.summary,
        flagged_clauses=[c.model_dump() for c in analysis.flagged_clauses],
        next_steps=analysis.next_steps,
    )
    db.add(doc)
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            os.remove(stored_path)
        except OSError:
            pass
        raise
    db.refresh(doc)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(Document)
        .where(Document.user_id == user.id)
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .limit(limit)
    )
    return db.scalars(stmt).all()


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get_doc_or_404(db, doc_id, user.id)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = _get_doc_or_404(db, doc_id, user.id)
    path = doc.stored_path
    db.delete(doc)
    db.commit()  # remove the row first: if this fails, the file is still there and nothing is lost
    try:
        os.remove(path)
    except OSError:
        pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)
