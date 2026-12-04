"""Turns a crash inside the AI/RAG code into a clean API error instead of an unhandled 500."""
import logging

from fastapi import HTTPException, status

log = logging.getLogger("nyayasaathi.ai")


def ai_unavailable(exc: Exception) -> HTTPException:
    log.exception("AI service failed: %s", exc)
    if getattr(exc, "not_configured", False):
        # a setup problem, not an outage: say what to do instead of "try again"
        return HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The AI service is not set up on this server. Set LLM_PROVIDER=fake (demo) or add "
            "GEMINI_API_KEY and LLM_MODEL in backend/.env, then restart the backend.",
        )
    return HTTPException(
        status.HTTP_502_BAD_GATEWAY,
        "The AI service is temporarily unavailable. Please try again in a moment.",
    )
