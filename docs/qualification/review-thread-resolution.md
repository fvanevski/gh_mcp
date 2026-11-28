# Local qualification: review conversation resolution and dependency maintenance

Issue #90. This is the Central-authored execution contract for a single Build campaign.
The kickoff supplies the exact **contract commit** (which adds only this document) and
the operator's live checkout path. The production implementation parent is
`bef611d1c4cd6987257367ac6f189e21149b42c5`, base main is
`1d0933376d1ab45d96a8ecc64f14e9d995c5697c`. No test PASS is assumed.
Read the actual AGENTS.md and docs/release_gate_0_10_0.md from the admitted commit.

## Scope, authority and deliverable

- Build primary, caller-owned host execution, CPU-only. No GPU allocation or inference
  server modification. Central owns semantic implementation/review, PR creation,
  approval, merge, production 0.10.0 activation and closure.
- SOURCE_REMOTE_UPDATE=allowed only for the bounded mechanical and dependency-manifest
  lane below; REMOTE_UPDATE=allowed for at most one combined source remediation commit
  on issue/90 (plus a separately identified disposable fixture ref/PR, never another
  implementation branch). EVIDENCE_REMOTE_UPDATE=forbidden. SEMANTIC_REMEDIATION=forbidden.
  MECHANICAL_REMEDIATION=allowed. DEPENDENCY_MANIFEST_MAINTENANCE=allowed as an explicit
  narrow exception: stable, compatible version pins and uv.lock only.
- No changes to tests except canonical formatting/safe lint fixes with identical
  semantics. No public API/schema edits, behavior fixes, broad refactors, dependency
  additions/removals, major SDK migration, security policy changes, new suppressions,
  baselines, test skips, downgraded validation authority, or unrelated maintenance.
  Pyrefly's pinned authority and project scope remain unchanged; assess availability of
  newer Pyrefly but return the proposal separately, not a new checker gate.
- Complete every independent lane possible even if another blocks. A failed baseline
  is not authorization to redesign production code or attribute failure to dependencies.
  A substantive failure returns an exact reproducer, diagnostic and minimal source
  locator to Central. No PR for the implementation until Central review.
- Never reset, clean, force push, rebase or overwrite a dirty/unrelated checkout.
  Do not use the MCP server under test to bootstrap its own source or native GitHub
  evidence. Respect actual harness permissions and governor/rate-limit responses.

## A. Admit source and audit live deployment

Run first from the operator-supplied live checkout (in a Build session). Use native
commands, with explicit shell workdir. Do not print credential material.

```bash
git status --short
git rev-parse HEAD
git remote get-url origin
git worktree list --porcelain
git ls-remote --heads origin refs/heads/main refs/heads/issue/90
gh --version
uv --version
```

Verify remote owner/repo is fvanevski/gh_mcp; sanitize authenticated URLs before
recording. Verify exact main and contract SHA; STOP repository work on mismatch and
return STALE; independent read-only host inventory may continue. Do not overwrite
the live checkout. Fetch and create isolated worktree:

```bash
git fetch origin refs/heads/main:refs/remotes/origin/main refs/heads/issue/90:refs/remotes/origin/issue/90
git rev-parse refs/remotes/origin/issue/90
```

Choose UTC RUN_ID and fresh SCRATCH_ROOT under operator-approved writable workspace,
outside production checkout, e.g. /workspace/gh-mcp-qualification-<UTC-run-id>.
Allocate once with mkdir "$SCRATCH_ROOT"; if collision choose a new unique name, never
delete existing content. mkdir "$SCRATCH_ROOT/evidence"; use separate raw-private and
shareable staging subdirs. Set CANDIDATE_WT="$SCRATCH_ROOT/candidate". From live
checkout run:

```bash
git worktree add --detach "$CANDIDATE_WT" "$CONTRACT_SHA"
```

