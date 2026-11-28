"""Public error projection through the SDK's real stdio and HTTP dispatch."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

import httpx2
import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

from mcp_gh_server.operational_errors import (
    OperationalMCPServer,
    RequestRejected,
    WritePolicyDenied,
)
from mcp_gh_server.request_governor import GitHubRequestError
from mcp_gh_server.tools.workflow_dispatch import (
    WorkflowDispatchDuplicateError,
    WorkflowDispatchRefAmbiguityError,
    WorkflowDispatchUncertainError,
)
from mcp_gh_server.write_contracts import WritePreconditionMismatch

PRIVATE_MARKER = "synthetic-private-detail"


def _probe_server() -> OperationalMCPServer[None]:
    server: OperationalMCPServer[None] = OperationalMCPServer("error-contract-probe")

    @server.tool()
    async def probe(case: str) -> str:
        if case == "policy":
            raise WritePolicyDenied(PRIVATE_MARKER, public_message="MCP_GH_ALLOW_WRITE_COMMANDS")
        if case == "request_rejected":
            raise RequestRejected("Request rejected", internal_message=PRIVATE_MARKER)
        if case == "unexpected_value":
            raise ValueError(PRIVATE_MARKER)
        if case == "workflow_duplicate":
            raise WorkflowDispatchDuplicateError(PRIVATE_MARKER)
        if case == "workflow_ambiguous_ref":
            raise WorkflowDispatchRefAmbiguityError(PRIVATE_MARKER)
        if case == "workflow_uncertain":
            raise WorkflowDispatchUncertainError(PRIVATE_MARKER)
        if case == "precondition":
            raise WritePreconditionMismatch(PRIVATE_MARKER)
        if case == "transport":
            raise GitHubRequestError(PRIVATE_MARKER, ambiguous=True)
        if case == "rate":
            raise GitHubRequestError(PRIVATE_MARKER, rate_limited=True)
        if case == "permission":
            raise GitHubRequestError(PRIVATE_MARKER, status_code=403)
        if case == "missing":
            raise GitHubRequestError(PRIVATE_MARKER, status_code=404)
        if case == "request":
            raise GitHubRequestError(PRIVATE_MARKER)
        if case == "unexpected":
            raise RuntimeError(PRIVATE_MARKER)
        if case == "nested":
            try:
                raise WritePreconditionMismatch(PRIVATE_MARKER)
            except WritePreconditionMismatch as exc:
                raise RuntimeError(PRIVATE_MARKER) from exc
        return "alive"

    return server


async def _check_errors(session: ClientSession) -> None:
    await session.initialize()
    expectations = {
        "policy": "MCP_GH_ALLOW_WRITE_COMMANDS",
        "request_rejected": "Request rejected",
        "unexpected_value": "Error executing tool probe",
        "workflow_duplicate": "Matching nonterminal workflow dispatch exists",
        "workflow_ambiguous_ref": "both a branch and tag",
        "workflow_uncertain": "do not retry automatically",
        "precondition": "precondition failed",
        "transport": "do not retry automatically",
        "rate": "gh_get_api_rate_status",
        "permission": "authentication and repository permissions",
        "missing": "not found",
        "request": "GitHub request failed",
        "unexpected": "Error executing tool probe",
        "nested": "Error executing tool probe",
    }
    for case, expected in expectations.items():
        result: Any = await session.call_tool("probe", {"case": case})
        assert result.is_error is True
        assert result.content
        assert expected in result.content[0].text
        assert PRIVATE_MARKER not in result.model_dump_json()
        if case in {"unexpected", "unexpected_value", "nested"}:
            assert result.content[0].text == "Error executing tool probe"
        assert {tool.name for tool in (await session.list_tools()).tools} == {"probe"}
    alive: Any = await session.call_tool("probe", {"case": "alive"})
    assert alive.is_error is False
    assert alive.content[0].text == "alive"


@pytest.mark.asyncio
async def test_operational_errors_stdio() -> None:
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve())],
    )
    async with (
        stdio_client(server) as streams,
        ClientSession(*streams) as session,
    ):
        await _check_errors(session)


@pytest.mark.asyncio
async def test_operational_errors_streamable_http() -> None:
    app = _probe_server().streamable_http_app(stateless_http=True)
    base_url = "http://127.0.0.1:8766"
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=base_url) as client,
        streamable_http_client(f"{base_url}/mcp", http_client=client) as streams,
        ClientSession(*streams) as session,
    ):
        await _check_errors(session)


if __name__ == "__main__":
    asyncio.run(_probe_server().run_stdio_async())
