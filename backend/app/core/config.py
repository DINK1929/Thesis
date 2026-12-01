from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Thesis Backend API"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"
    
    # Server settings
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = True

    # Database settings
    DATABASE_URL: str = "postgresql://thesis_user:thesis_password@database:5432/thesis_db"

    # TP-Link Tapo Smart Plug settings (Local LAN control for the 4 Classroom E-Fans)
    TAPO_ENABLED: bool = False
    TAPO_PLUG_IP: str = ""
    TAPO_USERNAME: str = ""
    TAPO_PASSWORD: str = ""
    TAPO_PLUG_MODEL: str = "generic"

    # Tuya Smart Wi-Fi Wall Switch settings (Local LAN control for the 2 Classroom Lights)
    TUYA_LIGHTS_ENABLED: bool = False
    TUYA_SWITCH_1_ID: str = ""
    TUYA_SWITCH_1_IP: str = ""
    TUYA_SWITCH_1_KEY: str = ""
    TUYA_SWITCH_1_VERSION: str = "auto"
    TUYA_SWITCH_1_DPS: str = "1"
    TUYA_SWITCH_2_ID: str = ""
    TUYA_SWITCH_2_IP: str = ""
    TUYA_SWITCH_2_KEY: str = ""
    TUYA_SWITCH_2_VERSION: str = "auto"
    TUYA_SWITCH_2_DPS: str = "1"

    # CORS configuration
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5000",
        "http://localhost:5173",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8000",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
