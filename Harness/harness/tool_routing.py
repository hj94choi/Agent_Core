"""Plan a tool route from trusted caller evidence; never discover or invoke."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ToolRoute:
    backend: str
    reason: str


def choose_tool(*, requested, policy_allowed, native, mcp):
    """Policy is action/data-wide; route states describe independent tool eligibility.

    An explicit eligible route is not a fallback from a denied policy decision.
    The caller must resolve unknown action/data authority as policy_allowed=False.
    """
    states = ('eligible', 'unavailable', 'denied', 'unknown')
    if (type(policy_allowed) is not bool or not isinstance(requested, str)
            or requested not in ('auto', 'native', 'mcp')
            or not isinstance(native, str) or native not in states
            or not isinstance(mcp, str) or mcp not in states):
        return ToolRoute('none', 'INVALID_CAPABILITY')
    if not policy_allowed:
        return ToolRoute('none', 'POLICY_DENIED')
    if requested == 'auto':
        if native == 'eligible':
            return ToolRoute('native', 'NATIVE_PREFERRED')
        if native == 'unavailable' and mcp == 'eligible':
            return ToolRoute('mcp', 'OPTIONAL_MCP')
        return ToolRoute('none', 'NO_ELIGIBLE_ROUTE')
    state = native if requested == 'native' else mcp
    if state == 'eligible':
        return ToolRoute(requested, 'EXPLICIT_SELECTION')
    return ToolRoute('none', 'REQUESTED_ROUTE_' + state.upper())
