import logging
from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.core.config import settings

logger = logging.getLogger("elibrary.errors")


async def error_handler(request: Request, exc: Exception):
    if isinstance(exc, IntegrityError):
        msg = str(exc.orig) if getattr(exc, "orig", None) else str(exc)
        if "UNIQUE constraint failed" in msg or "duplicate key value" in msg:
            return JSONResponse(status_code=409, content={"error": "Duplicate entry"})

    # Always log the full exception server-side so it isn't lost.
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)

    # Only echo the raw error text back to the client in DEBUG mode; otherwise
    # return a generic message so internals aren't leaked to API consumers.
    detail = str(exc) if settings.DEBUG else "Internal server error"
    return JSONResponse(status_code=500, content={"error": detail})
