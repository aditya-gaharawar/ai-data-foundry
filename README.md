# AI Data Foundry

A working local console and API for multi-user text and image datasets: create or upload,
run a durable pipeline, validate, publish an immutable version, export JSONL and
verify a signed webhook through real local services.

P06 adds quality profiles, exact/near duplicate cleaning, category/box annotation,
independent reviews and adjudication, authored data cards, approved publication,
and real COCO/YOLO image bundles. Follow [the curation guide](docs/runbooks/curation.md).

The original V2 handoff remains in this repository. Its original README is in
`docs/handoff/README.md`. Read `BUILD_LOG.md` for executed evidence and
`verification/FEATURE_MATRIX.csv` for precise feature status. P07–P12 now add
permitted local model inference, real Blender perception scenes and a 3D viewer,
outbound compute leases, evaluation/search/feedback, governance/SCIM, artifact
erasure, ledger operations and signed local readiness/recovery evidence. See
[the expansion guide](docs/runbooks/expansion.md). This is a local candidate;
external integrations and production release remain blocked.

P13 adds bounded interval/daily workflow schedules and a personal in-app inbox.
Each launch rechecks current permissions, rights, governance and budget; pause,
resume, cancellation and immutable occurrence history work through the console,
API, SDKs and CLI. See [the automation guide](docs/P13_AUTOMATION.md).

P14 improves local recovery: API outages have an explicit reconnect screen,
expired sessions clear cached workspace data, the proxy bounds streamed control
requests, and readiness checks report each dependency independently. See
[local operations](docs/runbooks/local-operations.md).

## Verified generation

Open **Verified generation** to build multilingual practice sets, review estimated costs and inspect verification results. The [generation guide](docs/runbooks/generation.md) covers curriculum recipes, teacher and critic inference, protected evaluations, physics labels, replayable inventory traces, and JSONL or Parquet training shards. Try the [120-record example](examples/verified-curriculum.json).