Here and below use actual verified values; CONTRACT_SHA is the full kickoff SHA, not
the parent. Read the full staged contract, verify it is the only parent-to-contract
delta, inspect AGENTS.md, release gate, and complete main-to-candidate changed paths.
Confirm candidate worktree HEAD, clean state, and Python >=3.12, gh >=2.97.0.
If detached worktree publication requires a branch, use a uniquely named local
branch at the exact candidate (no new remote implementation branch).

Host inventory, independently of candidate success:

1. Discover actual service owner, transport, endpoint, process PID/start time, cwd,
   executable, service manager/unit or container, invocation and package import origin.
   Inspect relevant service definitions narrowly. Do not dump /proc/PID/environ,
   systemctl show Environment, .env, token-bearing command lines, private key files,
   auth configs or logs into context/evidence. Record safe selected fields only.
   Establish whether the project's apparent .venv is actually used. If not, inventory
   both and distinguish them. Do not assume systemd unit name, port, or runtime path.
2. Identify live Python executable, real base interpreter, editable/wheel source and
   deployed Git SHA/dirty state or immutable installed file digests. Compare declared
   pyproject/uv.lock for deployed revision, live installed versions and actual imports.
   Using verified venv interpreter/path, collect:
```bash
"$LIVE_PYTHON" --version
uv pip list --python "$LIVE_PYTHON" --format json
uv pip check --python "$LIVE_PYTHON"
uv pip freeze --python "$LIVE_PYTHON"
uv pip list --python "$LIVE_PYTHON" --outdated --format json
```
   Check uv pip list --help if a flag differs; capture command friction. Keep freeze
   output private until sanitized (direct URLs may carry credentials). Record actual
   interpreter and import origins via importlib.metadata and module __file__, not
   full environment. Audit runtime vs dev vs transitive distributions, orphaned or
   unexpected packages, Python ABI, and declared-vs-installed drift. Determine stable
   releases and Requires-Python constraints using actual configured package index;
   if private index, redact URL/auth. No --pre, untrusted index, or dependency-confusion
   workaround. No OS/global Python, gh/uv binary upgrades; report blockers.
3. Fresh public MCP client: initialize, gh_server_info, list_tools, read-only
   gh_get_ref for main and one known thread/evidence read if available. Record exact
   counts/version, identity, time, successful read, service health and existing write
   gates (no mutation). The reported 0.9.0 / 64 tools is a Central observation, not
   proof of the actual local service import identity. Inspect current service config
   source and relevant logs with redaction. Never create a live approval or resolve
   a historical thread for smoke testing.
4. Establish rollback plan before any maintenance: actual source/venv/config identity,
   private retained original venv or reproducible exact reconstruction with verified
   local artifacts, service stop/start mechanism and fresh-client readback. Preserve
   original files/permissions. Never relocate an existing venv and assume its
   absolute shebangs still work. Keep secrets/backups outside evidence packet.

## B. Unmodified candidate baseline

Use candidate worktree and separate environment (UV_PROJECT_ENVIRONMENT pointing
inside scratch, not production). Select the host-compatible verified base Python.
Set MCP_GH_ENV_FILE to candidate .env.example for offline gates; remove GITHUB_TOKEN,
GH_TOKEN, MCP_GH_GITHUB_TOKEN and reviewer credentials from offline test environment.
Prevent ambient live .env/config fallback; tests that intentionally configure fake
credentials retain their own setup. Never use an inherited live write-enabled config
for deterministic tests. Run commands with real exit codes, full logs retained
privately; do not let tee/tail/RTK conceal producer status. In candidate worktree:

```bash
uv sync --locked --dev
uv run --locked pytest tests/test_release_gate_0_10_0.py tests/test_pr_review_thread_resolution.py tests/test_pr_review_thread.py tests/test_graphql_request_policy.py tests/test_reviewer_client_isolation.py tests/test_mcp_protocol.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked --with-requirements requirements-typecheck.txt pyrefly check
uv run --locked --with-requirements requirements-typecheck.txt pyrefly check tests/exercise_tools.py tests/test_graphql_request_policy.py tests/test_mcp_protocol.py tests/test_pr_review_thread_resolution.py tests/test_release_gate_0_9_0.py tests/test_release_gate_0_10_0.py tests/test_tool_return_models.py tests/test_tool_schema_snapshot.py tests/test_write_schema_policy.py tests/test_write_surface_contract.py tests/test_write_transport_metadata.py tests/test_write_wrappers.py
uv run --locked pytest
git diff --check
git diff --check <exact-main-sha> HEAD
```

