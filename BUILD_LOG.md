# Build evidence log

Latest checkpoint: **2026-11-06 10:44 IST**, P13 bounded automation and private notifications. [Detailed evidence](verification/evidence/p13/VERIFICATION.md). Historical checkpoints follow.

Delivery checkpoint: **2026-11-05 02:30 IST**. The imported archive was a planning package;
there was no AI Data Foundry implementation, repository, configured provider or
remote at baseline. Its SHA-256 manifest was verified before import. Original
planning evidence/manifest are retained under `docs/handoff/`.

## Implemented local milestone

| Phase | Verified behavior | Proof and limits |
| --- | --- | --- |
| P00 | New Git project; locked Next.js/FastAPI/Postgres/S3/Temporal runtime; migrations, private secrets, Make targets and CI configuration | Real local health and fresh DB proof. Compose infrastructure plus host application runner. Full application-container execution and remote CI unverified. |
| P01 | Tokenized Geist console, navigation, project selector, command menu, themes, priority routes, real states | 24 screenshots, axe in both themes, responsive widths, keyboard-only lifecycle. Human screen-reader signoff remains. |
| P02 | Separate accounts, memberships/roles, two organizations, sessions/CSRF, hashed scoped keys, audit and revocation | Security tests, actual administrator-created Viewer, cross-tenant denial and revoked-membership logout/re-authentication checks. Local auth only. |
| P03 | Dataset registry, metadata search/cursors, signed multipart upload, server checksum and safe preview | SDK multipart >5 MiB and real browser S3 upload/CORS. Text JSONL only. |
| P04 | Typed linear recipes, immutable revisions, durable outbox/Temporal, checkpoints, budgets/usage, quality, immutable versions and signed export | Real 100-record lifecycle, killed-worker 10,000-record recovery, idempotent effects, cancel/retry, quality and budget negatives. General DAGs/external engines deferred. |
| P05 | OpenAPI 3.1, generated TS/Python contracts, SDKs, CLI, HMAC webhooks with retry/dead-letter/replay | Both SDK flows, standalone SDK environment, CLI, raw-body signature verification and complete browser flows. Wider provider/compute commands deferred. |
| P06 | Immutable quality profiles; exact/near cleaning; real PNG/JPEG decoding/preview; category/box labels; assignments, independent consensus/adjudication, correction history; authored data cards, blocking review gate and immutable approval; durable reviewed JSONL/COCO/YOLO publication; both SDKs and CLI | 51 unique automated tests across the current core, production build, clean migration and API-restart proof, 18 new screenshots. Text/image local limits; no model suggestions or accuracy guarantee. Full report: `verification/evidence/p06/VERIFICATION.md`. |

## P00–P05 baseline commands and results

All executed check summaries and command outputs are under
`verification/evidence/VERIFICATION.md` and its adjacent logs: bootstrap (exit 0),
lint (0), unit/contract **13 passed** (0), integration **9 passed** (0), security
**7 passed** (0), browser **6 passed** (0), smoke **1 passed** (0), production web
build (0), fresh-database exercise (0), Alembic drift (0) and contract drift (0).
The smoke test repeats an integration scenario; do not count it as an extra test.

Real persisted run: `run_bcc47efd4638471b8064823780348eba`; version `ver_bcc47efd4638471b8064823780348eba`;
100 exported JSONL records. Artifact/manifest/source hashes, actual API fields,
second-tenant denials and verified webhook metadata are saved in
`verification/evidence/api-proof.json` and `webhook-proof.json`. No credentials,
cookies, signing secrets or signed grants are included in those evidence files.

## Corrections discovered during execution

- Official MinIO registry retrieval failed. An official digest-pinned RustFS
  container provides S3; real compatibility tests passed. MinIO itself was not run.
- Initial migration ordering put composite FKs before referenced unique indexes;
  ordering was corrected and verified against a completely fresh database.
- Temporal required correct volume ownership and local NO_PROXY settings for
  internal gRPC; the pinned persistent development server now passes readiness.
- The editable root install initially preceded creation of the SDK directory;
  reinstalling the package fixed discovery, and a standalone SDK package/install
  test proves clean-environment usage.
- Accessibility checks exposed a search accessible-name mismatch, loading role
  markup and third-party attribution contrast. All were corrected and rechecked.
