"""CamPhantom configuration — set values with environment variables (or a .env file)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
DATA_DIR = Path(os.getenv("DATA_DIR") or str(BASE_DIR / "data"))
MEDIA_DIR = DATA_DIR / "media"
DB_PATH = DATA_DIR / "camphantom.db"

# --- Telegram ---
# From @BotFather
BOT_TOKEN = os.getenv("BOT_TOKEN", "PUT_YOUR_BOT_TOKEN_HERE")

# Public URL of this server (must be https for camera access to work in browsers!)
# On Render this is filled automatically from RENDER_EXTERNAL_URL.
# Order: PUBLIC_URL env -> Render's own URL -> localhost
PUBLIC_URL = (
    os.getenv("PUBLIC_URL")
    or os.getenv("RENDER_EXTERNAL_URL")
    or "http://127.0.0.1:8080"
).rstrip("/")

HOST = os.getenv("HOST", "0.0.0.0")
# Render injects PORT automatically.
PORT = int(os.getenv("PORT", "8080"))

# --- Admin web panel ---
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASS", "camphantom")
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-key-please")

# Telegram IDs allowed to use admin commands (comma separated, e.g. "123456789,987654321")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.strip().isdigit()}

# --- Limits ---
FREE_LINKS_PER_DAY = int(os.getenv("FREE_LINKS_PER_DAY", "3"))
MAX_CAPTURE_SECONDS = int(os.getenv("MAX_CAPTURE_SECONDS", "60"))
MAX_CAPTURE_BYTES = int(os.getenv("MAX_CAPTURE_BYTES", str(48 * 1024 * 1024)))

DATA_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
