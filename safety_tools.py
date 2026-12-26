"""Safety and control tools. These tools never execute external side effects."""
import json
import os
from datetime import datetime, timezone
from mcp.server.fastmcp import Context


def _j(value):
    return json.dumps(value, ensure_ascii=False)


def register_safety_tools(
    mcp, get_task=None, plan_task=None, authenticate_request=None,
    get_history=None, cancel_task=None,
):
    @mcp.tool()
    def get_permission_status() -> str:
        """Describe enforced permission boundaries and unavailable integrations."""
        return _j({
            "external_actions_enabled": False,
            "social_publishing_enabled": False,
            "brokerage_execution_enabled": False,
            "payment_actions_enabled": False,
            "approval_recording_enabled": True,
            "task_cancellation_enabled": cancel_task is not None,
            "audit_history_enabled": get_history is not None,
            "note": "Approval records never authorize execution. External actions remain disabled.",
        })

    @mcp.tool()
    def request_action_approval(action_description: str, ctx: Context) -> str:
        """Create a profile-scoped approval request; never execute the requested action."""
        profile = authenticate_request(ctx) if authenticate_request else None
        if profile is None:
            return _j({"error": "Valid profile token required."})
        if not isinstance(action_description, str) or not action_description.strip():
            return _j({"error": "action_description is required"})
        if len(action_description) > 4000:
            return _j({"error": "action_description must be 4,000 characters or fewer."})
        if plan_task is None:
            return _j({"status": "unavailable", "reason": "Agent task planner is not connected."})
        try:
            result = plan_task(action_description, user_id=profile["user_id"])
            return _j({
                "status": "approval_request_recorded",
                "task": result,
                "warning": "No external action was performed. Approval is not execution.",
            })
        except (TypeError, ValueError) as exc:
            return _j({"error": str(exc)[:200]})

    @mcp.tool()
    def get_action_history(ctx: Context, limit: int = 20) -> str:
        """Return recent audit events belonging only to the authenticated profile."""
        profile = authenticate_request(ctx) if authenticate_request else None
        if profile is None:
            return _j({"error": "Valid profile token required."})
        if isinstance(limit, bool) or not isinstance(limit, int):
            return _j({"error": "limit must be an integer between 1 and 100."})
        safe_limit = max(1, min(limit, 100))
        if get_history is None:
            return _j({"status": "unavailable", "reason": "Audit-history storage is not connected."})
        try:
            events = get_history(safe_limit, user_id=profile["user_id"])
            return _j({"status": "ok", "count": len(events), "events": events})
        except (TypeError, ValueError) as exc:
            return _j({"error": str(exc)[:200]})

    @mcp.tool()
    def cancel_pending_task(task_id: str, ctx: Context) -> str:
        """Cancel only this profile's planned or awaiting-approval task."""
        profile = authenticate_request(ctx) if authenticate_request else None
        if profile is None:
            return _j({"error": "Valid profile token required."})
        if not isinstance(task_id, str) or not task_id.strip():
            return _j({"error": "task_id is required"})
        if cancel_task is None:
            return _j({"status": "unavailable", "task_id": task_id,
                       "reason": "Task cancellation is not connected."})
        try:
            result = cancel_task(task_id, user_id=profile["user_id"])
            return _j(result)
        except (TypeError, ValueError) as exc:
            return _j({"error": str(exc)[:200]})

    @mcp.tool()
    def get_system_health() -> str:
        """Return local process configuration status, not an external uptime guarantee."""
        return _j({
            "status": "process_endpoint",
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "mcp_api_token_configured": bool(os.environ.get("MCP_API_TOKEN")),
            "external_integrations_verified": False,
            "note": "This is a local configuration check, not a full dependency or uptime test.",
        })