- The API restart test initially accepted the old server's final response;
  it now waits for a different PID and a real responding replacement process.
- Generated-model import spacing caused a drift check; the generator now emits
  the same canonical formatting as the checked models.
- Browser upload proof exposed a workflow target lost on navigation. Saving now
  preserves its dataset; existing ingestion workflows resolve their source's
  tenant-scoped dataset. Browser tests assert the original dataset identity.
- Removed members could otherwise authenticate without a workspace. Login now
  rejects that state; logout can safely clear a revoked member's session.
- Access logging was hardened to exclude signed query strings. Legacy local log
  grant values were redacted; checked evidence contains no reusable credentials.

## Changed subsystems

Web console and BFF; API/domain models and three explicit migrations; CPU/Temporal
worker and transactional event delivery; SDKs and CLI; Compose/Docker/CI tooling;
security/integration/browser tests; reproducible examples; architecture decisions,
runbooks, route contracts and feature matrix. No unrelated workspace repository
was modified.

## True remaining limits and next phase

The full 108-feature product is not complete: **51 TESTED, 13 INTEGRATED with
explicit limits, 44 NOT_STARTED**. No feature is marked released. The local core and P06
curation/annotation work; P07 authorized model generation is next. Model adapters, GPU/HPC,
simulations, enterprise identity/billing, advanced quality and production ops
remain later phases. No authorized provider credentials/rights or compatible
RTX/cluster are configured; no fake provider/GPU results were produced.

The default runner fits this workspace's constrained disk by running application
processes on the host and persistent services in Docker. Full app-container
execution, remote PR/CI execution, production security/load/restore and human
screen-reader review are not claimed. No Git remote is configured, so no PR was
opened or merged. All work is locally reviewable. No paid calls/infrastructure,
external model transmission, public publishing or production deployment occurred.


## P06 executed checkpoint

Current verification: **51 unique automated tests passed** (20 unit/contract,
15 integration including one targeted rejection case, 8 security, 8 browser).
Bootstrap, lint/type checks, optimized production build, clean-database migration
and persistence, OpenAPI/Alembic drift checks and smoke all exited 0. Smoke repeats
a core scenario and is not counted again. Exact commands, outputs, failures and
corrections are in `verification/evidence/p06/VERIFICATION.md` and adjacent logs.

The phase adds four tenant-scoped tables and migration `0730f891010f`, bounded
image decoding, a typed reviewed-source worker path, review/data-card console
routes, generated contracts and SDK/CLI parity. Server-side checks enforce
assignment, current role/scope, expected revision, independent users/adjudicator,
annotation validity, coverage, schema, source rights and immutable approval.
PostgreSQL rejects mutable history and frozen evidence. Signed exports contain
the same accepted labels as the UI; actual synthetic COCO/YOLO bundles and JSONL
are retained alongside source/manifest/checksum and second-tenant denial proof.

Reviewer corrections, review history, data card and manifest survived an actual
API restart with a different PID. Browser flows cover two independent labelers,
administrator adjudication, image upload/box publication/download, safe source
rendering, keyboard review, all original core journeys, responsive widths and
light/dark axe checks. Eighteen new P06 screenshots are retained.

The first live-service test attempt hit an exited supervisor; it was restored
before retesting. Native-select test selectors and duplicate unlabeled landmarks
were corrected. The extra Axe capture harness was adjusted to use an explicit
BrowserContext. Passing results reflect executed corrected code, not substituted
responses. See the detailed evidence report for scope and exact outputs.

P06 is a verified local text-category/image-box slice. Machine suggestions,
semantic dedupe, advanced annotations and measured label accuracy remain pending.
No remote, paid provider or production system was changed. A reviewable local
branch and `docs/reviews/P06_PR.md` are prepared; opening the required hosted PR
is blocked because this checkout has no Git remote. Nothing was pushed or merged.


## P07–P12 executed local expansion

Checkpoint: **2026-11-06 01:29 IST**. The requested combined phase build now has real CPU
teacher generation, Blender perception artifacts/3D preview, scoped outbound
compute leases, version search/diffs/evaluation/feedback, privacy/license/review
policy, independent hold/erasure approvals, local SCIM Users, durable shared-safe
artifact deletion, ledger/incidents and signed local recovery/readiness.

