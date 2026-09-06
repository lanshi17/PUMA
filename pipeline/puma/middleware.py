from starlette.responses import JSONResponse


class BodyLimitMiddleware:
    """Bound bytes received even when clients omit Content-Length or use chunked encoding."""

    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        length = dict(scope.get("headers", [])).get(b"content-length")
        if length is not None:
            try:
                amount = int(length)
                if amount < 0:
                    raise ValueError("negative length")
            except ValueError:
                await JSONResponse({"detail": "无效 Content-Length"}, 400)(scope, receive, send)
                return
            if amount > self.max_bytes:
                await JSONResponse({"detail": "请求体超过大小限制"}, 413)(scope, receive, send)
                return
        chunks = []
        size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body", b"")
            size += len(body)
            if size > self.max_bytes:
                await JSONResponse({"detail": "请求体超过大小限制"}, 413)(scope, receive, send)
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break
        replayed = False

        async def buffered_receive():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, buffered_receive, send)
