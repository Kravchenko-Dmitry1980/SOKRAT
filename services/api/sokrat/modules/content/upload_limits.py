"""ASGI request-body bounds for API requests and multipart file uploads."""

from __future__ import annotations

import json
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_MULTIPART_BODY_BYTES = 101 * 1024 * 1024
MAX_API_BODY_BYTES = 256 * 1024


class UploadBodyTooLarge(Exception):
    """Raised when the complete multipart body crosses its hard request limit."""


class UploadBodyLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        max_bytes: int = MAX_MULTIPART_BODY_BYTES,
        max_api_bytes: int = MAX_API_BODY_BYTES,
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.max_api_bytes = max_api_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "").upper()
        path = scope.get("path", "")
        if not path.startswith("/api/v1/"):
            await self.app(scope, receive, send)
            return

        headers = scope.get("headers", [])
        content_type = next(
            (
                value.decode("latin-1", errors="ignore").split(";", 1)[0].strip().lower()
                for key, value in headers
                if key.lower() == b"content-type"
            ),
            "",
        )
        is_upload = (
            path == "/api/v1/author/assets"
            and method == "POST"
            and content_type == "multipart/form-data"
        )
        body_limit = self.max_bytes if is_upload else self.max_api_bytes

        content_length_values = [
            value for key, value in headers if key.lower() == b"content-length"
        ]
        if len(content_length_values) > 1 or (
            content_length_values and not content_length_values[0].isdigit()
        ):
            await self._reject(
                send,
                status=400,
                code="INVALID_CONTENT_LENGTH",
                message="Заголовок Content-Length некорректен.",
            )
            return

        if is_upload and not content_length_values:
            await self._reject(
                send,
                status=411,
                code="CONTENT_LENGTH_REQUIRED",
                message="Для загрузки файла требуется заголовок Content-Length.",
            )
            return

        content_length = content_length_values[0] if content_length_values else b""
        normalized_content_length = content_length.lstrip(b"0") or b"0"
        limit = str(body_limit).encode("ascii")
        is_declared_oversize = len(normalized_content_length) > len(limit) or (
            len(normalized_content_length) == len(limit) and normalized_content_length > limit
        )
        if is_declared_oversize:
            await self._reject(send)
            return

        if not is_upload:
            buffered_body = bytearray()
            while True:
                message = await receive()
                if message.get("type") == "http.disconnect":
                    return
                if message.get("type") != "http.request":
                    return

                chunk = message.get("body", b"")
                if len(buffered_body) + len(chunk) > body_limit:
                    await self._reject(send)
                    return
                buffered_body.extend(chunk)
                if not message.get("more_body", False):
                    break

            replayed = False
            body = bytes(buffered_body)

            async def replay_receive() -> Message:
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return await receive()

            await self.app(scope, replay_receive, send)
            return

        received = 0
        response_started = False

        async def bounded_receive() -> Message:
            nonlocal received
            message = await receive()
            if message.get("type") == "http.request":
                received += len(message.get("body", b""))
                if received > body_limit:
                    raise UploadBodyTooLarge
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, bounded_receive, tracked_send)
        except UploadBodyTooLarge:
            if not response_started:
                await self._reject(send)

    @staticmethod
    async def _reject(
        send: Send,
        *,
        status: int = 413,
        code: str = "PAYLOAD_TOO_LARGE",
        message: str = "Размер запроса превышает разрешённый предел.",
    ) -> None:
        request_id = str(uuid4())
        payload = json.dumps(
            {
                "error": {
                    "code": code,
                    "message": message,
                    "request_id": request_id,
                    "retryable": False,
                }
            },
            ensure_ascii=False,
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                    (b"x-request-id", request_id.encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})
