from datetime import datetime, timezone
from fastapi import APIRouter, status
from pydantic import BaseModel, Field
from app.core.config import settings

router = APIRouter(tags=["Health"])


class HealthCheckResponse(BaseModel):
    status: str = Field(default="ok", examples=["ok"])
    app: str = Field(default=settings.PROJECT_NAME, examples=["Thesis Backend API"])
    version: str = Field(default=settings.VERSION, examples=["0.1.0"])
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        examples=["2026-11-08T10:30:00Z"]
    )


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    status_code=status.HTTP_200_OK,
    summary="Health Check",
    description="Check whether the API service is alive and healthy.",
)
async def health_check() -> HealthCheckResponse:
    """Returns application health status and current timestamp."""
    return HealthCheckResponse(
        status="ok",
        app=settings.PROJECT_NAME,
        version=settings.VERSION,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