**77 unique tests passed**: 25 unit/contract, 23 integration, 13 security and
16 browser. Bootstrap, lint/types, OpenAPI/Alembic drift, fresh DB/restart/tenancy,
smoke and optimized build passed. Two genuine generation/render browser journeys
were repeated against the optimized local server. Native smoke repeats and the
core smoke are not extra unique tests.

Actual recovery verified 1556 object versions,
186,342,895 bytes, 161
manifest seals, 38 metadata tables and two
tenants through an isolated restored API. Temporary DB/bucket cleanup passed.
The bounded 60-request/4-concurrency local load
had zero errors and p95 103.83 ms. It is not a production SLA.

All seven source-bound local readiness gates passed; the persisted report is
HMAC signed and verified. Production release remains BLOCKED_EXTERNAL. The
optional diskcache advisory, unconfigured SSO/provider/cluster/RTX/staging,
independent pentest and remote CI/review remain explicit release blockers.
Cryptography/Pillow were updated and rescanned; no zero-advisory Python claim
is made. Native PII/exact holdout and artifact-erasure limits remain documented.

All exact commands, native artifacts, screenshots, early failures/corrections
(including metadata-loading and recovery-helper fixes), source hashes and
limitations are in `verification/evidence/p07-p12/VERIFICATION.md`. Historical
P00–P06 evidence is retained; current regression captures are saved separately.
Feature counts are {'TESTED': 70, 'INTEGRATED': 22, 'NOT_STARTED': 8, 'BLOCKED_EXTERNAL': 8}. No feature is marked RELEASED.

Local branch `phases/p07-p12-completion` and six phase review drafts are prepared.
No Git remote exists, so no hosted PR or merge is claimed. No paid service,
private production import, external model inference, cloud resource, public
publication, remote repository or production system was changed. The source
bundle excludes private secrets, weights, native binaries and recovery backups.


## P13 executed local automation phase

Workflow schedules now pin immutable recipe revisions and enforce future windows,
interval/daily cadence, IANA timezone semantics, launch limits and per-run/total
internal budget caps. The PostgreSQL due queue in the existing worker dispatches
real Temporal runs through the shared manual admission function. Current user,
role, key, source, policy and budget checks can block a launch; transactions leave
no rejected reservation. Pause/resume/cancel, overlap/backlog skips, immutable
occurrences and delegated-authority takeover are backed by persisted behavior.

A personal in-app inbox and unread bell consume actual terminal run events and
schedule notices. Recipient/tenant isolation, deduplication, signed cursors,
idempotent reads, fresh server cutoffs and current-access navigation are verified.
No external message delivery was added. Python/TypeScript SDKs, dedicated CLI
commands, generated OpenAPI contracts and complete console controls are included.

**92 unique tests passed**: 30 unit/contract, 28 integration, 16 security and
18 browser. The final complete browser run passed against the optimized local
console, including the existing native CPU model, Blender, compute, evaluation,
governance and keyboard flows. Lint/types, build, contract/Alembic drift, fresh
migrations/auth/restart/tenant checks and the existing end-to-end smoke passed.
Repeated smoke/operator checks are not additional unique tests.

The isolated recovery verified **2,002 object versions / 224,278,437 bytes**,
**242 manifest seals**, **41 metadata tables**, and two tenants, including an
actual restored API's auth, tenant-negative and sample-read checks. Temporary
resources were cleaned up. The bounded 60-request/4-reader check had zero errors,
60.02 ms p50 and **83.69 ms p95**. These are local measurements, not a production SLA.

All **eight source-bound local readiness gates passed**. The HMAC-signed report
was recomputed and verified for source
`f05db523e5f2021bf8885f24d27ae76134873ee6727e9f4f5333426034069a30`.
Production remains BLOCKED_EXTERNAL. The optional diskcache advisory and existing
identity, infrastructure, staging, independent review, remote CI/review and SLA
blockers remain explicit. No feature is marked RELEASED.

Initial added tests used an incorrect governance route/status and were corrected.
Browser verification then caught an empty-state heading jump and a hidden table
label that widened mobile documents. Both were fixed. Repeated inbox testing
also removed cross-test unread-state assumptions and improved mark-all to fetch
a fresh server cutoff while preserving later notices. Earlier failure logs and
the final clean run are retained. Historical P00–P12 captures/JSON proofs were
preserved; current regression captures are copied under the P13 evidence tree.