Use the exact main SHA above for the last command. Record version and lock digest,
actual environment, pytest counts/reasons for skips, complete diagnostic excerpts,
and outcome per command. Optional read-only integration tests (tests/test_integration.py)
are separately run with authorized ordinary credential, never a reviewer credential
and never echo the token. If unavailable/rate limited, record NOT_RUN with reason;
do not recast skipped integration tests as executed. Run remaining independent checks
after failures. Mechanical failures: record before, apply canonical ruff format/safe
fix to implicated files only, inspect full diff, rerun cheap gates; no unsafe fixes.
Type/test/schema/semantic defects are Central-owned even when one-line changes could
fix them. Do not publish a failed source candidate.

## C. Stable dependency modernization, isolated from live service

Do not blindly upgrade live venv or use uv pip install -U as project authority.
First record installed and locked versions, available latest stable compatible
versions, upstream release/changelog notes for SDK/Pydantic/pytest/tooling changes,
and actionable compatibility/security findings. For every direct pin (including
build tooling) and meaningful transitive update classify upgrade/retain/defer with
old/new, reason, Python/platform constraints and release evidence. Assess Pyrefly
latest but retain 1.1.1 unless Central separately changes authority. No major version
migration of direct dependency or new direct requirements. Same-major stable upgrades
allowed only when coherent resolver and native tests qualify them; dependency
resolution may legitimately add/remove transitive packages. Avoid unrelated dev
churn; mypy remains historical, not static authority. If nothing newer qualifies,
retain and report.

Work in candidate worktree, separate environment and retain the baseline lock and
package inventory. Edit only existing exact version pins in pyproject.toml for
selected stable direct/build/dev updates. Preserve project version 0.10.0, all
other config and package names/extras. Use canonical uv:
```bash
uv lock --upgrade
uv lock --check
uv sync --locked --dev
```
Resolve the complete dependency graph; inspect the complete pyproject/uv.lock diff,
no unexpected index/source, prerelease, incompatible Python requirement, new direct
dependency, changed project metadata or unrelated config. Prefer targeted
uv lock --upgrade-package <distribution> when a broad upgrade introduces an
incompatible transition; keep compatible updates. Use a fresh environment for the
final proposed lock, with native uv pip check. Rerun every gate in B, including
changed-test Pyrefly and public protocol. Distinguish baseline failures from new
upgrade failures. One bounded backoff to compatible stable versions/locked baseline
is allowed; no protracted package bisect or source adaptation. If baseline fails
semantically, still complete dependency discovery and optionally isolated resolution/
smoke tests, return manifest/lock proposal as unqualified, do not publish it as PASS.
A release-gate checker pin is an explicit authority and must not be edited to match
an upgrade without Central adjudication.

If deterministic validation succeeds, combine any mechanical repairs and qualified
manifest/lock changes into one candidate commit on the same issue branch. Check
full delta, scope and clean state; satisfy current actual harness publication
requirements if any (do not resurrect historical V1 guard commands). Fresh review
of mechanical-only diff if required; native Verify for candidate. Re-read remote
issue/90 and main before publishing, require original contract SHA/main unchanged;
push once non-force with explicit refspec HEAD:refs/heads/issue/90, no automatic
rebase/retry. Verify exact remote head and compare. Rerun exact-head gates on final
commit, preserving evidence separately; if no edits, contract SHA is the final
candidate. Prefer local commit + validation before push. If a gate fails, do not
publish; deliver exact proposed diff and diagnostics privately. Return full old/new
SHAs and ref readback. No evidence-only commit.

## D. Isolated real GitHub qualification

