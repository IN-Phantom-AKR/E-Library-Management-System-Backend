from fastapi import Request, Response
from app.services.cache_service import cache_get, cache_set

IDEMPOTENCY_TTL = 3600  # 1 hour

async def idempotency_middleware(request: Request, call_next):
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return await call_next(request)

    key = request.headers.get("Idempotency-Key")
    if not key:
        return await call_next(request)

    cache_key = f"idem:{request.url.path}:{key}"
    cached = cache_get(cache_key)
    if cached:
        return Response(content=cached["body"], status_code=cached["status"], media_type="application/json")

    response = await call_next(request)
    if 200 <= response.status_code < 300:
        body = b""
        async for chunk in response.body_iterator:
            body += chunk
        cache_set(cache_key, {"status": response.status_code, "body": body.decode()}, IDEMPOTENCY_TTL)
        return Response(content=body, status_code=response.status_code, media_type="application/json")
    return response