Feature counts are 72 TESTED / 22 INTEGRATED / 6 NOT_STARTED / 8 BLOCKED_EXTERNAL.
Branch `phase/p13-automation-notifications`, ADRs and a local PR draft are prepared.
No Git remote exists, so no hosted PR, push, merge or deployment is claimed.
Source and screenshot bundles exclude private settings, native weights/binaries,
raw recovery archives and browser traces. No paid service or production system
was used or changed. See the detailed report and `commands.json` for evidence.


## P14 — Local reliability and recovery

6 November 2026. The user cancelled deployment and requested codebase improvements.
Implemented explicit API-outage recovery, session-expiry cache removal, readable
malformed/network errors, a streamed 1 MiB proxy control-body limit, independent
bounded readiness probes, and an evaluation-import/feedback selector race fix.
No schema change, paid provisioning or deployment was performed.

Verified 107 distinct cases: 35 unit/contract, 30 integration, 16 security and
26 browser cases across the full run and focused recheck. Lint, TypeScript,
optimized build, schema/contract drift checks and real export/webhook/SDK/CLI
smoke passed. The final full browser run had 25 passing cases and one delayed-route
test cleanup failure; that cleanup was corrected and the remaining case passed
separately. The application code did not change between those two runs. Exact
commands and exit codes, including the nonzero browser-suite exit, are retained
in verification/evidence/p14/commands.json.

The wider run exposed and fixed the real evaluation selector race. An earlier
integration attempt could not replace its worker because the local supervisor
had stopped. Verified orphan processes were stopped and the stack restarted
under a detached supervisor; the complete integration/security suites passed.
A native S3 client cleanup error and initial browser locator/focus assertions
were corrected before final verification. No initial failure is presented as a pass.

See verification/evidence/p14/VERIFICATION.md for results, screenshots, runtime
health and source hashes. New regression captures are stored under P14 and prior
phase artifacts restored. Work is on phase/p14-local-reliability. The local stack
is running at localhost:3000 with real API, storage, database and workers.


## Local runtime hardening follow-up

Implemented duplicate-start locking, occupied-port checks, atomic PIDs, bounded
restart backoff and failure exits, closed log handles, graceful shutdown/escalation,
and worker-aware host readiness. Four unit cases plus real scheduler recovery and
smoke passed; lint/types passed. Live duplicate-start and paused-worker negatives
passed and the local app was restored to ready. Evidence is in
verification/evidence/runtime-hardening/VERIFICATION.md. No deployment performed.


## Security audit and new private GitHub repository

User authorized a security audit and creation/upload of a new GitHub repository.
Confirmed and fixed API-key organization metadata leakage on two identity routes,
incorrect advertised scopes, and oversized-upload rejection state/body cleanup.
40 unit/contract, 18 security and two browser cases passed; lint/types and smoke
passed. Scan checked 698 historical blobs without matching current private values
or recognizable GitHub/private-key patterns. Known optional diskcache advisory
remains, with disk caching disabled. CI changed to manual runs and read-only
permissions. See verification/evidence/github-audit/VERIFICATION.md.


GitHub publication attempt: authenticated as aditya-gaharawar. Creating the new
private ai-data-foundry repository was rejected by GitHub GraphQL with
"Resource not accessible by integration (createRepository)". No repository or
remote was created and no code was uploaded. A dependent push also failed because
origin did not exist. Publication remains blocked on repository creation/access.


GitHub publication completed after the user created the private repository and
granted access. Verified the repository was empty and private, then pushed the
audited history to main at https://github.com/aditya-gaharawar/ai-data-foundry.
CI remains manually triggered; no deployment was performed.

## List queries, curation and console follow-up

Base commit e59b234. Batched page enrichment preserves the page's tenant and ID
scope. For a nonempty page of N entries, the page and enrichment use two SQL
statements instead of N + 1, excluding permission and project checks. This is a
source-level count. No database timing or end-to-end speed ratio was measured.

Text deduplication indexes sorted trigram prefixes and verifies candidates in
input order. The prefix bound depends on the profile minimum of 0.5. Sets with
many shared prefixes can still produce quadratic candidate counts. Review
history is grouped once. Login and overview are simpler, search waits 200 ms
for typing to stop, and project changes reset dataset pagination.

