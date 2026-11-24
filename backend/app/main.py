import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import health, devices, incidents
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup tasks: start background time-based schedule monitor (7:00 PM auto-shutoff) & 3-day incident retention cleaner
    print(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}...")
    schedule_task = asyncio.create_task(devices.schedule_monitor_loop())
    incident_task = asyncio.create_task(incidents.incident_retention_cleaner_loop())
    yield
    # Shutdown tasks: cancel background tasks
    print(f"Shutting down {settings.PROJECT_NAME}...")
    schedule_task.cancel()
    incident_task.cancel()
    try:
        await schedule_task
    except asyncio.CancelledError:
        pass
    try:
        await incident_task
    except asyncio.CancelledError:
        pass


def create_application() -> FastAPI:
    application = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        openapi_url=f"{settings.API_V1_STR}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # CORS configuration
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Direct health check (/health) and versioned health check (/api/v1/health)
    application.include_router(health.router)
    application.include_router(health.router, prefix=settings.API_V1_STR)

    # Smart Devices endpoints (/devices and /api/v1/devices)
    application.include_router(devices.router)
    application.include_router(devices.router, prefix=settings.API_V1_STR)

    # AI Detection Incidents & Approvals endpoints (/incidents and /api/v1/incidents)
    application.include_router(incidents.router)
    application.include_router(incidents.router, prefix=settings.API_V1_STR)

    @application.get("/", tags=["Root"])
    async def root():
        return {
            "message": f"Welcome to {settings.PROJECT_NAME}",
            "version": settings.VERSION,
            "docs": "/docs",
            "health": "/health",
        }

    return application


app = create_application()
