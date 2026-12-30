"""Authenticated MCP tools for AETHER AI private object storage."""
import base64, binascii, json
from mcp.server.fastmcp import Context
from storage_adapter import MAX_UPLOAD_BYTES, create_download_url, list_user_objects, upload_object

def register_storage_tools(mcp, authenticated_profile):
    @mcp.tool()
    def storage_upload_file(filename: str, content_base64: str, content_type: str, ctx: Context) -> str:
        """Upload a base64-encoded file (maximum 10 MiB) to the private Neon bucket."""
        profile=authenticated_profile(ctx)
        if profile is None: return json.dumps({"error":"Valid AETHER profile token required."})
        if not isinstance(content_base64,str) or len(content_base64) > ((MAX_UPLOAD_BYTES+2)//3)*4+8:
            return json.dumps({"error":"Base64 content is invalid or exceeds 10 MiB."})
        try:
            content=base64.b64decode(content_base64,validate=True)
            return json.dumps(upload_object(profile["user_id"],filename,content,content_type),ensure_ascii=False)
        except (ValueError,RuntimeError,binascii.Error) as exc:
            return json.dumps({"error":str(exc)},ensure_ascii=False)

    @mcp.tool()
    def storage_list_files(ctx: Context, limit: int = 50) -> str:
        """List only files owned by the authenticated AETHER profile."""
        profile=authenticated_profile(ctx)
        if profile is None: return json.dumps({"error":"Valid AETHER profile token required."})
        try: return json.dumps({"files":list_user_objects(profile["user_id"],limit)},ensure_ascii=False)
        except (ValueError,RuntimeError) as exc: return json.dumps({"error":str(exc)},ensure_ascii=False)

    @mcp.tool()
    def storage_get_download_url(object_id: str, ctx: Context, expires_in_seconds: int = 900) -> str:
        """Create a short-lived download URL for a file owned by this profile."""
        profile=authenticated_profile(ctx)
        if profile is None: return json.dumps({"error":"Valid AETHER profile token required."})
        try:
            return json.dumps(create_download_url(profile["user_id"],object_id,expires_in_seconds),ensure_ascii=False)
        except (ValueError,RuntimeError) as exc: return json.dumps({"error":str(exc)},ensure_ascii=False)