Checks performed outside the application in an isolated JavaScript runtime
- Enumerated all 261,121 ordered pairs of nonempty subsets of nine tokens.
  All 62,701 pairs with Jaccard similarity at least 0.5 shared a prefix token.
- Exercised the search hook with stubbed state, effects and timers. Eleven
  rapid characters produced one settled update. No browser was involved.

The execution environment failed during provisioning. No shell exit codes,
screenshots or application-level checks are available. CI is manual. Pending
checks include make lint, make test, make test-integration, make test-security,
make test-e2e, make smoke, pnpm build and the curation benchmark on both commits.
No deployment or external provider work was performed.

## Production hardening branch

Started from 072bdc1 on production/foundry-hardening. No hosted target was
provisioned. Existing accounts, contracts and published objects are retained.
The branch adds a reversible index migration. Run it during a maintenance window.

GitHub Actions run 49733458707, static job 153204806521 on df7b9e6
- Ruff checks, TypeScript checks, unit tests and Next.js build exited 0.
- 62 tests passed in the unit selection. Integration and security tests run separately.
- The original e59b234 implementation and the branch produced matching report
  hashes on eight benchmark cases. Median of seven 500-row runs in milliseconds
  was 391.70 to 16.69 for distinct data, 9.34 to 2.23 for exact repeats,
  451.63 to 224.99 for a shared prefix and 15.55 to 12.40 for near repeats.
- Earlier runner findings included unsorted imports, index formatting, Blender
  archive root handling and host CA mount portability. Consult the exact head
  run for final service, browser and container status. No staging or production
  sign-off is implied.

## Training integrity and dependency review

On production/generation-studio, updated only DiskCache in uv.lock and removed two advisory exceptions. The runtime still refuses caches. Added optional deterministic problem splits, payload checksum and identity checks, consistent Parquet reward schemas and an Arrow round-trip check in CI. No API route or model change.

Local checks exited 0 for uv lock --check --offline, Ruff on changed Python files, PYTHONPATH=apps/api python -m pytest --noconftest -q tests/test_generation.py tests/test_training.py (18 passed) and PYTHONPATH=apps/api python scripts/check_parquet.py (four formats, eight shards each). GitHub Actions 49764187447 covers the dependency change. Consult the current head workflow for the full stack status. No deployment or external inference.

## Offline environments and paired trials

GitHub Actions 49764941053 and 49764948197 passed the security, training export, real services and release image checks at a70ad93. CodeQL run 49764940205 passed. Added CLI environments and model trial files without changing any public route. Instructions and boundaries are in docs/runbooks/generation.md.

Local checks exited 0 for Ruff on the new files and PYTHONPATH=apps/api python -m pytest --noconftest -q tests/test_environments.py tests/test_training.py tests/test_generation.py tests/test_trials.py (24 passed). The initial 16 by 16 grid missed the decay tolerance. A 24 by 24 grid passed at the same tolerance. Three processes reproduced the serial arm run. Eight offline browser episodes passed using a temporary Chromium binary after the system executable was missing. No extra browser package was added to the project. The trial planner emitted 816 training rows and 54 requests across four files at seed 42. Parser tests use protocol fixtures and provide no model-quality evidence.

No commercial inference, training, GPU throughput, real hardware, general desktop tasks or deployment verified. See the head workflow for service checks and browser evidence.

### External test preparation

Prepared the pinned GSM8K test split on four ranks (330, 330, 330 and 329 questions). cmp on the default and external training files exited 0 with 816 examples in each. Ruff and the focused pytest selection above exited 0 with 26 tests. Added read-only completed Batch retrieval. No credentials were used and no provider response, fine-tuning result or hardware throughput is claimed. No change to existing admission or billing.

### SCIM revocation regression

Push workflow 49832984333 failed the browser assertion for a newly revoked provisioning token. The same commit passed the browser phase on PR run 49833004331. The console previously discarded the mutation result and relied on a global refetch. It now copies only the server-confirmed revoked flag into the matching organization and token, cancels older list reads and revalidates the scoped list. The browser test additionally checks the POST status and response identity and verifies persistence after a reload. The exact timing of the original intermittent failure was not captured. See the final commit checks for regression evidence.

