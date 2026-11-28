"""Typed outcome for guarded review-thread resolution."""

from __future__ import annotations

from pydantic import Field

from .write_contracts import ExactWriteResult


class PullRequestReviewThreadResolutionResult(ExactWriteResult):
    """Separate mutation completion from verified conversation state."""

    number: int = Field(ge=1)
    thread_id: str = Field(min_length=1, max_length=512)
    expected_head_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    expected_discussion_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    previous_base_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    current_base_sha: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    current_head_sha: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    current_discussion_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    previous_is_resolved: bool
    current_is_resolved: bool | None = None
    current_is_outdated: bool | None = None
    head_matches_expected: bool | None = None
    resolved_by: str | None = None
    already_resolved: bool = False