Only proceed with mutation when final deterministic candidate qualifies. Use candidate
environment and actual installed package import proof. Launch a separate candidate
process via its existing mcp-gh entrypoint, using fresh client session and stdio or
loopback Streamable HTTP on a verified unused port. Explicit env/config, ordinary
authorized credential from existing secure host configuration, allow_write_commands
enabled only in isolated server, target restricted to fixture repository, all unrelated
fine gates off. Retain reviewer configuration only where necessary for distinct
credential-route proof; never expose secrets. Do not alter production endpoint,
running service, plugin config, or global credentials. Validate candidate 0.10.0,
65 tools, 43 reads/22 writes, resolution schema/annotations and actual module location.
Native client calls are the acceptance surface; native gh/GraphQL only for independent
readback and fixture setup, never as substitute for resolution tool. If the intended
client cannot route it, report host interception vs server failure.

Fixture authority: at most one disposable draft PR, in already authorized test
repository if suitable, otherwise fvanevski/gh_mcp; no existing historical finding.
Reuse only a genuinely dedicated open fixture whose scope and identities are proven;
otherwise create one uniquely named fixture branch from verified base and one draft PR
with harmless synthetic text-file diff. Native git/gh (or API fixed operations) may
create just that ref, PR and ordinary COMMENTED inline review comments. Inspect repo
automation first; do not request Codex, formal approval or changes requested, disable
automation or modify repo settings. If fixture creation risks unintended production
automation or permissions fail, stop live lane. Authenticate ordinary principal
without printing secrets. Example native shape after exact fixture worktree/commit:
git push origin HEAD:refs/heads/<unique-fixture-branch>; gh pr create --repo
OWNER/REPO --base main --head <unique-fixture-branch> --draft --title
"Disposable review resolution qualification" --body "Test fixture; do not merge".
Use gh api repos/OWNER/REPO/pulls/NUMBER/comments -X POST with fixed commit_id,
path, line, side=RIGHT, body for harmless comment(s); prove the file/line belongs to
fixture diff and read back identities. Use one write attempt per intended operation.
Set up one qualifying conversation and, if practical, a second independent unresolved
conversation on a different fixture line for post-merge acceptance. No extra fixture
PR. Leave the fixture draft/open and unmerged, record ownership and cleanup required
after final acceptance. If no second thread, record that final acceptance will require
a new ordinary comment on this same PR, not reuse of a resolved no-op as proof.

Run real MCP read/write sequence using actual public tool names and JSON parameters:

- gh_get_pr_review_thread(owner, repo, number, expected_head_sha, thread_id,
  max_comments=100, max_body_bytes=1000000); use returned complete discussion digest,
  base/head, thread lifecycle and permission. Obtain ID from gh_get_pr_review_state
  or independent GitHub GraphQL thread list. Independently establish synthetic
  finding is addressed by fixture evidence. Do not use outdated status as proof.
- Call gh_resolve_pr_review_thread with deliberately wrong expected_head_sha, then
  a wrong validly shaped opaque thread ID (synthetic/nonexistent), then wrong
  expected_discussion_sha256. Confirm each fails closed; count server mutation calls
  using available sanitized instrumentation or reliable GitHub state/readback; label
  limitations if transport-level zero POST cannot be observed. Re-read actual thread
  unresolved and exact fixture revisions. Do not intentionally target another user's
  real thread for negative checks.
- Positive call exactly once with the authentic owner/repo/number/full head, exact
  thread ID, expected_discussion_sha256. Save sanitized structured result including
  outcome fields, observed resolver, current head/base/digest. Independently query
  exact GitHub thread lifecycle and PR head/base via native gh or fixed GraphQL.
  Confirm write completion/readback/state match; verify comments identities/content
  and formal review inventory unchanged. Check candidate actual request route and
  ordinary principal; do not expose authorization headers.
- Intentional already-resolved no-op via fresh MCP read and same matching digest;
  assert already_resolved=true, write_completed=false, state_matches_requested=true,
  no second mutation (server evidence where available). No mutation replay after
  ambiguity. If ambiguous, read back and report; no automatic reopening.
