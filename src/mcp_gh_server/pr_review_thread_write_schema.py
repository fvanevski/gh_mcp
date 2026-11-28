"""Action-specific host-facing schema for review conversation resolution."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from pydantic import Field

from .pr_review_thread_write_models import PullRequestReviewThreadResolutionResult
from .tooling import MUTATE_EXTERNAL, AppContext
from .tools.pr_review_thread_writes import resolve_pr_review_thread
from .write_tool_schema import ExactObjectSha, Owner, PositiveNumber, Repository, WriteToolMetadata


async def gh_resolve_pr_review_thread(
    owner: Owner,
    repo: Repository,
    number: PositiveNumber,
    expected_head_sha: ExactObjectSha,
    thread_id: Annotated[
        str, Field(min_length=1, max_length=512, description="Exact opaque review-thread node ID.")
    ],
    expected_discussion_sha256: Annotated[
        str,
        Field(
            pattern=r"^[0-9a-f]{64}$",
            description="Discussion fingerprint from the fully adjudicated exact-head thread read.",
        ),
    ],
    *,
    ctx: Context[AppContext],
) -> PullRequestReviewThreadResolutionResult:
    return await resolve_pr_review_thread(
        owner, repo, number, expected_head_sha, thread_id, expected_discussion_sha256, ctx=ctx
    )


RESOLVE_THREAD_METADATA = WriteToolMetadata(
    "Resolve verified pull request review conversation",
    (
        "Destructive write: resolve exactly one independently adjudicated review conversation "
        "after ordinary repository write authorization, exact head and discussion preconditions, "
        "thread ownership and viewer permission checks. One mutation attempt followed by "
        "authoritative readback; GitHub provides no atomic head compare-and-swap for resolution. "
        "Already resolved is a no-write outcome. It cannot delete comments, approve, merge, "
        "select credentials, reopen threads, or retry an ambiguous mutation automatically."
    ),
    MUTATE_EXTERNAL,
)
