from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import ai_rate_limit, get_current_user
from app.errors import ai_unavailable
from app.models import Chat, Message, User, utcnow
from app.schemas import AIAnswer, AskRequest, AskResponse, ChatDetail, ChatRename, ChatSummary, MessageOut
from app.services import ai_service

router = APIRouter(tags=["chat"])


def _get_chat_or_404(db: Session, chat_id: int, user_id: int) -> Chat:
    chat = db.scalar(
        select(Chat).options(selectinload(Chat.messages)).where(Chat.id == chat_id, Chat.user_id == user_id)
    )
    if chat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    return chat


def _make_title(question: str) -> str:
    q = " ".join(question.split())
    return q if len(q) <= 60 else q[:57] + "..."


@router.post("/chat/ask", response_model=AskResponse)
def ask(body: AskRequest, db: Session = Depends(get_db), user: User = Depends(ai_rate_limit)):
    question = body.question.strip()
    if len(question) < 3:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Question is too short")

    if body.chat_id is not None:
        chat = _get_chat_or_404(db, body.chat_id, user.id)
    else:
        chat = Chat(user_id=user.id, title=_make_title(question))
        db.add(chat)
        db.flush()

    history = [{"role": m.role, "text": m.text} for m in chat.messages] if chat.messages else []

    user_msg = Message(chat_id=chat.id, role="user", text=question, citations=[])
    db.add(user_msg)
    db.flush()

    # ---- the AI/RAG hook: see app/services/ai_service.py ----
    # The result is validated, so a malformed answer becomes a clean 502 instead of bad data in the database.
    try:
        result = AIAnswer.model_validate(ai_service.answer_question(question, history))
    except Exception as exc:  # nothing has been saved yet: the transaction is rolled back
        raise ai_unavailable(exc)

    assistant_msg = Message(
        chat_id=chat.id,
        role="assistant",
        text=result.answer,
        citations=[c.model_dump() for c in result.citations],
    )
    db.add(assistant_msg)
    chat.updated_at = utcnow()
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return AskResponse(
        chat_id=chat.id,
        user_message=MessageOut.model_validate(user_msg),
        assistant_message=MessageOut.model_validate(assistant_msg),
    )


@router.get("/chats", response_model=list[ChatSummary])
def list_chats(
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Chat).where(Chat.user_id == user.id).order_by(Chat.updated_at.desc(), Chat.id.desc()).limit(limit)
    return db.scalars(stmt).all()


@router.get("/chats/{chat_id}", response_model=ChatDetail)
def get_chat(chat_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get_chat_or_404(db, chat_id, user.id)


@router.patch("/chats/{chat_id}", response_model=ChatSummary)
def rename_chat(
    chat_id: int, body: ChatRename, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    chat = _get_chat_or_404(db, chat_id, user.id)
    chat.title = body.title.strip()
    db.commit()
    db.refresh(chat)
    return chat


@router.delete("/chats/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(chat_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    chat = _get_chat_or_404(db, chat_id, user.id)
    db.delete(chat)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
