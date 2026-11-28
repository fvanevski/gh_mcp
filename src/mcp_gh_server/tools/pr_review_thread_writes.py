"""Guarded, single-attempt resolution of one exact review conversation."""

from __future__ import annotations

import json
import re
from typing import Any

from mcp.server.mcpserver import Context

from ..operational_errors import RequestRejected
from ..pr_review_models import PullRequestReviewThreadResult
from ..pr_review_thread_write_models import PullRequestReviewThreadResolutionResult
from ..request_governor import GitHubRequestError, GitHubRequestResult
from ..tooling import OBJECT_SHA_RE, AppContext, app_from_context, logger, require_write_enabled
from ..write_contracts import (
    WriteOutcomeMetadata,
    WritePrecondition,
    WritePreconditionMismatch,
    execute_write_readback,
    make_write_outcome,
    require_write_precondition,
)
from .pr_reviews import gh_get_pr_review_thread
from .pull_requests import _extract_pr_shas, _get_pr_metadata

_RESOLVE_THREAD_MUTATION = """
mutation ResolvePullRequestReviewThread($threadId: ID!) {
  resolveReviewThread(input: {threadId: $threadId}) {
    thread {
      id
      isResolved
    }
  }
}
""".strip()


async def resolve_pr_review_thread(
    owner: str,
    repo: str,
    number: int,
    expected_head_sha: str,
    thread_id: str,
    expected_discussion_sha256: str,
    *,
    ctx: Context[AppContext],
) -> PullRequestReviewThreadResolutionResult:
    """Record resolution only for the exact discussion the caller adjudicated."""

    logger.info("MCP tool invocation reached server: tool=gh_resolve_pr_review_thread")
    app = app_from_context(ctx)
    require_write_enabled(app, owner, repo, action="pr_review_thread_resolve")
    if isinstance(number, bool) or number < 1:
        raise RequestRejected("number must be positive")
    if not OBJECT_SHA_RE.fullmatch(expected_head_sha):
        raise RequestRejected("expected_head_sha must be a full Git object SHA")
    if not thread_id or len(thread_id) > 512 or "\x00" in thread_id:
        raise RequestRejected("invalid opaque thread_id")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_discussion_sha256):
        raise RequestRejected("expected_discussion_sha256 must be a lowercase SHA-256 digest")
    expected_head = expected_head_sha.casefold()
    resource = f"Pull request {owner}/{repo}#{number} review conversation"

    async def read_snapshot(head: str) -> PullRequestReviewThreadResult:
        snapshot = await gh_get_pr_review_thread(
            owner,
            repo,
            number,
            head,
            thread_id,
            ctx=ctx,
            max_comments=100,
            max_body_bytes=1_000_000,
        )
        if not snapshot.exact_head_evidence or snapshot.thread is None:
            raise WritePreconditionMismatch("PR identity changed or thread evidence unavailable")
        return snapshot

    initial = await read_snapshot(expected_head)
    if initial.discussion_sha256 != expected_discussion_sha256:
        raise WritePreconditionMismatch("Discussion changed or is incomplete; no write attempted")
    initial_thread = initial.thread
    assert initial_thread is not None
    previous_is_resolved = initial_thread.is_resolved

    def result_from(
        current: PullRequestReviewThreadResult | None,
        *,
        already_resolved: bool = False,
        outcome: WriteOutcomeMetadata,
    ) -> PullRequestReviewThreadResolutionResult:
        thread = current.thread if current is not None else None
        return PullRequestReviewThreadResolutionResult(
            number=number,
            thread_id=thread_id,
            expected_head_sha=expected_head,
            expected_discussion_sha256=expected_discussion_sha256,
            previous_base_sha=initial.base_sha,
            current_base_sha=current.base_sha if current is not None else None,
            current_head_sha=current.current_head_sha if current is not None else None,
            current_discussion_sha256=current.discussion_sha256 if current is not None else None,
            previous_is_resolved=previous_is_resolved,
            current_is_resolved=thread.is_resolved if thread is not None else None,
            current_is_outdated=thread.is_outdated if thread is not None else None,
            head_matches_expected=(
                current.current_head_sha == expected_head if current is not None else None
            ),
            resolved_by=thread.resolved_by if thread is not None else None,
            already_resolved=already_resolved,
            precondition_checked=outcome.precondition_checked,
            write_completed=outcome.write_completed,
            readback_completed=outcome.readback_completed,
            state_matches_requested=outcome.state_matches_requested,
            warning=outcome.warning,
            request_id=outcome.request_id,
        )

    if initial_thread.is_resolved:
        outcome = make_write_outcome(
            resource=resource,
            precondition_checked=True,
            write_completed=False,
            readback_completed=True,
            state_matches_requested=True,
            warning="Conversation was already resolved; no mutation attempted.",
        )
        return result_from(initial, already_resolved=True, outcome=outcome)

    if initial_thread.viewer_can_resolve is not True:
        raise WritePreconditionMismatch(
            "Viewer cannot resolve this conversation; no write attempted"
        )

    async def check_current() -> tuple[str | None, bool, bool | None]:
        snapshot = await read_snapshot(expected_head)
        thread = snapshot.thread
        assert thread is not None
        return snapshot.discussion_sha256, thread.is_resolved, thread.viewer_can_resolve

    async def precondition() -> WritePrecondition[tuple[str | None, bool, bool | None]]:
        return await require_write_precondition(
            check_current,
            (expected_discussion_sha256, False, True),
            label=f"{resource} discussion, unresolved state and viewer permission",
        )

    async def write() -> GitHubRequestResult[Any]:
        try:
            response = await app.client.run_with_metadata(
                "api",
                "graphql",
                "-f",
                f"query={_RESOLVE_THREAD_MUTATION}",
                "-f",
                f"threadId={thread_id}",
                json_output=False,
            )
        except GitHubRequestError as exc:
            # GraphQL can return errors with an HTTP success status. This is not
            # definitive evidence that a mutation had no effect.
            if (
                exc.status_code is not None
                and 200 <= exc.status_code < 300
                and not exc.rate_limited
                and not exc.governor_blocked
            ):
                raise GitHubRequestError(
                    "GraphQL mutation outcome is uncertain",
                    status_code=exc.status_code,
                    ambiguous=True,
                    metadata=exc.metadata,
                ) from exc
            raise
        raw = response.value
        stdout = raw.get("stdout") if isinstance(raw, dict) else None
        try:
            payload = json.loads(stdout) if isinstance(stdout, str) else None
        except json.JSONDecodeError:
            payload = None
        data = payload.get("data") if isinstance(payload, dict) else None
        resolution = data.get("resolveReviewThread") if isinstance(data, dict) else None
        thread = resolution.get("thread") if isinstance(resolution, dict) else None
        if (
            not isinstance(payload, dict)
            or payload.get("errors")
            or not isinstance(thread, dict)
            or thread.get("id") != thread_id
            or thread.get("isResolved") is not True
        ):
            raise GitHubRequestError(
                "Resolution mutation response did not establish the requested thread state",
                ambiguous=True,
                metadata=response.metadata,
            )
        return response

    observed_readback: PullRequestReviewThreadResult | None = None

    async def readback() -> PullRequestReviewThreadResult:
        # A moved head is not proof of failure to mutate. Preserve the observed thread
        # state from the new snapshot but do not certify the caller's old adjudication.
        nonlocal observed_readback
        _, head = _extract_pr_shas(await _get_pr_metadata(app, owner, repo, number))
        snapshot = await read_snapshot(head)
        observed_readback = snapshot
        if snapshot.discussion_sha256 is None:
            raise RuntimeError("Complete discussion readback is unavailable")
        return snapshot

    def matches(snapshot: PullRequestReviewThreadResult) -> bool:
        return (
            snapshot.current_head_sha == expected_head
            and snapshot.discussion_sha256 == expected_discussion_sha256
            and snapshot.thread is not None
            and snapshot.thread.is_resolved
        )

    execution = await execute_write_readback(
        resource=resource,
        precondition=precondition,
        write=write,
        readback=readback,
        state_matches_requested=matches,
    )
    return result_from(
        execution.readback_value if execution.readback_value is not None else observed_readback,
        outcome=execution.outcome,
    )