### Holdout isolation

Both 19a6322 workflows passed the stronger browser assertion, including reload. The push security run 49835319001 caught an existing training overlap during holdout setup. Replaced random addition fixtures with separate verified algebra bands for the integration, security and browser holdouts. Added a negative test that deliberately publishes identical inputs twice and requires HOLDOUT_ALREADY_CONTAMINATED. The post-protection training, search and export rejection assertions remain enforced. No admission checks or production data were changed.

### Schedule input normalization

PR run 49837899311 passed while the push run 49837881587 failed on Playwright filling the exact-minute value 2026-12-16T21:28:00. The test helper now follows datetime-local normalization by omitting zero seconds. A browser regression test checks round trips on both sides of midnight and at exact minutes. All 86,400 second offsets in a local Node round-trip check passed. Existing schedule assertions and production timing are unchanged.

## Resumable evaluation and paired model comparisons

Baseline 7be4f66 passed GitHub Actions runs 49844980162 and 49844960297. Added opt-in worker checkpoints, atomic JSONL publication and a compare command for complete result sets. No new public route or production configuration. See docs/runbooks/generation.md for usage and storage boundaries.

Ruff formatting and lint on scripts/model_trials.py and tests/test_trials.py exited 0. PYTHONPATH=apps/api python -m pytest --noconftest -q tests/test_{generation,training,trials,environments}.py exited 0 with 28 passed. Protocol fixtures demonstrated interrupted recovery, tamper detection and order-independent comparison. No new external inference, paid training or GPU evaluation ran. See the head CI run for full service verification.

## Quassar operator experiments and release checks · 2026-12-17

Compared all four original branches. The console fix matched main. Generation Studio included all 21 hardening commits plus 32 more. Merged the combined work through PR #2 and verified the tree at f4def1e. This follow-up keeps billable tools outside the tenant API. No public contract or UI changes.

Local commands exited 0 with PYTHONPATH=apps/api set for Python. Ruff check and format --check passed on the changed Python files. bash -n scripts/release.sh passed. python -m pytest --noconftest -q tests/test_{trials,environments,training,generation,managed_trials,release_probes}.py passed 39 tests. python -m foundry.environments sort with --count 100 wrote 24,717 sampled states, 100/100 final placements successful at seed 42 onwards. Both managed trial planning commands completed offline. Provider fixtures exercise protocol and failure handling only.

python scripts/benchmark_svamp.py /tmp/SVAMP.json measured mean balanced operation accuracy of 35.33% classic and 41.41% varied across five seeds on the pinned 617-item subset. Raw accuracy was 28.75% and 31.15%, below the 65.48% always-subtract baseline. This weak transfer result supports further curriculum work. No LLM quality claim follows.

See docs/runbooks/generation.md and README.md for reproduction. Check the branch workflow for hosted image builds and local-stack verification. This workspace lacks Docker, a GPU and provisioned hosted targets. No live paid request, managed training, GPU benchmark, physical robot trial, staging or production deployment ran. Before promotion, validate the approved release on each host and retain authenticated workflow evidence.

The first PR #3 static job at 10da844 passed 101 tests, lint, typecheck and the production build. The image job and all three CodeQL analyses passed. A subsequent command review found a missing --rank in the one-host example and provider optimizer fields missing from submission. Corrected both, separated the estimate payload from optimizer parameters, and added opt-in vLLM iteration counters. The same local pytest selection exited 0 with 40 tests, including histogram aggregation, missing labels and counter reset rejection. Ruff, offline training plan generation and worker --help exited 0. Live provider and scheduler behavior remain unverified.

## Quassar student data and teacher distillation · 2026-12-17

Branched from PR #3 at 77ec6b7. Added verified sequence distillation, a deterministic baseline, language augmentation, batch import, local concurrency and an operator-gated HTTPS client. The console reuses authenticated version exports and provides the exact source digest to the operator. No new public API, database migration, credential storage in the app or tenant provider access. See docs/runbooks/distillation.md.

Ruff check and format passed for the new Python files. PYTHONPATH=apps/api python -m pytest --noconftest -q tests/test_{distillation,trials,environments,training,generation,managed_trials,release_probes}.py exited 0 with 54 tests. A loopback HTTP fixture exercised actual transport, concurrent calls and restart with the server off. No model performance is inferred.

