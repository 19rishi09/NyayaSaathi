import os
import shutil
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app import config, ratelimit
from app.deps import get_current_user
from app.models import Case, Chat, Document, Draft, Message, User
from app.schemas import (
    DeleteAccount,
    LoginRequest,
    PasswordChange,
    ProfileUpdate,
    SignupRequest,
    StatsOut,
    TokenOut,
    UserOut,
)
from app.security import DUMMY_HASH, create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_response(user: User) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(user.id, user.password_hash), user=UserOut.model_validate(user)
    )


def _authenticate(db: Session, email: str, password: str, request: Request) -> User:
    ip = request.client.host if request.client else "unknown"
    ratelimit.check_login_allowed(ip, email)
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        verify_password(password, DUMMY_HASH)  # keep timing similar
        ok = False
    else:
        ok = verify_password(password, user.password_hash)
    if not ok:
        ratelimit.record_failure(ip, email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    ratelimit.clear_failures(ip, email)
    return user


@router.post("/signup", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(name=body.name, email=email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # two signups with the same email at the same moment
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    db.refresh(user)
    return _token_response(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    return _token_response(_authenticate(db, body.email, body.password, request))


@router.post("/token", include_in_schema=True, summary="Login via form (used by the Authorize button in /docs)")
def token_form(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = _authenticate(db, form.username, form.password, request)
    return {"access_token": create_access_token(user.id, user.password_hash), "token_type": "bearer"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


# ---------- Profile ----------
def _confirm_password(request: Request, user: User, password: str, action: str) -> None:
    """Asks for the password again before a sensitive action. A wrong password is a 400 (not 401),
    so the website does not mistake it for an expired login. Repeated mistakes are rate-limited."""
    ip = request.client.host if request.client else "unknown"
    key = f"{action}:{user.email}"
    ratelimit.check_login_allowed(ip, key)
    if not verify_password(password, user.password_hash):
        ratelimit.record_failure(ip, key)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Incorrect password")
    ratelimit.clear_failures(ip, key)


@router.patch("/me", response_model=UserOut)
def update_profile(body: ProfileUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.name = body.name
    db.commit()
    db.refresh(user)
    return user


@router.post("/change-password", response_model=TokenOut)
def change_password(
    body: PasswordChange, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    _confirm_password(request, user, body.current_password, "change-password")
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The new password must be different from the current one")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    db.refresh(user)
    # Every older token stops working. The caller gets a fresh one so this device stays signed in.
    return _token_response(user)


@router.get("/me/stats", response_model=StatsOut)
def my_stats(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    def count(model, *conditions):
        return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0

    return StatsOut(
        chats=count(Chat, Chat.user_id == user.id),
        messages=db.scalar(
            select(func.count()).select_from(Message).join(Chat, Message.chat_id == Chat.id).where(Chat.user_id == user.id)
        )
        or 0,
        documents=count(Document, Document.user_id == user.id),
        drafts=count(Draft, Draft.user_id == user.id),
        cases=count(Case, Case.user_id == user.id),
    )


@router.get("/me/export")
def export_my_data(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Everything NyayaSaathi stores about the user, as one downloadable JSON file."""
    chats = db.scalars(
        select(Chat).options(selectinload(Chat.messages)).where(Chat.user_id == user.id).order_by(Chat.id)
    ).all()
    documents = db.scalars(select(Document).where(Document.user_id == user.id).order_by(Document.id)).all()
    drafts = db.scalars(select(Draft).where(Draft.user_id == user.id).order_by(Draft.id)).all()
    cases = db.scalars(
        select(Case).options(selectinload(Case.evidence)).where(Case.user_id == user.id).order_by(Case.id)
    ).all()
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": {"name": user.name, "email": user.email, "created_at": user.created_at.isoformat()},
        "chats": [
            {
                "title": c.title,
                "created_at": c.created_at.isoformat(),
                "messages": [
                    {"role": m.role, "text": m.text, "citations": m.citations, "created_at": m.created_at.isoformat()}
                    for m in c.messages
                ],
            }
            for c in chats
        ],
        "documents": [
            {
                "filename": d.filename,
                "size_bytes": d.size_bytes,
                "summary": d.summary,
                "flagged_clauses": d.flagged_clauses,
                "next_steps": d.next_steps,
                "uploaded_at": d.uploaded_at.isoformat(),
            }
            for d in documents
        ],
        "cases": [
            {
                "title": c.title,
                "status": c.status,
                "language": c.language,
                "problem": c.problem,
                "facts": c.facts,
                "analysis": c.analysis,
                "evidence": [
                    {
                        "filename": e.filename,
                        "kind": e.kind,
                        "status": e.status,
                        "extracted": e.extracted,
                        "uploaded_at": e.uploaded_at.isoformat(),
                    }
                    for e in c.evidence
                ],
                "draft_ids": c.draft_ids,
                "created_at": c.created_at.isoformat(),
                "updated_at": c.updated_at.isoformat(),
            }
            for c in cases
        ],
        "drafts": [
            {
                "type": d.draft_type,
                "title": d.title,
                "content": d.content,
                "details": d.details,
                "created_at": d.created_at.isoformat(),
            }
            for d in drafts
        ],
    }
    return JSONResponse(data, headers={"Content-Disposition": 'attachment; filename="nyayasaathi-my-data.json"'})


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    body: DeleteAccount, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Permanently deletes the account with all its chats, documents, cases (and their proof files) and drafts."""
    _confirm_password(request, user, body.password, "delete-account")
    files = [d.stored_path for d in db.scalars(select(Document).where(Document.user_id == user.id)).all()]
    user_id = user.id
    db.delete(user)  # chats, messages, documents and drafts are removed with it
    db.commit()  # rows first: if this fails, no file has been touched
    for path in files:
        try:
            os.remove(path)
        except OSError:
            pass
    # proof files of every case, then the (now empty) folders
    shutil.rmtree(os.path.join(config.UPLOAD_DIR, str(user_id), "cases"), ignore_errors=True)
    try:
        os.rmdir(os.path.join(config.UPLOAD_DIR, str(user_id)))
    except OSError:
        pass
