"""Find a lawyer, and free legal help. Read-only: the directory is filled by the loader (ingest/lawyers.py)."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Lawyer, User
from app.schemas import LawyerListOut, LawyerOptionsOut, LegalAidOut
from app.services import lawyers as directory

router = APIRouter(tags=["lawyers"])
Ui = Literal["en", "hi"]  # the language of the labels, not a filter


def _active(db: Session) -> list:
    return list(db.scalars(select(Lawyer).where(Lawyer.active.is_(True))))


@router.get("/lawyers/options", response_model=LawyerOptionsOut)
def lawyer_options(
    ui: Ui = "en", db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    rows = _active(db)
    return {
        "specialties": directory.specialty_options(ui),
        "cities": directory.cities(rows),
        "languages": directory.languages_in_use(rows, ui),
    }


@router.get("/lawyers", response_model=LawyerListOut)
def list_lawyers(
    specialty: Optional[str] = Query(None, max_length=40),
    city: Optional[str] = Query(None, max_length=80),
    min_experience: Optional[int] = Query(None, ge=0, le=80),
    language: Optional[str] = Query(None, max_length=40),
    q: Optional[str] = Query(None, max_length=100),
    limit: int = Query(12, ge=1, le=50),
    offset: int = Query(0, ge=0, le=10000),
    ui: Ui = "en",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if specialty and specialty not in directory.specialty_keys():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown specialty")
    total, page = directory.search(
        _active(db), specialty=specialty or None, city=city or None, min_experience=min_experience,
        language=language or None, q=q or None, limit=limit, offset=offset,
    )
    return {"total": total, "items": [directory.serialize(l, ui) for l in page]}


@router.get("/legal-aid", response_model=list[LegalAidOut])
def legal_aid(ui: Ui = "en", user: User = Depends(get_current_user)):
    return directory.legal_aid(ui)
