"""Builds the FastAPI application around a ready Services object."""

from fastapi import FastAPI

from app.adapters.inbound.api.errors import add_error_handlers
from app.adapters.inbound.api.routes import router
from app.adapters.inbound.api.services import Services


def create_app(services: Services) -> FastAPI:
    app = FastAPI(
        title="LV breaker digitalization",
        description="Reads circuit breaker labels from photos, lets a person review and approve them.",
        version="0.4.0",
    )
    app.state.services = services
    app.state.authenticator = services.authenticator
    add_error_handlers(app)
    app.include_router(router)
    return app
