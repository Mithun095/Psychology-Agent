"""
ASGI guard for every HTTP response: a request-body cap and API security headers.

Pure ASGI (not BaseHTTPMiddleware) so it can count streamed/chunked bodies; WebSocket
scopes pass through untouched (uvicorn's --ws-max-size caps frames).
"""

MAX_BODY = 1024 * 1024             # JSON APIs: nothing legitimate is near 1 MB
MAX_UPLOAD = 11 * 1024 * 1024      # /chat/transcribe: 10 MB audio + multipart overhead
MAX_CREDENTIAL = 6 * 1024 * 1024   # /professionals/me/credential: 5 MB file + form fields

_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    # Health data: never let a browser or shared proxy cache an API response.
    (b"cache-control", b"no-store"),
    (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
]


async def _send_413(send):
    body = b'{"detail":"Request body too large"}'
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()), *_HEADERS]})
    await send({"type": "http.response.body", "body": body})


class HttpGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        limit = (MAX_UPLOAD if path.endswith("/transcribe")
                 else MAX_CREDENTIAL if path.endswith("/me/credential") else MAX_BODY)
        declared = dict(scope["headers"]).get(b"content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            return await _send_413(send)

        seen = 0
        started = rejected = False

        async def capped_receive():
            # Chunked bodies carry no Content-Length: count as they stream. On overflow
            # answer 413 ourselves and tell the app the client left, so it stops reading.
            nonlocal seen, rejected
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > limit:
                    if not started and not rejected:
                        rejected = True
                        await _send_413(send)
                    return {"type": "http.disconnect"}
            return msg

        async def secured_send(msg):
            nonlocal started
            if rejected:
                return  # we already answered 413; drop the app's error response
            if msg["type"] == "http.response.start":
                started = True
                have = {k.lower() for k, _ in msg.get("headers", [])}
                msg = {**msg, "headers": [*msg.get("headers", []),
                                          *(h for h in _HEADERS if h[0] not in have)]}
            await send(msg)

        try:
            await self.app(scope, capped_receive, secured_send)
        except Exception:
            if not rejected:
                raise
            # else: the app's ClientDisconnect from our cut-off; the 413 is already sent.
