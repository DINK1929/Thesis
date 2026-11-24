from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import health, devices
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup tasks (e.g. database connections, warm up)
    print(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}...")
    yield
    # Shutdown tasks (e.g. clean up connections)
    print(f"Shutting down {settings.PROJECT_NAME}...")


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
