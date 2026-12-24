"""Safety and control tools. These tools do not execute external side effects."""
import json
import os
from datetime import datetime, timezone
from mcp.server.fastmcp import Context


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def register_safety_tools(mcp, get_task=None, plan_task=None, authenticate_request=None):
    @mcp.tool()
    def get_permission_status() -> str:
        """Describe currently available permission boundaries and missing integrations."""
        return _j({"external_actions_enabled": False, "social_publishing_enabled": False,
                   "brokerage_execution_enabled": False, "payment_actions_enabled": False,
                   "approval_recording_enabled": True,
                   "note": "Approval records alone do not authorize an unimplemented integration."})

    @mcp.tool()
    def request_action_approval(action_description: str, ctx: Context) -> str:
        """Create an approval plan for the authenticated profile only."""
        profile = authenticate_request(ctx) if authenticate_request else None
        if profile is None:
            return _j({"error": "Valid profile token required."})
        if not action_description.strip():
            return _j({"error": "action_description is required"})
        if plan_task is None:
            return _j({"status": "unavailable", "reason": "Agent task planner is not connected."})
        try:
            result = plan_task(action_description, user_id=profile["user_id"])
            return _j({"status": "approval_request_recorded", "task": result,
                       "warning": "No external action was performed. Approval is not execution."})
        except Exception as exc:
            return _j({"error": type(exc).__name__, "message": str(exc)[:200]})

    @mcp.tool()
    def get_action_history(ctx: Context, limit: int = 20) -> str:
        """Read only the authenticated profile's history when an adapter exists."""
        profile = authenticate_request(ctx) if authenticate_request else None
        if profile is None:
            return _j({"error": "Valid profile token required."})
        return _j({"status": "unavailable", "limit": max(1, min(int(limit), 100)),
                   "reason": "A complete audit-history adapter is not configured."})

    @mcp.tool()
    def cancel_pending_task(task_id: str, ctx: Context) -> str:
        """Check only the authenticated profile's task; cancellation remains unavailable."""
        profile = authenticate_request(ctx) if authenticate_request else None
        if profile is None:
            return _j({"error": "Valid profile token required."})
        if not task_id.strip():
            return _j({"error": "task_id is required"})
        task = get_task(task_id, user_id=profile["user_id"]) if get_task else None
        if task is None:
            return _j({"status": "not_found", "task_id": task_id})
        return _j({"status": "cancellation_unavailable", "task_id": task_id,
                   "current_task_status": task.get("status"),
                   "reason": "The current agent core has no cancellation operation; no task state was changed."})

    @mcp.tool()
    def get_system_health() -> str:
        """Return local process configuration status, not an external uptime guarantee."""
        return _j({"status": "process_endpoint", "checked_at": datetime.now(timezone.utc).isoformat(),
                   "mcp_api_token_configured": bool(os.environ.get("MCP_API_TOKEN")),
                   "external_integrations_verified": False,
                   "note": "This is a local configuration check, not a full dependency or uptime test."})
