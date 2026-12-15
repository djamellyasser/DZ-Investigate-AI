from app.tools.exceptions import ToolError


def authorize(tool, args, context):
    if tool.name not in context.permitted_tools or tool.permission == "draft" and not context.draft_writer:
        raise ToolError("permission_denied", "tool_scope", "This tool is outside the permitted capability scope.")
    for field in ("account_id", "root_account_id"):
        value = getattr(args, field, None)
        if value is not None and value not in context.account_ids:
            raise ToolError("permission_denied", "account_scope", "Account is outside this investigation scope.")
    for field in ("customer_id", "alert_id", "investigation_id"):
        value = getattr(args, field, None)
        if value is not None and value != getattr(context, field):
            raise ToolError("permission_denied", field + "_scope", "The requested identifier is outside this investigation scope.")
    limit = getattr(args, "limit", None)
    if limit is not None and limit > context.limits.max_page_size:
        raise ToolError("invalid_input", "page_limit", "Requested page exceeds the trusted page limit.")
