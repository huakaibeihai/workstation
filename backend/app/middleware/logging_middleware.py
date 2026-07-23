import time
import logging

logger = logging.getLogger("middleware")


class LoggingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        start = time.monotonic()

        await self.app(scope, receive, send)

        elapsed_ms = (time.monotonic() - start) * 1000
        logger.info(
            "%s %s -> %dms",
            scope["method"],
            scope["path"],
            int(elapsed_ms),
        )