[Student practice](docs/runbooks/generation.md#student-practice) turns validation results into reviewed practice by skill, language and difficulty. You can also create a balanced supplement offline without running a model.

[Quassar research loop](docs/runbooks/research-loop.md) coordinates diagnosis, reviewed practice generation and paired evaluation across bounded rounds. It makes no live provider calls.
[Physics datasets](docs/runbooks/physics-datasets.md) exports robotics, fluids, game-engine rigid bodies and rendering in provenance-labeled packs, and imports calibrated sensor logs separately.

[Student datasets and distillation](docs/runbooks/distillation.md) supports the existing verified generator, licensed OpenAI-compatible teachers and approved batch outputs. After a verified run, expand **Prepare student training data** for the signed download and local commands. To create a multilingual dataset without any model calls, run the following after bootstrap.

```sh
uv run python scripts/distill.py baseline student-data --count 10000 --seed 42 --parallel-languages
```

## Start

Requirements: Linux AMD64, Node 24, pnpm 11.25, Python 3.12, uv 0.13.4,
Docker Compose v2 and Make. Initial setup needs dependency registry access.

```sh
git clone https://github.com/aditya-gaharawar/ai-data-foundry.git
cd ai-data-foundry
# If testing the hardening branch before merge, check it out now.
make bootstrap
make dev
```

For the complete suite, install the optional engines before starting make dev.
On Ubuntu install libegl1, libxkbcommon0, libsm6, libxrender1, libxi6, libxxf86vm1
and libgl1. Then run the following in the shell that starts the services.

```sh
make local-model
uv run python scripts/setup_blender.py --env-output .local/blender.env
set -a
. .local/blender.env
set +a
pnpm exec playwright install-deps chromium
make dev
```

The model is pinned and licensed. The Blender installer verifies release 4.3.2. Missing optional engines report their
dependency blocker. Native weights and runtimes are not bundled in source ZIPs.

Open **http://localhost:3000**. API documentation is at
http://localhost:8000/v1/docs; the Temporal development UI is at
http://localhost:8233.

Two independent organizations are seeded idempotently:

| Account | Organization |
| --- | --- |
| `alex@foundry.local` | Atlas Research |
| `blair@foundry.local` | Meridian Lab |

Use the generated **`DEV_PASSWORD` in your private `.env`**. Credentials are
machine-local, ignored by Git, and never printed by bootstrap. Administrators
can provision individual accounts and roles in Members. Local authentication is
disabled in production. The console labels its development data.

The default runner uses Compose for persistent PostgreSQL, S3 and Temporal, with
supervised host application processes to fit the workspace. Ctrl+C stops those
processes; `make stop` also stops infrastructure while preserving named volumes.
Logs/PIDs are in ignored `.local/`. `make dev-containers` defines the full
container topology but requires more disk and is unverified in this workspace.

## First dataset

1. Sign in; create a text or image dataset and declare permitted source use.
2. Upload JSONL or PNG/JPEG, or configure the deterministic text source in a workflow.
3. Save the workflow, review its estimate/budget and launch.
4. Inspect real progress, logs, quality, samples and provenance.
5. Export the published immutable version as verified JSONL.

The CPU generator creates reproducible arithmetic tasks, without model calls.
Internal estimates use a configurable **nonbillable** local rate card, defaulting
to 0.001 USD per durably processed sample. Actual external cost remains zero.
Budgets are reserved before scheduling and reconciled at checkpoints.

## Developer access

Create a scoped API key in Settings. Secrets are revealed once; revocation is
immediate. APIs use `/v1`, Problem Details, request IDs, pagination and idempotent
creation. The checked contract is `packages/contracts/openapi.json`; TypeScript
and Python model contracts are generated from it.

Standalone Python SDK: `uv pip install packages/sdk-python`. The root install
also provides the SDK and CLI. Use a key from your credential manager:

```python
import os
from datafoundry import DataFoundry

with DataFoundry(api_key=os.environ["FOUNDRY_API_KEY"]) as client:
    for dataset in client.datasets.list():
        print(dataset.id, dataset.name)
```

The workspace-local TypeScript client is `@datafoundry/sdk`. Do not embed
privileged keys in a public browser bundle. The CLI reads `FOUNDRY_API_KEY` and
optional `FOUNDRY_API_URL`:

```sh
datafoundry doctor
datafoundry auth
datafoundry datasets list
datafoundry recipes validate examples/text-recipe.json
datafoundry runs watch RUN_ID
```

Exported JSONL is a sample envelope: training fields are under `payload`, with
sample/content IDs, source references and policy metadata alongside them. SDK
downloads verify SHA-256.

## Verify

Keep `make dev` running in another terminal:

```sh
make lint
make test
make test-load
make test-integration
make test-security
make test-e2e
make smoke
uv run python scripts/verify_fresh_database.py
make scan-security
uv run python scripts/benchmark_curation.py
# After the tests, with jobs drained
make test-recovery
uv run python scripts/stop.py
pnpm build
```

Integration checks use real services and retain synthetic evidence. They inject
worker/API restarts and verify no duplicate publication/accounting. Browser tests
cover create-to-export, multiple users, permissions, keyboard use, failures,
themes, responsive screenshots and axe. Screenshots are in
`verification/evidence/screenshots`; private traces/reports are in `.local/`.
Traces can contain session material and must not be published raw.

`make smoke` verifies the signed local webhook, SDK lifecycle, CLI and export.
The verifier runs on port 9100; its control endpoints require the local app
secret. The Webhooks UI supports creation, rotation, inspection and replay.
Arbitrary external destinations are disabled.

`make contracts` regenerates OpenAPI/models. `uv run python scripts/contracts.py
--check` detects contract drift; `uv run alembic check` checks migrations. GitHub
Actions runs the verification workflow on pull requests and pushes to main.
Inspect the results for the exact SHA before promotion.

## Hosted release procedure

Use a dedicated Linux host with Docker Compose v2, curl, Git and a TLS reverse proxy.
Rehearse this on staging first. Release is gated on a clean workflow, an independent
review and a restore drill for the specific environment. No hosted deployment has
been certified by this repository.

1. Check out the reviewed Git SHA in a clean directory. Keep the previous release's
   checkout and images available. Use separate hosts, private PostgreSQL databases,
   S3 buckets, Temporal clusters and secrets for staging and production.
2. Provision PostgreSQL 17 with verified TLS, and a private versioned S3-compatible
   bucket with conditional writes. Allow browser PUT from the exact console origin
   with the ETag response header exposed. Give the service only the necessary
   bucket and version operations. Block public reads. Use a dedicated private
   TLS Temporal endpoint with its default namespace and restrict network access
   to the backend. This configuration expects system-trusted certificates.
3. Copy `infra/hosted.env.example` to a private file outside Git, mode 0600.
   Fill all values, URL-encode database credentials and use a unique random secret
   such as the output of `openssl rand -hex 32`. Keep DEV_PASSWORD unset.
   Preserve the secret in a recovery vault. Rotating it requires a migration for
   encrypted webhook secrets and invalidates signed tokens.
4. Configure the reverse proxy for the HTTPS origin in ALLOWED_ORIGINS. Route
   requests to the loopback web port and preserve Host and Origin. The API and
   worker stay on the private network. Do not expose the development stack.
5. From the repository root run the following commands. Use an absolute path
   for the private environment file. Inspect the migration and take a verified
   backup before the migration step. The index migration can block table writes.

```sh
export APP_ENV=staging
export FOUNDRY_ENV_FILE=/etc/foundry/staging.env
export WEB_PORT=3000
bash scripts/release.sh build
bash scripts/release.sh check
bash scripts/release.sh migrate
# Once only on a new, empty environment, in an interactive terminal
bash scripts/release.sh owner
bash scripts/release.sh start
export FOUNDRY_HTTPS_ORIGIN=https://foundry.example.org
bash scripts/release.sh validate
```

Use the exact configured HTTPS origin and Python 3 on the host. Validation is
read-only. It checks the running API, worker and web image IDs against the
local release tags, migration heads, bucket versioning, dependency status,
worker heartbeats and the configured environment. Both loopback and the HTTPS
proxy must return healthy, uncached responses and reject anonymous dataset
access. Retain the output with the release SHA. These checks still require
the authenticated release rehearsal below.

The owner command reads a password without echoing it. The start command requires
healthy services and probes the API through the web proxy. Verify HTTPS, cookie
security, login, a synthetic publication, the exported checksum and tenant
isolation before opening traffic. For promotion repeat the procedure at the
same SHA with APP_ENV=production and a separate private production file.
Skip owner provisioning on existing databases. The base hosted image supports
the core text and upload flows. Optional local engines, SSO, billing and external
webhook delivery are outside this configuration.

### Architecture, monitoring and rollback

The console calls FastAPI through the web proxy. PostgreSQL stores tenant data,
workflow checkpoints, audit entries and a transactional outbox. Temporal runs
durable CPU jobs. S3 stores versioned content. New manifests include a page map
for checksum-verified reads. Old manifests retain the full-file reader.

Monitor /api/v1/health/live and /api/v1/health/ready through HTTPS, container
health and worker heartbeats. Alert on failing readiness, stale workers, increasing
outbox age, webhook dead letters, rising database checkout times or a nonzero
ledger discrepancy. Keep request IDs for diagnosis. Avoid logging cookies, signed
URLs and request bodies. The worker health probe measures shared heartbeat
freshness, not per-process progress. Configure alert delivery on your host.

Before release, stop admissions, pause schedules and drain jobs and erasures.
Coordinate database snapshots, object version inventories and Temporal backups
under a common recovery point. Encrypt backups and keep a separate off-host copy.
Restore into an isolated environment first and verify object checksums, a sample
read and the ledger. The local restore drill is insufficient for hosted recovery.

On regression, close traffic, stop the new worker, switch to the previous
compatible checkout and run its start command with the same environment and
retained images. Verify health and the publication flow before reopening.
For the first hosted release, keep traffic closed if there is no compatible
predecessor. Never automatically downgrade a live schema or delete volumes.
Escalate any required data restore for explicit approval.

## Boundaries

- UTF-8 text JSONL, at most 20 MiB and 10,000 records; inline JSON Schema.
- PNG/JPEG uploads, at most 6 MP and 4096 pixels per edge; normalized private previews.
- Local curation: 500 samples / 20 MiB; text categories and image boxes.
- Linear typed recipes; no arbitrary code or general branching execution.
- Blocking schema, integrity, review, annotation, duplicate and declared-rights checks.
- Authenticated, tenant-bound signed export grants.
- Local demo users or operator-provisioned password accounts and scoped API keys.
- RustFS provides tested S3 storage because MinIO registries were unavailable.
- The [operator guide](docs/runbooks/generation.md) covers multi-object sorting,
  isolated vLLM evaluation, permissioned Together trials and independent SVAMP
  measurements. GPU and paid experiments require separate infrastructure and
  authorization. Tenant execution stays disabled for those integrations.
- Real CPU model and Blender operators; external image providers, Isaac,
  Kubernetes/Kueue, Slurm, SSO and enterprise invoicing remain blocked.
- Native PII patterns, exact holdout hashes and artifact erasure have explicit
  limits; full safety/compliance or scientific model-quality claims are not made.
- Local metadata/object recovery and a bounded read load test; staging,
  independent pentest, production SLA and deployment are unverified.
- The optional model runtime pins DiskCache 5.6.4 and refuses configured caches.
  The security scan fails on any reported Python or npm advisory.
- No automatic paid calls, external compute provisioning or production deployment.

See `docs/decisions/`, `docs/runbooks/local-operations.md` and the handoff phase
files for implementation decisions and remaining release gates.
