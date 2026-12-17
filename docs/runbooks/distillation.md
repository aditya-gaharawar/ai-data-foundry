# Distillation and student datasets

Use this for short, checkable math solutions in English, Hindi and Hinglish. The student learns a sequence, for example `7*20+7*3=161` for seven groups of 23. The tool validates the operands and the answer independently. It never runs generated code. Free-form explanations, arbitrary teacher instructions and logit distillation are outside this protocol. Model weights and inference stay outside the web process.

## Choose a source

After bootstrap, from the repo root, generate a reproducible reference dataset without any teacher.

```sh
uv run python scripts/distill.py baseline student-data --count 10000 --seed 42 --parallel-languages
```

Or run **Verified generation** in the console. On success expand **Prepare student training data**, choose a method, download the verified JSONL and use the command shown with the exact file and SHA-256. The console calls the existing authenticated export API. You can also replace `--count 10000 --seed 42` below with `--source "$FILE" --sha256 "$SHA256"` using the data artifact hash in the version manifest. Keep files in a private directory outside Git. Check current rights, retention and holdout status before each use. The offline process cannot see subsequent revocations.

Only direct verified.text@1 versions with training permission, original payload hashes and a single dataset version are accepted. The limit is 10,000 rows and 32 MiB. The tool checks every row before filtering. It rejects arbitrary uploads, removes duplicate problem identities and excludes the built-in 54-question benchmark. The prompt-key partition is fixed across languages and templates. Only the training split is eligible for a teacher. Check overlaps with any additional protected evaluations separately.

## Approve a teacher

Copy [distillation-grant.json](../../examples/distillation-grant.json) outside the checkout. It deliberately fails closed. Complete it only after review. Use a restricted, non-secret approval reference in the file. The grant and prices are included in the output manifest.

- Set `teacher` to the exact served revision returned by the endpoint, `source_terms_version` to the agreement revision, and `approval` to the recorded evidence ID (at least eight characters). Use an ISO date such as YYYY-MM-DD in `expires`, inclusive in UTC.
- Require permission for both transmission and downstream training. Only then set `allow_prompt_transfer` to true and `policy_decision` to allow. Approval to use an inference service alone is insufficient. A reviewer must verify the grant. The CLI checks fields and expiry and cannot authenticate a legal agreement.
- Choose `mode` and the server origin below. The endpoint must accept POST /v1/chat/completions, a system message, temperature zero and either max_tokens or max_completion_tokens as configured by `token_field`. Responses must include the exact revision, one assistant choice with finish_reason stop and token usage. No redirects or environment proxies.
- **loopback** uses an isolated unmetered OpenAI-compatible server on http://127.0.0.1 at a nonprivileged port. Set FOUNDRY_INFERENCE_TOKEN on both sides. See the [vLLM setup](generation.md#gpu-evaluation). Keep the host private. Do not forward a billable service through this mode.
- **https** takes an explicit HTTPS origin without a path. Independently set FOUNDRY_TEACHER_ORIGIN to the same reviewed value and supply FOUNDRY_TEACHER_KEY from a secret manager. In the grant specify positive input_usd_per_million, output_usd_per_million and budget_microusd. One dollar is one million microdollars. Check pricing, additional fees and provider-side limits first.
- **batch** omits origin and prices. It prepares requests and consumes existing authorized responses. It never submits a batch. Obtain separate permission for any paid submission.

## Plan and run

Use the same source arguments, grant, minimum and augmentation flag throughout. The following example uses Bash. The plan command runs offline. It writes requests.jsonl and plan.json. Inspect every request, model, origin, reservation, rights record and the SHA-256 before proceeding.

```bash
opts=(--count 10000 --seed 42 --parallel-languages --grant "$GRANT")
uv run python scripts/distill.py plan teacher-plan "${opts[@]}"
```

After explicit approval set REVIEWED_SHA to the reviewed plan_sha256. For live inference, choose one persistent private ledger (mode 0700) per operator. Never commit the ledger, credentials, grant or results.

```bash
uv run python scripts/distill.py run student-teacher "${opts[@]}" --approve "$REVIEWED_SHA" --ledger "$LEDGER" --concurrency 4
```

Loopback workers allow 1–32 concurrent requests. HTTPS processes one charge at a time. It reserves one token per UTF-8 input byte plus 256 template tokens and 96 output tokens, then reconciles each response at the approved prices rounded up to microdollars. Estimates are per plan. They cannot cap a provider invoice. Reconcile against the invoice and use an account limit. On interruption repeat the exact command with the same ledger and a fresh output path. Completed checksummed receipts are reused. A paid request with only a .pending record blocks automatic resubmission. Inspect the provider records before any further approval. Changing the plan or ledger can incur new charges. Filesystem checksums are integrity checks, not signatures.

For an existing batch, use a batch grant and JSONL results with custom_id, response.status_code and response.body matching the planned chat requests. Keep the raw file private.

```bash
uv run python scripts/distill.py import student-teacher "${opts[@]}" --approve "$REVIEWED_SHA" --responses "$RESULTS"
```

## Inspect the result

The CLI accepts a grounded equation, including commuted arithmetic or a two-part distributive product. Teacher refusals, truncated output and invalid equations are excluded without substituting synthetic labels. Missing, extra or duplicate response IDs, mismatched revisions, bad usage and insufficient acceptance stop publication. The default minimum is 90% of training rows. Set --minimum from 1 to 100 before planning. Review rejection counts and coverage by language, difficulty and topic. Review actual examples before training. No private reasoning fields or rejected free text are copied into training files or receipts.

Use train.jsonl for supervised fine-tuning. With --parallel-languages optionally include additional-1.jsonl and additional-2.jsonl. They share line numbers and targets with train.jsonl, each using another language and template. They add no teacher requests. Shuffle only the combined training streams. Keep validation.jsonl for selection and test.jsonl sealed for final evaluation. Both use deterministic reference equations. Empty partitions have no corresponding file. The `audit.jsonl` file records problem keys, sample attribution and line positions. The `manifest.json` file records coverage, file hashes and available usage. Keep this provenance with the dataset. Never treat the extra renderings as independent problems. Measure the student against the reference-only baseline using the same training budget and an independent held-out set before claiming gains.