PYTHONPATH=apps/api python scripts/distill.py baseline artifacts/Quassar-Math-v1 --count 10000 --seed 42 --parallel-languages exited 0. Excluded one reserved benchmark identity. Retained 8,019 train, 994 validation and 986 test identities. The two optional streams give 24,057 training prompts. An independent local check recomputed all 26,037 equations with exact rational arithmetic, verified file hashes and prompt keys, and found no duplicate prompt or identity crossing splits. Teacher approvals, live external calls, measured student gains and production deployment remain outside this verification. See the branch workflow for real-service and browser evidence.

## Quassar student practice · 2026-12-18

Based on f02ed39. Extended evaluation slices, reviewed feedback, recipe admission, the worker and the console. Practice templates have separate stable IDs so existing seeded generation remains reproducible. The CLI scores validation batches or produces disjoint training supplements offline. No provider access, schema migration or new API route.

Local commands exited 0 with PYTHONPATH=apps/api for Python. Ruff check and format --check covered the changed Python files. python -m pytest -q --noconftest tests/test_{practice,distillation,trials,environments,training,generation,managed_trials,release_probes}.py passed 66 tests with one dependency deprecation warning. python scripts/student_loop.py prepare /tmp/practice-demo --model student-demo-v1 prepared 994 answer-free prompts. python scripts/student_loop.py supplement artifacts/Quassar-Practice-v1 --per-group 10 produced 720 training identities with two optional translations per problem.

python scripts/benchmark_practice.py produced identical reports twice. Across five seeds, mean held-out topic recognition was 52.22% before practice, 76.67% with balanced practice and 75.56% with error-weighted practice. Each arm added 216 tasks. The 54 multilingual prompts represent 18 underlying problems. No live teacher, student training, independent LLM gain or production deployment was measured. See the pull request workflow for full-stack checks, including the new API and Playwright tests of /evaluations and /generation and the approved-practice screenshot when successful.

## Quassar research loop (offline operator workflow)

- Added a four-stage CLI: prepare answer-free evaluation requests, plan targeted practice from diagnostic errors, generate verified training rows with a reviewed plan hash, and compare two revisions on the same frozen holdout.
- Campaign budgets bound generated identities and imported evaluation tokens across rounds. A reviewed result is required to advance, and a regression stops the loop for review.
- Verification: Ruff and `git diff --check` passed; `make test` passed (132 passed, 57 deselected). The CLI fixture exercises all four commands with synthetic response envelopes. Additional tests cover approval, holdout overlap and checksums, budget exhaustion and regression.
- No database/browser verification, live training, inference call, paid job, or deployment was performed for this CLI change. Candidate weight provenance and any causal improvement claim require independent evidence from the actual training and evaluation runs.

### Matched-budget research trials

- Added opt-in balanced control bundles and a runner handoff contract. Imported receipts must match baseline weights, frozen recipe, common data, seed, steps, tokens and the verified practice pack for each arm.
- The comparator now checks targeted gains against both the baseline and the balanced control. Ties, regression, budget exhaustion and missing evidence cannot advance the campaign. Both arms count against data and evaluation budgets.
- Fixed next-round preparation to use the promoted model digest from the approved result when the campaign reserved only the next baseline ID.
- Ruff, `git diff --check`, and `make test` passed (133 passed, 57 deselected). Fixture coverage includes unequal receipt rejection, equal pack sizes, control ties, disjoint data and next-round budget/weight continuity. No paid jobs, deployments, or claims of measured model gains.

### Quassar physics and game-engine data packs

- Added a bounded offline pack builder and separate calibration-checked sensor capture importer. CPU reach/sort/vortex, Godot 4.8 rigid-body drop and Blender 4.3.2 perception ran from the same local entry point. The smoke pack contains three seed groups, 15 engine episodes (including three rendered scenes), nine RGB/mask/GLB sets, and 34 checksummed files.
- Verified mass conservation and energy decay, arm target/placement, Godot acceleration/bounce/settling, Blender file/mask/calibration shape and the final inventory. Blender labels come from the existing analytic drop model, not Godot.
- Ruff and `make test` passed (135 passed, 57 deselected). Sensor ingest was tested with synthetic fixtures; no authentic capture, physical hardware validation, production deployment, or live training was performed.
