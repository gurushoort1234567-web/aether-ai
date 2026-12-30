"""User-scoped Neon Object Storage adapter for AETHER AI."""
from __future__ import annotations
import hashlib, os, re, uuid
from datetime import datetime, timezone
from typing import Any
from agent_core import _connect, _require_user

MAX_UPLOAD_BYTES = 10 * 1024 * 1024

def _s3_client():
    names = ("AETHER_STORAGE_BUCKET", "AWS_ENDPOINT_URL_S3", "AWS_REGION", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
    values = {name: os.environ.get(name, "").strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise RuntimeError("Neon Object Storage is not configured; missing: " + ", ".join(missing))
    try:
        import boto3
        from botocore.config import Config
    except ImportError as exc:
        raise RuntimeError("Install boto3 to use Neon Object Storage.") from exc
    client = boto3.client("s3", endpoint_url=values["AWS_ENDPOINT_URL_S3"],
        region_name=values["AWS_REGION"], aws_access_key_id=values["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=values["AWS_SECRET_ACCESS_KEY"],
        config=Config(s3={"addressing_style": "path"}))
    return client, values["AETHER_STORAGE_BUCKET"]

def _ensure_metadata_table(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS stored_objects (
        object_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, bucket TEXT NOT NULL,
        object_key TEXT NOT NULL UNIQUE, filename TEXT NOT NULL,
        content_type TEXT NOT NULL, size_bytes BIGINT NOT NULL, sha256 TEXT NOT NULL,
        created_at TEXT NOT NULL, FOREIGN KEY (user_id) REFERENCES users(user_id))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_stored_objects_user_created ON stored_objects(user_id, created_at)")

def _safe_filename(filename: str) -> str:
    if not isinstance(filename, str):
        raise ValueError("Filename must be text.")
    name = filename.strip().replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    if not name or name in {".", ".."} or len(name) > 180:
        raise ValueError("Filename is invalid or too long.")
    return name

def upload_object(user_id: str, filename: str, content: bytes,
                  content_type: str = "application/octet-stream",
                  db_path: str | None = None) -> dict[str, Any]:
    name = _safe_filename(filename)
    if not isinstance(content, bytes) or not content:
        raise ValueError("File content must be non-empty bytes.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds the 10 MiB upload limit.")
    if not isinstance(content_type, str) or not content_type.strip() or len(content_type) > 160:
        raise ValueError("Content type is invalid.")
    client, bucket = _s3_client()
    object_id = str(uuid.uuid4())
    object_key = f"users/{user_id}/{object_id}/{name}"
    digest = hashlib.sha256(content).hexdigest()
    created_at = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        _ensure_metadata_table(conn)
    client.put_object(Bucket=bucket, Key=object_key, Body=content,
        ContentType=content_type.strip(), Metadata={"sha256": digest})
    try:
        with _connect(db_path) as conn:
            _require_user(conn, user_id)
            _ensure_metadata_table(conn)
            conn.execute("""INSERT INTO stored_objects
                (object_id,user_id,bucket,object_key,filename,content_type,size_bytes,sha256,created_at)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (object_id,user_id,bucket,object_key,name,content_type.strip(),len(content),digest,created_at))
    except Exception:
        try:
            client.delete_object(Bucket=bucket, Key=object_key)
        except Exception:
            pass
        raise
    return {"object_id":object_id,"filename":name,"content_type":content_type.strip(),
        "size_bytes":len(content),"sha256":digest,"created_at":created_at,"status":"uploaded"}

def list_user_objects(user_id: str, limit: int = 50,
                      db_path: str | None = None) -> list[dict[str, Any]]:
    if isinstance(limit,bool) or not isinstance(limit,int) or not 1 <= limit <= 100:
        raise ValueError("Limit must be an integer from 1 to 100.")
    with _connect(db_path) as conn:
        _require_user(conn,user_id)
        _ensure_metadata_table(conn)
        rows=conn.execute("""SELECT object_id,filename,content_type,size_bytes,sha256,created_at
            FROM stored_objects WHERE user_id=? ORDER BY created_at DESC LIMIT ?""",(user_id,limit)).fetchall()
    return [dict(row) for row in rows]

def create_download_url(user_id: str, object_id: str,
                        expires_in_seconds: int = 900,
                        db_path: str | None = None) -> dict[str, Any]:
    if not isinstance(object_id,str) or not object_id.strip():
        raise ValueError("Object ID is required.")
    if isinstance(expires_in_seconds,bool) or not isinstance(expires_in_seconds,int) or not 60 <= expires_in_seconds <= 3600:
        raise ValueError("URL expiry must be between 60 and 3600 seconds.")
    with _connect(db_path) as conn:
        _require_user(conn,user_id)
        _ensure_metadata_table(conn)
        row=conn.execute("""SELECT bucket,object_key,filename,content_type FROM stored_objects
            WHERE object_id=? AND user_id=?""",(object_id,user_id)).fetchone()
    if row is None:
        raise ValueError("Stored file not found for this profile.")
    client,bucket=_s3_client()
    if row["bucket"] != bucket:
        raise RuntimeError("Stored file bucket does not match current storage configuration.")
    url=client.generate_presigned_url("get_object",
        Params={"Bucket":row["bucket"],"Key":row["object_key"]},ExpiresIn=expires_in_seconds)
    return {"url":url,"filename":row["filename"],"content_type":row["content_type"],
        "expires_in_seconds":expires_in_seconds}
