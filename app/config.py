import os
from dotenv import load_dotenv

load_dotenv()  # загружает .env

class Settings:
    MQTT_HOST: str = os.getenv("MQTT_HOST", "localhost")
    MQTT_PORT: int = int(os.getenv("MQTT_PORT", 1883))
    MQTT_USER: str | None = os.getenv("MQTT_USER")
    MQTT_PASSWORD: str | None = os.getenv("MQTT_PASSWORD")

    MAIN_RTSP_URL: str | None = os.getenv("MAIN_RTSP_URL")

settings = Settings()