from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.errors import ai_unavailable
from app.models import Draft, User
from app.schemas import AIDraft, DraftGenerateRequest, DraftOut, DraftUpdate
from app.services import ai_service

router = APIRouter(prefix="/drafts", tags=["drafts"])


def _get_draft_or_404(db: Session, draft_id: int, user_id: int) -> Draft:
    draft = db.scalar(select(Draft).where(Draft.id == draft_id, Draft.user_id == user_id))
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    return draft


@router.post("/generate", response_model=DraftOut, status_code=status.HTTP_201_CREATED)
def generate_draft(body: DraftGenerateRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # ---- the AI/RAG hook: see app/services/ai_service.py ----
    try:
        result = AIDraft.model_validate(ai_service.generate_draft(body.draft_type, body.details))
    except Exception as exc:
        raise ai_unavailable(exc)
    draft = Draft(
        user_id=user.id,
        draft_type=body.draft_type,
        title=result.title.strip()[:200] or "Untitled draft",
        content=result.content,
        details=body.details,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


@router.get("", response_model=list[DraftOut])
def list_drafts(
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Draft).where(Draft.user_id == user.id).order_by(Draft.created_at.desc(), Draft.id.desc()).limit(limit)
    return db.scalars(stmt).all()


@router.get("/{draft_id}", response_model=DraftOut)
def get_draft(draft_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get_draft_or_404(db, draft_id, user.id)


@router.put("/{draft_id}", response_model=DraftOut)
def update_draft(
    draft_id: int, body: DraftUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    draft = _get_draft_or_404(db, draft_id, user.id)
    if body.title is not None:
        draft.title = body.title.strip()
    if body.content is not None:
        draft.content = body.content
    db.commit()
    db.refresh(draft)
    return draft


@router.delete("/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(draft_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    draft = _get_draft_or_404(db, draft_id, user.id)
    db.delete(draft)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
