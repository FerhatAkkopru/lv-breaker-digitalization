"""Builds the FastAPI application around a ready Services object."""

from fastapi import FastAPI, Request, Response

from app.adapters.inbound.api.errors import add_error_handlers
from app.adapters.inbound.api.routes import router
from app.adapters.inbound.api.services import Services
from app.version import VERSION

# Sent with every answer, also when the API is reached directly (without nginx in front):
# no MIME sniffing, never inside a frame, no address leaked to other sites.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


def create_app(services: Services) -> FastAPI:
    app = FastAPI(
        title="LV breaker digitalization",
        description="Reads circuit breaker labels from photos, lets a person review and approve them.",
        version=VERSION,
    )
    app.state.services = services
    app.state.authenticator = services.authenticator
    add_error_handlers(app)
    app.include_router(router)

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        # Order data changes with every decision and names the customer's devices: not kept by any cache,
        # unless the route says otherwise (a stored photo never changes and may be kept).
        if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
        return response

    return app
