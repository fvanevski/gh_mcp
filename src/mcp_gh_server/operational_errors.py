"""Project-owned projection of typed operational failures at the public MCP boundary.

Keep domain exceptions and structured write outcomes intact. SDK 2.3 masks
unexpected tool failures; only known project exception families may be projected.
"""

from __future__ import annotations

from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp_types import CallToolResult, InputRequiredResult

from .request_governor import GitHubRequestError
from .write_contracts import WritePreconditionMismatch


class OperationalRefusal(RuntimeError):
    """An expected operational refusal with a separately authored public message."""

    def __init__(self, message: str, *, public_message: str) -> None:
        super().__init__(message)
        self.public_message = public_message


class WritePolicyDenied(OperationalRefusal):
    """An expected denial of write or reviewer authorization."""


class RequestRejected(ValueError):
    """A deliberate request rejection, not an arbitrary tool-body ValueError.

    The first argument is safe public guidance. Keep untrusted or sensitive
    diagnostic detail in internal_message, never in public_message.
    """

    def __init__(self, public_message: str, *, internal_message: str | None = None) -> None:
        super().__init__(public_message if internal_message is None else internal_message)
        self.public_message = public_message


def public_operational_message(error: BaseException | None) -> str | None:
    """Return safe guidance, never raw CLI output or arbitrary exception text."""
    if isinstance(error, (OperationalRefusal, RequestRejected)):
        return error.public_message
    if isinstance(error, WritePreconditionMismatch):
        return "GitHub state precondition failed; re-read authoritative state before retrying."
    if isinstance(error, GitHubRequestError):
        if error.ambiguous:
            return (
                "GitHub request outcome is uncertain; do not retry automatically. "
                "Re-read authoritative state first."
            )
        if error.governor_blocked or error.rate_limited:
            return "GitHub request is rate-limited or paused; check gh_get_api_rate_status."
        if error.status_code in (401, 403):
            return "GitHub request was denied; check authentication and repository permissions."
        if error.status_code == 404:
            return "GitHub resource was not found; check its identity and access permissions."
        return "GitHub request failed; verify authoritative state before deciding whether to retry."
    return None


class OperationalMCPServer[T](MCPServer[T]):
    """Adapt only a directly wrapped, explicitly recognized operational failure.

    Use the SDK's public call_tool method, preserving tool registration, validation,
    result conversion, transport handling, cancellation and protocol errors. Never
    unwrap arbitrary exception chains or rewrite structured write/readback results.
    """

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        context: Context[T, Any] | None = None,
    ) -> CallToolResult | InputRequiredResult:
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError as exc:
            message = public_operational_message(exc.__cause__)
            if message is None:
                raise
            raise ToolError(message) from exc
