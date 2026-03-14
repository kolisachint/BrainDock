"""Entrypoint for the BrainDock brain-core service."""

import uvicorn

from .api import app
from .config import settings


def main() -> None:
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