- Live race/transport injection not required where unsafe: mark NOT SAFELY INDUCED
  and reference exact deterministic tests. Do not tamper with network or GitHub.
  Stop candidate process and verify its listener/process is gone; production endpoint
  remained healthy. Preserve fixture identities for fresh deployed acceptance.
  Never merge/close issue or implementation PR. Fixture cleanup reserved until final
  acceptance unless Central explicitly authorizes otherwise.

## E. Actual live venv maintenance (same deployed source only)

This is not deployment of 0.10.0. Distinguish (i) inventory of current running
environment, (ii) qualified new candidate lock, (iii) actual running environment
after any maintenance. User authorizes appropriate dependency-only maintenance to
the current host venv, not changing live source, service identity, lock authority,
or permissions. If live source is dirty/unproven, service cannot be safely
restarted, rollback unavailable, or real installed source differs from its lock,
report rather than improvise. A dirty checkout is not automatically unsafe if
actual loaded source can be authenticated; do not alter it.

If current deployed source is authenticated and installed distributions are missing,
inconsistent or behind the deployed revision's declared locked versions, prepare
a separate replacement environment reproducing **that deployed lock and exact
source**, with runtime/dev profile matching actual service use. Test compatibility
against same-source suite and fresh isolated MCP initialization/read-only smoke.
If newer candidate packages violate the deployed pins/lock, do not install them
into production; they remain qualified in issue/90 for the subsequent authorized
deployment. No floating overlay or untracked local lock drift. If current live
venv is already coherent and lock-current, do not restart for cosmetic changes.

Only if actual compatible maintenance is needed, proven and rollback is ready,
promote within the existing service's normal maintenance mechanism:
- Stop only identified MCP service using its authenticated manager; never stop
  model servers, other MCP services or harness. Ensure agent can still complete
  using native tools; don't depend on service under maintenance to finish.
- Preserve original venv and config securely, recreate at final absolute path
  using verified locked inputs, or use proven existing environment-switch
  mechanism with correct interpreter/shebang path. Do not move a new venv from
  scratch and assume it is relocatable. Retain private rollback; do not delete it.
- Start same service, verify actual new PID/start time/executable/import identity,
  exact same deployed source and expected deployed inventory, uv pip check,
  fresh public MCP initialize/list_tools/gh_server_info and representative
  read-only calls. Compare before/after package list and effective gates.
- On failure restore original exact environment/config and service, prove fresh
  smoke/readback; report FAILED or ROLLED_BACK, never silently label PASS.
  If permission denied, stop rather than sudo/changing permissions automatically.
- Return HOST_VENV_MAINTENANCE=UPDATED_LOCK_CONSISTENT|ALREADY_CURRENT|
  DEFERRED_UNTIL_MERGE|ROLLED_BACK|BLOCKED with evidence and exact package changes.
  Qualified 0.10.0 dependency changes are to be installed after approved merge
  via normal deployment, with fresh process proof; no need for separate upgrade PR.

## Evidence, scope and delivery

EVIDENCE_PACKET_REQUIRED=yes
EVIDENCE_ROOT=none (public publication forbidden for host-private campaign)
GITHUB_EVIDENCE_ROOT=none
EVIDENCE_ARCHIVE_REQUIRED=yes
PRIVATE_ARCHIVE_ADDS_REQUIRED_EVIDENCE=yes
PRIVATE_ARCHIVE_UPLOAD_REQUIRED=yes
CENTRAL_REVIEW_ATTACHMENT_REQUIRED=yes

One sanitized private tar.gz, because service topology, package provenance and host
diagnostics are not appropriate for a public GitHub repo. Preserve raw logs,
credential/config backups and rollback state host-private; do not include these.
Return conversational summary and actual archive, no additional evidence branch/PR.
Use collision-safe root above, create one portable rooted archive outside its
input tree, manifest non-self-hashing; reject absolute/traversing paths, symlinks,
duplicates, unexpected members, verify tar readability, member list, SHA-256 and
byte sizes. Scan every member for secrets (tokens, auth URLs/headers, .env,
keys, credentials, raw service environments, unnecessary host details), including
diffs/logs/scripts. Record omissions/limitations; never fabricate success.

