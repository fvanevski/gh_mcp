# Release gate: 0.10.0

Version 0.10.0 exposes 65 public MCP tools: 43 read-only and 22 write.

This additive release extends the verified 0.9.0 contract with guarded review-conversation
resolution (issue #90). The prior release document remains a historical record, not
current runtime inventory or evidence for this release. All surviving read/write, exact-state,
credential isolation, bounds, and authorization invariants remain required.

## Exact public write inventory

- `gh_create_issue`
- `gh_edit_issue`
- `gh_set_issue_state`
- `gh_create_label`
- `gh_edit_label`
- `gh_create_milestone`
- `gh_create_comment`
- `gh_create_pr`
- `gh_edit_pr`
- `gh_set_pr_draft_state`
- `gh_merge_pr`
- `gh_create_repo`
- `gh_commit_files`
- `gh_patch_files`
- `gh_create_release_exact`
- `gh_run_workflow_exact`
- `gh_create_branch`
- `gh_create_branch_from_sha`
- `gh_approve_pr`
- `gh_request_pr_changes`
- `gh_comment_pr_review`
- `gh_resolve_pr_review_thread`

Retired tools remain absent: `gh_create_release`, `gh_run_workflow`,
`gh_submit_pr_review`, `gh_upsert_label`. No generic command/API surface.

## Deterministic verification

Use the exact candidate SHA with the repository's declared runtime and pinned tools.

```bash
gh --version
uv sync --locked --dev
uv run pytest tests/test_release_gate_0_10_0.py tests/test_pr_review_thread_resolution.py tests/test_pr_review_thread.py tests/test_graphql_request_policy.py tests/test_reviewer_client_isolation.py tests/test_gh_client.py
uv run ruff check .
uv run ruff format --check .
uv run --with-requirements requirements-typecheck.txt pyrefly check
uv run pytest
git diff --check
```

Pass every changed Python test explicitly to Pyrefly as required by AGENTS.md.
For issue #90, validate the changed tests in one invocation:

```bash
uv run --with-requirements requirements-typecheck.txt pyrefly check tests/exercise_tools.py tests/test_gh_client.py tests/test_graphql_request_policy.py tests/test_mcp_protocol.py tests/test_pr_review_thread_resolution.py tests/test_release_gate_0_9_0.py tests/test_release_gate_0_10_0.py tests/test_tool_return_models.py tests/test_tool_schema_snapshot.py tests/test_write_schema_policy.py tests/test_write_surface_contract.py tests/test_write_transport_metadata.py tests/test_write_wrappers.py
```

Require the full current schema, policy, protocol and write-state contracts, including the
stdio resolution exercise with an isolated ordinary credential and mutation counter, not
just the new focused tests. Record actual exit codes, test counts and skips; no fabricated evidence.

## Disposable live exercise

Use an explicitly authorized disposable PR in an allowed repository. An ordinary inline
review comment suffices; do not consume a Codex request slot or mutate historical findings.

1. Record repository, PR, exact base/head, ordinary principal, thread ID and complete
   discussion fingerprint using the actual public read tools. Independently adjudicate
   the fixture's finding before resolution.
2. Prove stale-head and wrong-thread/digest calls cause no mutation.
3. Invoke the public resolution tool once with the verified head/thread/digest.
   Independently read the thread again and confirm resolution and unchanged discussion.
4. Repeat only as an intentional already-resolved no-op; confirm zero additional mutations.
5. Prove that resolution does not create a formal review, change source, merge, or delete
   comments. Check that the reviewer-only credential route remains isolated.
6. Close the disposable PR only under separately established fixture cleanup authority.

Do not retry an ambiguous mutation. Read back authoritative state. If a race or transport
ambiguity cannot safely be induced in live GitHub, record NOT SAFELY INDUCED and retain
the corresponding deterministic test evidence. Host interception is a distinct blocker
from server denial, GitHub failure, and authoritative verified readback. Do not weaken
annotations or authorization to overcome host interception.

## Final live evidence

After an independently reviewed merge and authorized deployment, prove the actual loaded
source/config and a fresh public MCP session report package/schema 0.10.0 and 65 tools.
Exercise resolution via the intended public host route on a fresh, unresolved disposable
conversation (prefer a reserved second thread on the same fixture PR). Obtain a new
complete discussion fingerprint bound to the actual current base/head, independently
adjudicate the fixture finding, attempt the mutation once and independently read back
that exact conversation. An already-resolved no-op is not proof of a new live mutation.
Retain exact candidate/merged/deployed identities, request and thread evidence and actual
validation results. A version response or mock success alone does not qualify the live
mutation. No acceptance or release claim is made by this file.
