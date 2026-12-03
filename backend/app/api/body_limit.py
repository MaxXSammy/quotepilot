"""Refuse oversized request bodies before anything parses them."""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# The largest regular request is a decision with three long texts.
MAX_REQUEST_BYTES = 128 * 1024


class BodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Uploads have their own, larger limit and check it while reading.
        if scope["type"] != "http" or scope["path"].endswith("/documents"):
            await self.app(scope, receive, send)
            return
        messages: list[Message] = []
        size = 0
        while True:
            message = await receive()
            messages.append(message)
            size += len(message.get("body", b""))
            if size > MAX_REQUEST_BYTES:
                refusal = JSONResponse({"detail": "Die Anfrage ist zu groß."}, 413)
                await refusal(scope, receive, send)
                return
            if message["type"] != "http.request" or not message.get("more_body"):
                break

        async def replay() -> Message:
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, send)