Required primary artifacts (relative to shareable packet):
- summary.md: lane dispositions, blockers, scope decisions, source/host provenance.
- source.json: initial and final full SHAs, base, contract parent, tree/changed path
  evidence, clean state, remote readbacks, exact candidate tested. Include portable
  full changed diff and any untracked proposed files if local edits not published;
  include lock and manifest diff (or explicit unchanged receipt) for upgrade decisions.
- host-before.json and host-after.json: actual service/interpreter/import/source
  identity, package inventories, lock drift, policy and fresh-session smoke, maintenance
  or rollback disposition; before/after versions and reasons, no secrets.
- dependencies.json: per-package old/available stable/selected versions, constraints,
  source links/lookup UTC, reasons, resolved lock hash, dependency consistency and
  separate baseline vs upgraded environments.
- gates-baseline.json and gates-final.json: command, cwd, SHA, environment identity,
  real exit codes, test counts, skip reasons, bounded decisive logs for each gate;
  separate integration test outcome. Include sanitized relevant diagnostics for failures.
- live-fixture.json: fixture refs/PR/head/base, principals (safe login only), thread/
  comment IDs and adjudicated digest, negative and positive actual MCP results, native
  independent readback, no-op evidence, mutation count evidence or limitation, server
  source/runtime and start/stop proof, reserved unresolved thread for final acceptance.
  If blocked, explicit missing scenarios and reason instead of invented receipts.
- friction.yaml: canonical ledger below.
- manifest.json: criterion -> artifact/path/SHA-256/bytes/source/runtime/provenance/
  limitations/missing. Every included member (except manifest itself) listed exactly
  once. Archive external hash/size returned in conversation, not a circular manifest.

Use a fresh output path e.g. "$SCRATCH_ROOT/gh_mcp-90-qualification-$RUN_ID.tar.gz".
Keep raw private evidence separate. Record archive verification commands and proof.
Hand back all of:
RESULT=PASS|PARTIAL|FAIL|BLOCKED|STALE; per-lane results; initial/final candidate SHA;
TESTED_SOURCE_SHA; source/commit/push changes yes/no; actual versions and upgrades;
baseline/final gate statuses; fixture identities; live host maintenance result;
release blockers; EVIDENCE_PACKET_REQUIRED; GITHUB_EVIDENCE_ROOT=none;
GITHUB_EVIDENCE_COMMIT=none; EVIDENCE_REQUIRED_ARTIFACTS;
EVIDENCE_INCLUDED_ARTIFACTS; EVIDENCE_MISSING_ARTIFACTS and reasons;
EVIDENCE_PRIVACY_CHECK; EVIDENCE_INTEGRITY_CHECK; EVIDENCE_ARCHIVE_REQUIRED;
PRIVATE_ARCHIVE_ADDS_REQUIRED_EVIDENCE; PRIVATE_ARCHIVE_UPLOAD_REQUIRED;
CENTRAL_REVIEW_ATTACHMENT_REQUIRED; EVIDENCE_ARCHIVE_STATUS=READY|BLOCKED;
EVIDENCE_ARCHIVE_PATH (verified absolute or none); EVIDENCE_ARCHIVE_SHA256;
EVIDENCE_ARCHIVE_BYTES; EVIDENCE_MANIFEST. End with REQUIRED OPERATOR ACTION:
Attach <verified archive path> to next Central message. Never claim review-ready,
merge-ready or closure merely because candidate tests pass.

## Command-shape friction

Use repository AGENTS.md routing: Probe for narrow discovery, Serena for precise
symbols/references/diagnostics and allowed bounded mechanical edits; no competing
LSP or duplicated search. RTK only for routine summarized output; native git/gh,
complete diff, exact SHAs, release/security/host/service evidence and failures.
OpenViking only bounded historical rationale; never authority for mutable state
or storage of secrets, raw logs, diffs or transient CI. Use actual native harness
permissions. Record requested/effective command shapes and recovery; no bypass or
self-authorization. No ad-hoc /tmp shell wrapper to evade guard boundaries.

