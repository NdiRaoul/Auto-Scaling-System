"""Entry point for the Auto Scaling System."""

import logging

import uvicorn

from auto_scaling_system.api import app  # noqa: F401 — re-exported for uvicorn
from auto_scaling_system.config import settings


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


if __name__ == "__main__":
    configure_logging()
    logger = logging.getLogger(__name__)
    logger.info("Starting %s v%s on http://%s:%s", settings.app_name, settings.app_version, settings.host, settings.port)
    uvicorn.run(
        "auto_scaling_system.api:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level="warning",
    )
