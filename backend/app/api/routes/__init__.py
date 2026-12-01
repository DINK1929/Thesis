"""API routes module."""
from app.api.routes import health
from app.api.routes import devices
from app.api.routes import incidents

__all__ = ["health", "devices", "incidents"]
