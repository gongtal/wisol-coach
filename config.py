import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "wisol-coach-secret-key-change-me")
    DATABASE = os.getenv("DATABASE", "wisol_coach.db")

    # 파일 저장 방식: "local" 또는 "s3"
    STORAGE_TYPE = os.getenv("STORAGE_TYPE", "local")
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "uploads")
    MAX_CONTENT_LENGTH = 500 * 1024 * 1024  # 500MB

    # S3 호환 스토리지 (Cloudflare R2 / Supabase Storage)
    S3_ENDPOINT = os.getenv("S3_ENDPOINT", "")
    S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "")
    S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "")
    S3_BUCKET = os.getenv("S3_BUCKET", "wisol-coach")
    S3_PUBLIC_URL = os.getenv("S3_PUBLIC_URL", "")

    ALLOWED_EXTENSIONS = {
        "recording": {"mp3", "wav", "m4a", "ogg", "aac", "wma"},
        "document": {"pdf", "doc", "docx", "hwp", "hwpx", "xlsx", "xls", "ppt", "pptx", "txt"},
        "image": {"jpg", "jpeg", "png", "gif", "webp"},
    }
