import os
import uuid
from config import Config


def get_s3_client():
    import boto3
    from botocore.config import Config as BotoConfig
    return boto3.client(
        "s3",
        endpoint_url=Config.S3_ENDPOINT,
        aws_access_key_id=Config.S3_ACCESS_KEY,
        aws_secret_access_key=Config.S3_SECRET_KEY,
        config=BotoConfig(signature_version="s3v4"),
    )


def generate_upload_key(filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return f"{uuid.uuid4().hex}.{ext}" if ext else uuid.uuid4().hex


def save_file_local(file, filename):
    """로컬 저장"""
    key = generate_upload_key(filename)
    path = os.path.join(Config.UPLOAD_FOLDER, key)
    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
    file.save(path)
    return f"/uploads/{key}", os.path.getsize(path)


def get_presigned_upload_url(filename, content_type="application/octet-stream"):
    """S3 직접 업로드용 presigned URL 생성 (서버 우회)"""
    client = get_s3_client()
    key = generate_upload_key(filename)
    url = client.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": Config.S3_BUCKET,
            "Key": key,
            "ContentType": content_type,
        },
        ExpiresIn=3600,
    )
    if Config.S3_PUBLIC_URL:
        public_url = f"{Config.S3_PUBLIC_URL.rstrip('/')}/{key}"
    else:
        public_url = f"{Config.S3_ENDPOINT}/{Config.S3_BUCKET}/{key}"
    return {"upload_url": url, "public_url": public_url, "key": key}


def save_file_s3(file, filename):
    """S3 호환 스토리지에 서버 경유 업로드 (소형 파일용)"""
    client = get_s3_client()
    key = generate_upload_key(filename)
    file.seek(0, 2)
    file_size = file.tell()
    file.seek(0)
    client.upload_fileobj(file, Config.S3_BUCKET, key)
    if Config.S3_PUBLIC_URL:
        url = f"{Config.S3_PUBLIC_URL.rstrip('/')}/{key}"
    else:
        url = f"{Config.S3_ENDPOINT}/{Config.S3_BUCKET}/{key}"
    return url, file_size


def save_file(file, filename):
    """설정에 따라 적절한 저장소에 파일 저장"""
    if Config.STORAGE_TYPE == "s3":
        return save_file_s3(file, filename)
    return save_file_local(file, filename)


def delete_file(file_url):
    """파일 삭제"""
    if Config.STORAGE_TYPE == "s3" and file_url:
        try:
            client = get_s3_client()
            key = file_url.rsplit("/", 1)[-1]
            client.delete_object(Bucket=Config.S3_BUCKET, Key=key)
        except Exception:
            pass
    elif file_url and file_url.startswith("/uploads/"):
        path = file_url.lstrip("/")
        if os.path.exists(path):
            os.remove(path)
