import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

UPLOADS_DIR = ROOT_DIR / "uploads"
OUTPUTS_DIR = ROOT_DIR / "outputs"
CALENDAR_FILE = ROOT_DIR / "calendar.json"

UPLOADS_DIR.mkdir(exist_ok=True)
OUTPUTS_DIR.mkdir(exist_ok=True)


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


class Settings:
    # OpenRouter
    openrouter_api_key = os.getenv("OPENROUTER_API_KEY", "")
    openrouter_model = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
    openrouter_site_url = os.getenv("OPENROUTER_SITE_URL", "http://localhost:8000")
    openrouter_app_name = os.getenv("OPENROUTER_APP_NAME", "content-automation-demo")

    # Video generation (Pollinations.ai -- free, no API key, no signup)
    video_ratio = os.getenv("VIDEO_RATIO", "720:1280")
    segment_duration = int(os.getenv("SEGMENT_DURATION", "5"))
    num_video_segments = int(os.getenv("NUM_VIDEO_SEGMENTS", "3"))

    # Instagram Graph API
    ig_business_account_id = os.getenv("IG_BUSINESS_ACCOUNT_ID", "")
    ig_access_token = os.getenv("IG_ACCESS_TOKEN", "")
    graph_api_version = os.getenv("GRAPH_API_VERSION", "v21.0")

    # ngrok / local hosting
    ngrok_authtoken = os.getenv("NGROK_AUTHTOKEN", "")
    local_file_server_port = int(os.getenv("LOCAL_FILE_SERVER_PORT", "8899"))

    # TTS
    tts_voice = os.getenv("TTS_VOICE", "en-US-AriaNeural")

    # Safety switches
    mock_video_gen = _bool("MOCK_VIDEO_GEN", False)
    skip_publish = _bool("SKIP_PUBLISH", False)


settings = Settings()
