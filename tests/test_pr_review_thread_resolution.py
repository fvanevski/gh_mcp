"""Guarded review conversation resolution through the actual public facade."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import pytest

from mcp_gh_server.gh_client import _request_policy
from mcp_gh_server.pr_review_thread_write_models import PullRequestReviewThreadResolutionResult
from mcp_gh_server.request_governor import (
    WRITE_REQUEST,
    GitHubRequestError,
    GitHubRequestMetadata,
    GitHubRequestResult,
)
from mcp_gh_server.server import gh_get_pr_review_thread, gh_resolve_pr_review_thread
from mcp_gh_server.settings import Settings
from mcp_gh_server.write_contracts import WritePreconditionMismatch
from tests.test_pr_review_thread import FakeGhClient, _comment, _context, _pr, _thread_graphql

HEAD = "b" * 40
THREAD = "PRRT_thread"


@dataclass
class ResolutionClient(FakeGhClient):
    writes: list[tuple[tuple[str, ...], dict[str, Any]]] = field(default_factory=list)
    response: Any = None

    async def run_with_metadata(self, *args: str, **kwargs: Any) -> GitHubRequestResult[Any]:
        self.writes.append((args, kwargs))
        if isinstance(self.response, Exception):
            raise self.response
        return GitHubRequestResult(
            value=self.response,
            metadata=GitHubRequestMetadata(request_id="resolve-request"),
        )


def _thread(
    *,
    thread_id: str = THREAD,
    resolved: bool = False,
    permission: bool = True,
    outdated: bool = True,
    body: str = "Fix the invariant",
    owner: str = "octo",
    number: int = 19,
    total_count: int | None = None,
) -> dict[str, Any]:
    payload = _thread_graphql(
        thread_id=thread_id,
        owner=owner,
        number=number,
        resolved=resolved,
        outdated=outdated,
        comments=[_comment("PRRC_one", body, author="chatgpt-codex-connector")],
        total_count=total_count,
    )
    payload["data"]["node"]["viewerCanResolve"] = permission
    payload["data"]["node"]["resolvedBy"] = {"login": "owner"} if resolved else None
    return payload


def _snapshot(
    payload: dict[str, Any], *, head: str = HEAD, base: str = "a" * 40
) -> list[Any]:
    return [_pr(base_sha=base, head_sha=head), payload, _pr(base_sha=base, head_sha=head)]


def _mutation_result(thread_id: str = THREAD) -> dict[str, str]:
    return {
        "stdout": json.dumps(
            {"data": {"resolveReviewThread": {"thread": {"id": thread_id, "isResolved": True}}}}
        )
    }


async def _adjudicated_digest(thread_id: str = THREAD) -> str:
    client = FakeGhClient(_snapshot(_thread(thread_id=thread_id)))
    evidence = await gh_get_pr_review_thread(
        "octo", "repo", 19, HEAD, thread_id, ctx=_context(client)
    )
    assert evidence.discussion_sha256 is not None
    return evidence.discussion_sha256


async def _resolve(
    client: ResolutionClient,
    digest: str,
    *,
    thread_id: str = THREAD,
    settings: Settings | None = None,
) -> PullRequestReviewThreadResolutionResult:
    return await gh_resolve_pr_review_thread(
        "octo",
        "repo",
        19,
        HEAD,
        thread_id,
        digest,
        ctx=_context(client, settings or Settings(allow_write_commands=True)),
    )


async def test_resolution_uses_literal_id_and_preserves_exact_discussion() -> None:
    # A magic-prefix opaque identifier must never become a local file read.
    thread_id = "@/dev/zero"
    digest = await _adjudicated_digest(thread_id)
    client = ResolutionClient(
        _snapshot(_thread(thread_id=thread_id))
        + _snapshot(_thread(thread_id=thread_id))
        + [_pr()]
        + _snapshot(_thread(thread_id=thread_id, resolved=True, permission=False)),
        response=_mutation_result(thread_id),
    )

    result = await _resolve(client, digest, thread_id=thread_id)

    assert result.precondition_checked is True
    assert result.write_completed is True
    assert result.readback_completed is True
    assert result.state_matches_requested is True
    assert result.current_discussion_sha256 == digest
    assert result.current_is_resolved is True
    assert result.resolved_by == "owner"
    assert result.request_id == "resolve-request"
    assert len(client.writes) == 1
    args, kwargs = client.writes[0]
    assert _request_policy(args) == WRITE_REQUEST
    assert args[args.index(f"threadId={thread_id}") - 1] == "-f"
    assert kwargs == {"json_output": False}
    assert not client.results


async def test_already_resolved_is_explicit_no_write() -> None:
    digest = await _adjudicated_digest()
    client = ResolutionClient(_snapshot(_thread(resolved=True, permission=False)))
    result = await _resolve(client, digest)
    assert result.already_resolved
    assert result.write_completed is False
    assert result.state_matches_requested is True
    assert client.writes == []


@pytest.mark.parametrize(
    "payload",
    [
        _thread(permission=False),
        _thread(body="Edited after review"),
        _thread(owner="different"),
        _thread(number=20),
        _thread(thread_id="PRRT_other"),
        _thread(total_count=2),
        {"data": {"node": {"__typename": "Issue"}}},
    ],
)
async def test_invalid_preconditions_never_mutate(payload: dict[str, Any]) -> None:
    digest = await _adjudicated_digest()
    client = ResolutionClient(_snapshot(payload))
    with pytest.raises(RuntimeError):
        await _resolve(client, digest)
    assert not client.writes


@pytest.mark.parametrize(
    "settings",
    [
        Settings(allow_write_commands=False),
        Settings(allow_write_commands=True, allowed_repositories="other/repo"),
    ],
)
async def test_write_policy_denial_has_no_external_calls(settings: Settings) -> None:
    client = ResolutionClient([])
    with pytest.raises(RuntimeError):
        await _resolve(client, "c" * 64, settings=settings)
    assert not client.calls
    assert not client.writes


async def test_stale_head_stops_before_graphql_read() -> None:
    client = ResolutionClient([_pr(head_sha="d" * 40)])
    with pytest.raises(WritePreconditionMismatch):
        await _resolve(client, "c" * 64)
    assert len(client.calls) == 1
    assert not client.writes


@pytest.mark.parametrize("change", ["comment", "base", "head", "permission"])
async def test_late_preflight_change_never_mutates(change: str) -> None:
    digest = await _adjudicated_digest()
    if change == "comment":
        late = _snapshot(_thread(body="New finding"))
    elif change == "base":
        late = _snapshot(_thread(), base="e" * 40)
    elif change == "head":
        late = [_pr(head_sha="d" * 40)]
    else:
        late = _snapshot(_thread(permission=False))
    client = ResolutionClient(_snapshot(_thread()) + late)
    with pytest.raises(WritePreconditionMismatch):
        await _resolve(client, digest)
    assert not client.writes


@pytest.mark.parametrize("resolved", [True, False])
async def test_ambiguous_write_readback_never_replays(resolved: bool) -> None:
    digest = await _adjudicated_digest()
    client = ResolutionClient(
        _snapshot(_thread())
        + _snapshot(_thread())
        + [_pr()]
        + _snapshot(_thread(resolved=resolved)),
        response=GitHubRequestError(
            "network outcome unknown",
            ambiguous=True,
            metadata=GitHubRequestMetadata(request_id="ambiguous"),
        ),
    )
    result = await _resolve(client, digest)
    assert result.write_completed is None
    assert result.readback_completed is True
    assert result.state_matches_requested is resolved
    assert result.request_id == "ambiguous"
    assert len(client.writes) == 1


@pytest.mark.parametrize(
    "response",
    [
        {"stdout": "not JSON"},
        {"stdout": "{}"},
        _mutation_result("PRRT_wrong"),
        GitHubRequestError("GraphQL error", status_code=200),
    ],
)
async def test_malformed_mutation_response_preserves_uncertainty(response: Any) -> None:
    digest = await _adjudicated_digest()
    client = ResolutionClient(
        _snapshot(_thread()) + _snapshot(_thread()) + [_pr()] + _snapshot(_thread(resolved=True)),
        response=response,
    )
    result = await _resolve(client, digest)
    assert result.write_completed is None
    assert result.state_matches_requested is True
    assert len(client.writes) == 1


@pytest.mark.parametrize("change", ["head", "base", "discussion", "unresolved"])
async def test_postwrite_movement_never_certifies_old_adjudication(change: str) -> None:
    digest = await _adjudicated_digest()
    head = "d" * 40 if change == "head" else HEAD
    base = "e" * 40 if change == "base" else "a" * 40
    thread = _thread(
        resolved=change != "unresolved",
        body="New finding" if change == "discussion" else "Fix the invariant",
    )
    client = ResolutionClient(
        _snapshot(_thread())
        + _snapshot(_thread())
        + [_pr(base_sha=base, head_sha=head)]
        + _snapshot(thread, head=head, base=base),
        response=_mutation_result(),
    )
    result = await _resolve(client, digest)
    assert result.write_completed is True
    assert result.readback_completed is True
    assert result.state_matches_requested is False
    assert result.current_head_sha == head
    assert result.current_base_sha == base
    assert result.current_is_resolved is (change != "unresolved")
    assert len(client.writes) == 1


async def test_completed_write_with_failed_readback_is_unverified() -> None:
    digest = await _adjudicated_digest()
    client = ResolutionClient(
        _snapshot(_thread()) + _snapshot(_thread()) + [RuntimeError("readback failed")],
        response=_mutation_result(),
    )
    result = await _resolve(client, digest)
    assert result.write_completed is True
    assert result.readback_completed is False
    assert result.state_matches_requested is None
    assert len(client.writes) == 1


async def test_incomplete_discussion_readback_preserves_observed_state_without_certification() -> None:
    digest = await _adjudicated_digest()
    client = ResolutionClient(
        _snapshot(_thread())
        + _snapshot(_thread())
        + [_pr()]
        + _snapshot(_thread(resolved=True, total_count=2)),
        response=_mutation_result(),
    )
    settings = Settings(
        allow_write_commands=True, default_max_results=1, hard_max_results=1
    )
    result = await _resolve(client, digest, settings=settings)
    assert result.write_completed is True
    assert result.readback_completed is False
    assert result.state_matches_requested is None
    assert result.current_is_resolved is True
    assert result.current_discussion_sha256 is None
    assert len(client.writes) == 1


async def test_duplicate_comment_ids_cannot_supply_resolution_fingerprint() -> None:
    payload = _thread()
    connection = payload["data"]["node"]["comments"]
    connection["nodes"].append(_comment("PRRC_one", "Duplicate identity"))
    connection["totalCount"] = 2
    client = FakeGhClient(_snapshot(payload))
    evidence = await gh_get_pr_review_thread(
        "octo", "repo", 19, HEAD, THREAD, ctx=_context(client)
    )
    assert evidence.discussion_sha256 is None


async def test_truncated_body_cannot_supply_resolution_fingerprint() -> None:
    client = FakeGhClient(_snapshot(_thread()))
    evidence = await gh_get_pr_review_thread(
        "octo", "repo", 19, HEAD, THREAD, ctx=_context(client), max_body_bytes=1
    )
    assert evidence.exact_head_evidence
    assert evidence.comments[0].body_truncated
    assert evidence.discussion_sha256 is None