Canonical nonempty ledger:

COMMAND_SHAPE_FRICTION:
  encountered=<yes|no>
  events:
    - scenario=<short repository/task scenario key>
      requested_shape=<bounded command/invocation shape submitted by the agent/tool call, sanitized of secrets>
      effective_shape=<bounded post-hook/runtime command actually executed or rejected|same-as-requested|unknown>
      rewrite_provenance=<none|rtk_opencode_hook|shell_or_alias|other_harness_hook|unknown>
      event_kind=<pre_execution_rejection|execution_failure|successful_recovery|guard_annotation|harness_rewrite|runtime_misbinding|interface_discovery|other>
      execution_effect=<not_executed|executed_failed|executed_succeeded|recovered_after_retry|unknown>
      correction_or_annotation=<bounded correction code, decisive error, or guard annotation text>
      replacement_shape=<successful corrected requested/effective shape|none>
      recipe_reference=<GHDEV-10 recipe key used|none>
      resource_reference=<plugin/repository resource used to recover|none>
      contract_conflict=<yes|no|uncertain>
      durable_gap_candidate=<yes|no|uncertain>
  omitted_sensitive_values=<yes|no>
COMMANDS_MATCH_HANDOFF=<yes|no>

Empty form:

COMMAND_SHAPE_FRICTION:
  encountered: "no"
  events: []
  omitted_sensitive_values: "no"
COMMANDS_MATCH_HANDOFF: "yes"

Retain material friction even if recovered. Distinguish product/test failure from
command-shape failure, and never retry in defiance of a deterministic correction.

## Follow-up: exact-head transport-launch remediation validation

This section supersedes the original campaign execution instructions for the
post-review validation only. The original sections remain provenance. The kickoff
supplies the new exact commit; its parent must be
`82fd7182a2303dc224dbef2e96c552bcaa0bea08`, base main `1d0933376d1ab45d96a8ecc64f14e9d995c5697c`.

Scope: B1 (typed local subprocess launch failures), D1 (65-tool documentation),
D2 (fresh unresolved deployment fixture). CPU only; no dependency modernization,
live venv maintenance, real mutation, service restart, or fixture recreation.
Use Build solely for authorized isolated setup and environment recovery, and
repository-native verification. Do not edit source/tests/docs/config/lock, commit
or push. Central owns semantic review and correction. Do not run the old campaign
again. Prior successful live fixture PR #91 remains untouched and must retain
the reserved unresolved conversation for post-merge acceptance.

1. From the live checkout, verify origin identity and inspect status, worktrees
   and remote refs without modifying its checkout. Fetch main and issue/90 before
   creating a uniquely named detached scratch worktree at the exact kickoff SHA.
   Verify fetched refs, parent, worktree HEAD, clean state and bounded delta.
   Stop on unexpected ref movement; no reset, rebase, force, or checkout of live
   source. Use fresh collision-safe scratch root and separate isolated venv
   (`UV_PROJECT_ENVIRONMENT` absolute path inside scratch). No production changes.
   Prefer actual live Python patch version if available without changing host.
2. From candidate, read AGENTS.md and current release gate. Use the locked
   environment (unchanged dependency pins and lock), with no live credentials
   or .env fallback for deterministic checks. Retain actual tool versions and
   import paths; use the existing offline fixture environment per section B.
3. Execute these commands directly in the candidate worktree, record actual exit
   status, complete sanitized native output and pytest counts/skip reasons:

