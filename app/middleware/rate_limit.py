from fastapi import Request, HTTPException
import time
from collections import defaultdict

# Store request timestamps per IP
requests_store = defaultdict(list)
WINDOW = 60          # seconds
MAX_REQUESTS = 100   # per window

async def rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host
    now = time.time()
    requests_store[client_ip] = [t for t in requests_store[client_ip] if now - t < WINDOW]
    if len(requests_store[client_ip]) >= MAX_REQUESTS:
        raise HTTPException(429, "Too many requests, please slow down")
    requests_store[client_ip].append(now)
    return await call_next(request)