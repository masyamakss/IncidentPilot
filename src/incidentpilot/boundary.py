"""Limit the actual request body before the multipart parser sees any bytes."""

from starlette.responses import JSONResponse

from .investigation import MAX_LOG_BYTES

MAX_BODY = MAX_LOG_BYTES + 16_384


class RequestBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        method = scope["method"]
        if method not in {"GET", "HEAD", "OPTIONS"}:
            origin = headers.get(b"origin")
            expected = scope["scheme"].encode() + b"://" + headers.get(b"host", b"")
            if (origin is not None and origin != expected) or headers.get(
                b"sec-fetch-site"
            ) == b"cross-site":
                return await JSONResponse({"detail": "Cross-site writes are disabled."}, 403)(
                    scope, receive, send
                )
        if method in {"POST", "PUT", "PATCH", "DELETE"}:
            limit = (
                MAX_BODY
                if scope["path"] in ("/api/v1/cases", "/api/v1/incidents/analyze")
                else 4096
            )
            chunks = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                part = message.get("body", b"")
                if len(chunks) + len(part) > limit:
                    return await JSONResponse({"detail": "Request exceeds the size limit."}, 413)(
                        scope, receive, send
                    )
                chunks.extend(part)
                if not message.get("more_body"):
                    break
            original_receive = receive
            delivered = False

            async def replay():
                nonlocal delivered
                if delivered:
                    return await original_receive()
                delivered = True
                return {"type": "http.request", "body": bytes(chunks), "more_body": False}

            receive = replay

        async def secured(message):
            if message["type"] == "http.response.start":
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cache-control", b"no-store"),
                    (b"x-frame-options", b"DENY"),
                ]
                extra.append(
                    (
                        b"content-security-policy",
                        b"default-src 'self'; script-src 'self'; style-src 'self'; "
                        b"img-src 'self' data:; connect-src 'self'; form-action 'self'; "
                        b"object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
                    )
                )
                message["headers"] = [*message["headers"], *extra]
            await send(message)

        return await self.app(scope, receive, secured)
