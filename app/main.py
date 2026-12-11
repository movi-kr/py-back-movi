import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.logging import setup_logging
from app.db.engine import create_db_engine, create_session_factory

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)

    engine = create_db_engine(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "%s started (env=%s, db=%s)",
            settings.app_name,
            settings.app_env,
            "configured" if engine else "not configured",
        )
        yield
        if engine is not None:
            engine.dispose()
        logger.info("%s stopped", settings.app_name)

    application = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)
    application.state.settings = settings
    application.state.db_engine = engine
    application.state.session_factory = create_session_factory(engine) if engine else None
    application.include_router(health_router)
    return application


app = create_app()
