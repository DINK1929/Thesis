import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.staticfiles import StaticFiles
from app.api.routes import health, devices, incidents, cameras
from app.core.config import settings
from app.services.camera_stream import camera_stream_manager

STATIC_DIR = Path(__file__).resolve().parent / "static"
LAN_ORIGIN_REGEX = (
    r"^https?://(localhost|127\.0\.0\.1|"
    r"10\.\d+\.\d+\.\d+|"
    r"192\.168\.\d+\.\d+|"
    r"172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?$"
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize schema & load persisted state from PostgreSQL, then start background tasks & camera streams
    print(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}...")
    devices.init_db_and_load_state()
    camera_stream_manager.start_configured_streams()
    schedule_task = asyncio.create_task(devices.schedule_monitor_loop())
    incident_task = asyncio.create_task(incidents.incident_retention_cleaner_loop())
    try:
        yield
    finally:
        print(f"Shutting down {settings.PROJECT_NAME}...")
        camera_stream_manager.stop_all_streams()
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
        docs_url=None,
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # CORS configuration (localhost + private LAN subnets for offline access)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_origin_regex=LAN_ORIGIN_REGEX,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/docs", include_in_schema=False)
    async def offline_swagger_ui():
        return get_swagger_ui_html(
            openapi_url=application.openapi_url,
            title=f"{settings.PROJECT_NAME} - Swagger UI",
            swagger_js_url="/static/swagger-ui/swagger-ui-bundle.js",
            swagger_css_url="/static/swagger-ui/swagger-ui.css",
            swagger_favicon_url="",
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

    # Tapo C310 CCTV Camera Stream & Config endpoints (/cameras and /api/v1/cameras)
    application.include_router(cameras.router)
    application.include_router(cameras.router, prefix=settings.API_V1_STR)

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
