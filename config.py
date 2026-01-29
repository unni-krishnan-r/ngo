import os
class Config:
    # ——— SECURITY ———
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev_secret_key_change_later"

    # ——— DATABASE ———
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or "sqlite:///site.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

# ——— API KEYS ———
# Read key from environment
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

UPLOAD_FOLDER = "static/uploads"
MAX_CONTENT_LENGTH = 25 * 1024 * 1024   # 25MB upload limit
ALLOWED_IMAGE = {"png", "jpg", "jpeg"}
ALLOWED_AUDIO = {"wav", "mp3", "webm", "m4a"}
ALLOWED_VIDEO = {"mp4", "mov", "mkv", "webm"}