```bash
gh --version
uv lock --check
uv sync --locked --dev
uv pip check --python "$UV_PROJECT_ENVIRONMENT/bin/python"
uv run --locked pytest tests/test_gh_client.py tests/test_pr_review_thread_resolution.py tests/test_graphql_request_policy.py tests/test_pr_review_thread.py tests/test_reviewer_client_isolation.py tests/test_mcp_protocol.py tests/test_release_gate_0_10_0.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked --with-requirements requirements-typecheck.txt pyrefly check
uv run --locked --with-requirements requirements-typecheck.txt pyrefly check tests/exercise_tools.py tests/test_gh_client.py tests/test_graphql_request_policy.py tests/test_mcp_protocol.py tests/test_pr_review_thread_resolution.py tests/test_release_gate_0_9_0.py tests/test_release_gate_0_10_0.py tests/test_tool_return_models.py tests/test_tool_schema_snapshot.py tests/test_write_schema_policy.py tests/test_write_surface_contract.py tests/test_write_transport_metadata.py tests/test_write_wrappers.py
uv run --locked pytest
git diff --check
git diff --check 1d0933376d1ab45d96a8ecc64f14e9d995c5697c HEAD
```

4. Explicitly report new launch regression scenario membership and results:
   read/write/stream x ENOENT/EACCES/EMFILE, launch cancellation, and actual
   public facade through real GhClient for mutation launch failure, confirmed
   mutation then readback launch failure, and ambiguous mutation then readback
   launch failure. Assert existing no-replay, typed state and redaction invariants;
   no test adaptation or suppression. Run the seven read-only integration tests
   separately using the authorized ordinary credential as in original campaign,
   never print credentials. If unavailable, mark NOT_RUN and return reason.
   A native gate failure is a finding, not permission to alter the candidate.
   Recover ordinary environment/setup problems and complete independent checks.
5. Final remote PR/head/base and local clean-state proof; report no source or
   production mutation. Previous fixture evidence remains at its original SHA
   and Central adjudicates criterion-level reuse; never relabel it as this run.

Evidence route: one sanitized private archive, not public GitHub evidence.
Use original evidence integrity/privacy and friction rules above, with this
reduced required matrix: summary.md (result, scope, identities, limitations);
source.json (initial/final exact refs, tree, clean state, complete changed path
list, unchanged dependency lock blob); gates-final.json (every literal command,
cwd, exit, runtime, counts/skips, start/end UTC, exact source), sanitized
native gate transcripts including complete changed-test Pyrefly invocation and
output; regression-outcomes.json (13 new cases by name and disposition);
friction.yaml (canonical ledger above); manifest.json (all payload paths,
SHA-256, bytes, criterion, provenance, omissions). Record actual venv/interpreter
and package consistency. Use archive verification and secret scanning from the
original contract. Raw host-private logs and credentials stay outside.
No host-before/after, dependency survey or new live fixture packet is required.

Return RESULT=PASS|FAIL|PARTIAL|BLOCKED|STALE, TESTED_SOURCE_SHA, base, tree,
gate outcomes, source mutation=no, live mutation=no, dependency changes=no,
EVIDENCE_PACKET_REQUIRED=yes, GITHUB_EVIDENCE_ROOT=none,
GITHUB_EVIDENCE_COMMIT=none, EVIDENCE_ARCHIVE_REQUIRED=yes,
PRIVATE_ARCHIVE_ADDS_REQUIRED_EVIDENCE=yes, PRIVATE_ARCHIVE_UPLOAD_REQUIRED=yes,
CENTRAL_REVIEW_ATTACHMENT_REQUIRED=yes, EVIDENCE_REQUIRED_ARTIFACTS,
EVIDENCE_INCLUDED_ARTIFACTS, EVIDENCE_MISSING_ARTIFACTS and reasons,
EVIDENCE_PRIVACY_CHECK, EVIDENCE_INTEGRITY_CHECK, EVIDENCE_ARCHIVE_STATUS,
EVIDENCE_ARCHIVE_PATH, EVIDENCE_ARCHIVE_SHA256, EVIDENCE_ARCHIVE_BYTES,
EVIDENCE_MANIFEST, canonical COMMAND_SHAPE_FRICTION ledger, and the required
operator attachment action. Do not claim review-ready or deployment acceptance.
