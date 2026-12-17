# Generation and evaluation

Start from the README setup. For an existing local installation, drain workers and take a backup before applying the additive search migration with `uv run alembic upgrade head`. Run `uv run alembic check` before restarting. The new prompt key is nullable for existing records. Allow a maintenance window for creating the index on large tables. Old protected text versions without prompt keys require a sealed-content read during overlap checks. Keep the additive schema if rolling back the application.

## First verified run

1. Create a text dataset with training permission and a schema that accepts the standard prompt and response plus metadata. Keep benchmarks separate.
2. Open **Verified generation** at `/generation`. Pick the dataset, size and seed. Adjust the relative weights. A zero in the console removes a category. In the API, omit it. Each group needs a positive integer weight.
3. Choose **Save and estimate**. Check the nonbillable estimate, then choose **Generate verified samples**. The console uses a $10 internal cap for custom plans. An approved proposal carries its own cap.
4. Review measured counts, repairs and failed constraints. Follow the dataset link to inspect the published version and download its JSONL. Use the exact version shown on the run when multiple jobs target a dataset.

The same workflow accepts [this recipe](../../examples/verified-curriculum.json) as the definition of a standard recipe. The original deterministic generator still works. The new generator uses six integer task families with English, Hindi and Hinglish templates. The example produces 20 tasks per skill and language counts of 72, 24 and 24. Largest-remainder allocation controls each marginal independently. It does not guarantee each possible combination. Difficulty controls the magnitude of the operands. It is not a human assessment of difficulty.

Verification checks inverse arithmetic, task text, unique identities, the dataset schema, privacy policy and source rights. Inventory examples also execute and replay stock movements in isolated in-memory SQLite. A bounded correction records a rejected candidate if repair is necessary. A failed check prevents publication under the example recipe. No human preference or factual-quality score is inferred. Reproduction requires the original revision, seed and worker code. Use the immutable export as the authoritative snapshot.

## Feedback and holdouts

Use Evaluations to import evidence for a protected benchmark. Name slices after supported topics or use `arithmetic` for addition and multiplication. A proposal maps supported failing slices to relative weights, discounting very small totals. An approver must review it. The console lists approved proposals with supported topics and positive sample counts. Each linked estimate and launch checks the per-run limit, scope and approved mix. Reusing an approval does not impose a cumulative cap. The organization budget still applies.

Exact payload hashes and normalized prompts protect against direct overlap. Supported patterns also identify operand swaps for commutative operations, translated templates and altered answers. This check cannot rule out arbitrary paraphrases. Never give a generator the held-out examples. Inspect related task families separately before drawing conclusions.

## Train from an authorized download

Use the SHA-256 value in the authenticated version manifest under `data_artifact.sha256`. Do not substitute a locally recomputed checksum. Use an empty, private parent directory and a fresh destination name. For this example the download is `samples.jsonl`.

```sh
read -r -p 'Manifest SHA-256? ' SHA
uv run python -m foundry.training samples.jsonl sft-data --sha256 "$SHA" --kind sft
uv run python -m foundry.training samples.jsonl pairs --sha256 "$SHA" --kind dpo
uv run python -m foundry.training samples.jsonl rewards --sha256 "$SHA" --kind reward
uv run --with pyarrow==26.0.1 python -m foundry.training samples.jsonl parquet-data --sha256 "$SHA" --kind sft --encoding parquet
```

The converter accepts original verified engine envelopes, rechecks the answer and training flag, rejects mixed versions, and writes a manifest with per-shard checksums. Default shard size is 1,000. DPO negatives are deliberately incorrect synthetic answers. The reward export contains ground truth and structured verifier inputs. Use `--kind trajectory` only with an inventory-only plan. Parquet serializes heterogeneous tool steps as JSON strings. Offline copies cannot detect later rights changes. Confirm current authorization and retention before use.

## Model review

Install the optional local engine according to the README. The primary manifest lives under `.local/models`. An operator can place additional trusted ChatML-compatible Apache-2.0 GGUF manifests beside it with names ending in `.manifest.json`. Follow the installed manifest format, use distinct model references and record the real weights path, license, byte count, origin, revision and SHA-256. Only install reviewed weights. The digest check alone cannot validate licensing or a malicious operator file.

Register each connection in Teacher Studio and record consent. Sampling controls include temperature and top-p. An optional critic contributes a separate note and usage evidence. The manifest indicates when both roles share the same weights. Keep critic notes out of training targets. All such outputs remain unreviewed. The local worker serializes requests, reuses weights within one tenant and replaces the child when the tenant or weights change. A changed model or revoked connection can stop a run. There is no hosted model billing or external dispatch.

Run the following after installing the optional model to review a small authorized training export. The command uses the pinned local model and prints row pairs and cosine scores without modifying the source. The model is not calibrated for semantic similarity. Compare thresholds with reviewed labels before using these suggestions. Limit each review to 500 nonempty text prompts of at most 1,024 characters and 20 MiB in total.

```sh
uv run --no-sync python -m foundry.diversity samples.jsonl --sha256 "$SHA" --threshold 0.97
```

## Simulation and measurement

In Simulation Studio select a primitive, choose gravity and bounce and set three frames. The console samples at 4 fps. The API accepts `motion` set to `drop`, `gravity` in metres per second squared, `restitution` from 0 to 0.95 and `randomize` for camera and background variation. Position and velocity use an analytic vertical drop onto a stationary plane. RGB, masks, camera poses and GLB scenes remain aligned. This is a simplified single-object environment.

Run `uv run python scripts/benchmark_generation.py` to fit five trials of a small topic classifier. Each trial uses 360 training and 360 evaluation rows, disjoint operand bands, equal training counts and a second set of phrasings. The multilingual mix and wording change across experiments. The second set informed development, so treat it as a diagnostic. This experiment cannot establish LLM reasoning gains. For release decisions freeze a new independent test set and compare the same model, training budget and seeds on the intended downstream task.

### Wording and answer evaluation

In the generation form, select **Include more word problems and alternate phrasing** or set `curriculum.wording` to `"varied"`. Each skill and language pair cycles through four shuffled phrasings before repeating. Counts within that pair differ by at most one. Omitting the setting keeps `"classic"` and its two original phrasings. The same seed and weights preserve problem identities, difficulty, operands and answers. Keep all versions of a problem in the same split. These are synthetic exercises and large numbers can make story contexts unrealistic.

Run `uv run python scripts/benchmark_transfer.py` for a paired comparison. Both arms use the same 360 multilingual problems per seed, with five seeds and a fixed word-based topic classifier. This differs from the half-English training baseline in the earlier experiment. The check rejects overlapping task identities and exact normalized template reuse. The frozen set has just 18 distinct phrasings, each used three times. It was committed before the new wording and has since been examined during development. Use fresh independent examples for any release claim.

| Topic accuracy | Classic | Varied |
| --- | ---: | ---: |
| Familiar wording | 100.00% | 99.33% |
| Development paraphrases | 44.94% | 54.06% |
| Frozen paraphrases | 56.67% | 54.44% |

The additional templates help on some slices and regress on others. Keep the default for existing workloads. Measure your own target language and task before adopting the option.

After `make local-model`, run `uv run --no-sync python scripts/benchmark_answers.py`. This runs the verified local model on 54 questions with greedy decoding and a 16-token limit. Only canonical integer answers after trimming whitespace receive credit. Invalid formats, extra explanations and empty replies count as failures. The report separates invalid outputs from incorrect numbers. CI logs this diagnostic without requiring a minimum score. It measures the existing model without training or deterministic answer repair. It cannot demonstrate that training on either dataset improves reasoning.

The second pass repeats the same questions with a grammar restricted to canonical unsigned integers of up to 12 digits. The grammar receives no target values. CI fails if constrained decoding emits invalid output. Compare exact scores separately because enforcing a numeric format changes the decoding distribution and can force guesses.

### Stable dataset partitions

Add `--split train`, `--split validation` or `--split test` to any training conversion command. Use a fresh directory for each. The default exports all rows. The same normalized problem identity always maps to the same partition across languages, templates, versions, order and formats. SHA-256 modulo 100 assigns buckets 0–79 to training, 80–89 to validation and 90–99 to testing. Counts are approximate. Empty splits fail explicitly. Every source row is still checked before publication, including rows outside the requested split. Unknown paraphrases and equivalent problems across different task families require separate review.

Run `uv run --with pyarrow==26.0.1 python scripts/check_parquet.py` to exercise all four formats across one-record shards.

## Offline simulation episodes

Run from the repository root after bootstrap. Each command requires a new output path.

```sh
uv run python -m foundry.environments reach arm.jsonl --count 12
uv run python -m foundry.environments vortex fluid.jsonl --count 4
node scripts/browser_episodes.mjs queue.jsonl 8
```

The arm uses two unit links, inverse kinematics and bounded feedback control with independent damped joints. The fluid solver uses a 24 by 24 periodic D2Q9 lattice and records four velocity fields with mass and energy. Neither engine models hardware contact or general industrial flows. Chromium runs an isolated delivery queue with network requests blocked. The action trace includes accessibility snapshots and checks the final state of both records. It covers a single workflow.

For CPU generation across hosts, use the same engine, count, seed and worker count everywhere. Set a different zero-based rank and output path per host. Rank r produces indices r, r + workers and so on. Sort the combined output by seed to reproduce serial order. Each shard allows at most 100 episodes. Use a private filesystem supporting hard links. Retry failed ranks with a fresh path.

```sh
uv run python -m foundry.environments vortex a.jsonl --count 20 --workers 2 --rank 0
uv run python -m foundry.environments vortex b.jsonl --count 20 --workers 2 --rank 1
```

## Paired model trials

The trial tool is separate from the tenant API. It uses only synthetic questions. It never uploads data, starts paid training or provisions a server. Keep commercial dispatch disabled without spending and data-use approval.

```sh
uv run python scripts/model_trials.py prepare baseline --model "$BASE_REVISION" --workers 2
uv run python scripts/model_trials.py prepare candidate --model "$TUNED_REVISION" --workers 2
cmp baseline/training.jsonl candidate/training.jsonl
```

Choose exact returned model IDs rather than floating aliases. Preparation writes message-format SFT examples, OpenAI Batch chat-completion request files and a manifest of checksums. Use only training.jsonl for authorized fine-tuning. The default draws 1,000 candidates before filtering. The same 54 evaluation prompts are held out by problem identity. This small, previously inspected suite is diagnostic. For independent release evidence use a separately governed benchmark, record checkpoint hashes and training budgets, and repeat across seeds.

For a compatible operator-managed GPU server on each worker host, use a dedicated loopback listener serving /v1/chat/completions. The optional FOUNDRY_INFERENCE_TOKEN goes only to that listener. Set the matching port and exact served model name. The worker sends only the built-in synthetic evaluation prompts. It refills available slots immediately. The serving engine must handle token-level continuous batching. Verify server capacity and cost separately.

```sh
uv run python scripts/model_trials.py worker base-0.jsonl --model "$BASE_REVISION" --workers 2 --rank 0 --port 8000 --concurrency 4
uv run python scripts/model_trials.py worker base-1.jsonl --model "$BASE_REVISION" --workers 2 --rank 1 --port 8000 --concurrency 4
uv run python scripts/model_trials.py score --model "$BASE_REVISION" base-0.jsonl base-1.jsonl
```

Repeat with the candidate revision and fresh result paths. Alternatively supply completed commercial Batch output files for the prepared shards to the same score command. Use models supporting temperature zero, max_completion_tokens and chat completions. Results must include usage and exact model revision. Provider errors, unexpected IDs, missing responses and duplicates prevent scoring. Keep outputs private. Numeric scores are exact integer matches broken down by language and skill. An answer benchmark does not establish reliability as a critic.

### Independent test data and completed jobs

For a separate English math test, use the [GSM8K test split and MIT license](https://github.com/openai/grade-school-math/tree/3101c7d5072418e28b9008a6636bde82a006892c). Retain the upstream license when redistributing data. The tool checks the pinned file checksum before processing. No test data ships in the repository.

```sh
curl -fL https://raw.githubusercontent.com/openai/grade-school-math/3101c7d5072418e28b9008a6636bde82a006892c/grade_school_math/data/test.jsonl -o gsm8k-test.jsonl
uv run python scripts/model_trials.py prepare independent --gsm8k gsm8k-test.jsonl --model "$BASE_REVISION" --workers 2
```

Use the same `--gsm8k gsm8k-test.jsonl` flag on both worker and score commands. All 1,319 items use exact signed integer answers. The request files omit reference answers. This 16-token direct-answer protocol is specific to this repo. Avoid comparing it with published scores under other prompting rules. Prior model exposure to public test questions is unknown.

For previously authorized OpenAI Batch jobs, supply a read-only project key through the environment as `OPENAI_API_KEY`. The optional command below only retrieves [batch metadata](https://developers.openai.com/api/reference/resources/batches/methods/retrieve) and [output content](https://developers.openai.com/api/reference/resources/files/methods/content) from the fixed API origin. It does not create jobs or send training examples. Only use batches created from this tool's matching request files. The client rejects partial failures, unexpected job IDs, redirects and oversized outputs. It removes temporary downloads after scoring.

```sh
uv run python scripts/model_trials.py fetch --model "$BASE_REVISION" --gsm8k gsm8k-test.jsonl "$BATCH_A" "$BATCH_B"
```

### Resume and compare model trials

For a long worker run, add `--checkpoint /private/trial-01/rank-0` to the worker command. Choose a private directory unique to the model revision, experiment and rank. Repeat the identical command after an interruption. Confirm the same weights are still served. Each validated result is written once under a hash of the complete request. Restart checks the saved response checksum, question ID, model revision and usage before reusing a result. A corrupted checkpoint stops the run. Inspect it and use a fresh directory if necessary. Never share a directory between concurrent workers.

The final JSONL appears only when the shard completes. Publication requires hard-link support. A crash after a request reaches the server but before its result is saved can cause that request to run again. Checkpoint files contain raw model outputs. Apply the same access controls and retention limits as the final data. Checksums detect accidental changes and cannot authenticate a malicious writer.

Compare baseline and candidate results with the exact served revisions. Add the same `--gsm8k gsm8k-test.jsonl` option for external test data. Input ordering and shard counts may differ.

```sh
uv run python scripts/model_trials.py compare \
  --baseline "$BASE_REVISION" --candidate "$TUNED_REVISION" \
  --before base-0.jsonl base-1.jsonl --after candidate-0.jsonl candidate-1.jsonl
```

The comparison requires complete question coverage once per model. It reports the candidate accuracy change in percentage points, token totals and paired counts by skill and language. Changed questions are identified by a model-independent digest. Gains and regressions can cancel out in the overall mean, so review both. Run separate trials for different seeds and record each checkpoint digest alongside the results.

## Multi-object manipulation

```sh
uv run python -m foundry.environments sort sort.jsonl --count 100 --seed 42
```

Each arm.sort@1 episode contains a seeded layout, three goals and a joint-space trace with the gripper position, held object and all object positions. Two unit links and a vertical axis move one object at a time. Horizontal travel stays at clearance. Object centers must remain at least two radii apart at each sample. Reachability, pickup and placement errors abort the shard. Attachment is idealized. This kinematic model omits forces, friction, link collisions, continuous contact and hardware safety.

## GPU evaluation

Use a dedicated, isolated NVIDIA host with an operator-installed [vLLM server](https://docs.vllm.ai/en/stable/cli/serve/), approved local safetensors with a matching tokenizer and chat template, and a model compatible with the chosen tensor parallel degree. Set FOUNDRY_INFERENCE_TOKEN to a random secret of at least 32 characters in the server and worker environments. Keep other users off the host. Loopback and API tokens alone cannot isolate an untrusted process on the same machine.

```sh
python scripts/gpu_serve.py /models/approved --revision "$BASE_REVISION" --gpus 2 --sequences 32 --tokens 4096
# In a second shell on the same machine
uv run python scripts/model_trials.py worker baseline.jsonl --model "$BASE_REVISION" --rank 0 --concurrency 16 --vllm-metrics
```

The launcher selects tensor parallelism within one host, disables hub downloads and delegates continuous token scheduling and chunked prefill to vLLM. The token budget limits each scheduler iteration. Tune it against available KV cache. Use separate hosts and the worker ranks described above for independent replicas. Record the server version, hardware, model hash and scheduler metrics. Compare the same workload at concurrency 1 and 16 with fresh paths and warm weights. The report shows new completion tokens per wall second and p95 request latency, excluding reused responses from token and latency counts. The optional --vllm-metrics flag samples the [iteration histogram](https://docs.vllm.ai/en/latest/usage/metrics/) at /metrics before and after the run. Use one trial per dedicated server and ensure the model label matches the served name. Scheduled tokens include prefill and decode. They can include unrelated traffic or lag behind completions. They do not establish GPU utilization. A failed final scrape leaves completed outputs intact. Check for the existing file before retrying.

## Managed experiments

The separate scripts/managed_trials.py operator CLI supports [Together](https://docs.together.ai/) chat evaluation on the 54 built-in synthetic questions and one-epoch supervised LoRA training on an existing approved provider file. There is no upload command. Keep tenant data and secrets out of these runs. Confirm the provider account, exact model availability, license, training rights, file contents and rates before authorizing any transfer. Do not put provider credentials into the web app or tenant workers.

These commands only print plans and their SHA-256 digests. Rates are USD per million input and output tokens respectively. A dollar is 1,000,000 microdollars.

```sh
uv run python scripts/managed_trials.py infer --model "$BASE_REVISION" --budget-microusd "$LIMIT" --rates "$INPUT_RATE" "$OUTPUT_RATE"
uv run python scripts/managed_trials.py train --model "$BASE_REVISION" --budget-microusd "$LIMIT" --file-id "$APPROVED_FILE_ID"
```

After separate spending and data approval, use a restricted TOGETHER_API_KEY, set FOUNDRY_ALLOW_TOGETHER=true in the operator environment and repeat the exact command with `--approve "$REVIEWED_DIGEST" --ledger /private/trials`. Use one persistent directory with mode 0700 and hard-link support. Keep the ledger private and outside the checkout. An identical digest is single-use in that directory. The digest binds the operation and budget. Account permissions and approval enforcement belong to the operator. Changing the ledger, account or plan defeats local duplicate protection.

Training pins seed 42, learning rate 0.00001, gradient norm 1, zero warmup and zero weight decay. The training quote must be available, permitted and within budget. Inference reserves one token per UTF-8 byte plus 256 template tokens and 16 output tokens per request. Each response records actual token usage priced at the approved rates, rounded up per request. An unexpected overrun stops subsequent requests. These reservations are estimates per plan. Apply independent provider-side limits before use. No automated retries occur. On interruption keep the reservation, check the provider account and reconcile outstanding charges before authorizing further work.

```sh
uv run python scripts/managed_trials.py status "/private/trials/$TRAIN_DIGEST"
uv run python scripts/managed_trials.py reconcile "/private/trials/$TRAIN_DIGEST" --job-id "$JOB_ID" --invoice-microusd "$FINAL_INVOICE_AMOUNT"
```

Status shows the raw provider price field. Use the final invoice in microdollars for the one-time offline reconciliation. A positive variance exits nonzero after recording the amount. Compare completed inference results.jsonl files with the earlier compare command. The paired 95% percentile interval resamples 2,000 times using whole problem groups so translations stay together. It describes test-set sampling uncertainty for those checkpoints. Repeat training separately to assess seed variation.

## Independent operation recognition

```sh
curl -fL https://raw.githubusercontent.com/arkilpatel/SVAMP/78e727689e1c1bebfc4be39c446898e8e10b0518/SVAMP.json -o /tmp/SVAMP.json
uv run python scripts/benchmark_svamp.py /tmp/SVAMP.json
```

The [SVAMP snapshot](https://github.com/arkilpatel/SVAMP/tree/78e727689e1c1bebfc4be39c446898e8e10b0518) is checksum-pinned. Keep its MIT license with any redistributed data. The script selects 617 single-operation integer problems from 1,000, covering addition, multiplication and subtraction. It maps subtraction to inventory. The existing word-frequency classifier sees only the English question and context. Gold equations define evaluation labels and exclude matching operand pairs from both curricula. Five fixed seeds compare equal sets of generated tasks. Balanced accuracy averages recall across the three operations. Inspect both raw and balanced accuracy against the majority baseline. This diagnostic cannot measure LLM reasoning, fine-tuning benefit or the full SVAMP benchmark.

## Student practice

Start with a [verified baseline or authorized teacher](distillation.md). For a balanced training supplement, run this from the repository root in a bootstrapped environment.

```bash
uv run python scripts/student_loop.py supplement extra-data --count 10000 --seed 42 --per-group 10
```

This reproduces the source used for Quassar Math v1 and excludes its identities across all splits. For a different verified export, replace `--count 10000` with `--source source.jsonl --sha256 SHA256` using the digest from the app. Keep the same source arguments for every step. Use fresh output directories. The supplement accepts 1–13 problems per group across 6 skills, 3 languages and 4 levels. At 10 per group, train.jsonl contains 720 new problems. Each additional file contains a translation of the same problems in matching line order. Append the chosen files only to training. Keep the original validation and test files unchanged.

### Evaluate a student

```bash
uv run python scripts/student_loop.py prepare validation-job --model STUDENT_REVISION --count 10000 --seed 42
uv run python scripts/student_loop.py score validation-results --model STUDENT_REVISION --count 10000 --seed 42 --responses completed.jsonl
```

Use the exact served model revision in both commands. Between commands, run validation-job/requests.jsonl on your approved OpenAI-compatible infrastructure. Both commands are offline. No credentials, uploads or paid calls are needed for preparation or scoring. Requests use rewritten validation prompts without targets. Never use a final test set to tune practice. A training-only supplement has no validation prompts. Evaluate against the original source.

Supply one or more batch result files with custom_id, response.status_code 200, response.body.model, one assistant choice and token usage. Missing, repeated, mismatched and failed requests invalidate the run. Incomplete answers and invalid equations score zero. Preserve report.json with the run evidence. It records request identity, aggregate usage and group counts. Keep raw response files private.

### Review before generation

1. In Evaluations select the training version and a separate protected development benchmark corresponding to the run. Record the model revision, external evidence reference and limitations. Imported results are operator attestations. The console cannot independently prove their origin or check that the registered benchmark matches the external job.
2. Select **Balanced across groups** or **Focus on errors**, paste groups.txt and import. Each line has a skill/language/level followed by correct and total counts. For example, `algebra/hi/advanced 4 10`. The existing single-slice flow remains available.
3. Save a proposal with a sample limit and internal budget. Review its exact group counts before approval. Balanced practice gives equal weight to each observed group. Error weighting uses the number of misses divided by the group size plus ten, rounded to thousandths with a minimum positive weight for each failing group. The total cannot exceed twice the errors, the sample cap or the affordable count. A perfect score produces no practice.
4. In Verified generation choose a writable training dataset and the approved curriculum. Review the estimate and start manually. Approval applies per run. The worker excludes indexed identities from the evaluated version, reserves diagnostic operands and publishes only when all approved counts match. Reuse the same source and seed to reproduce a run. Repeated runs can overlap each other, so deduplicate before combining.
5. Compare student revisions on the same untouched final benchmark. Hold the training budget, seed and all other inputs fixed. Keep a balanced control arm. Do not infer gains from acceptance rates.

For API clients, POST /v1/evaluations with disjoint exhaustive slices named `practice/algebra/hi/advanced` or `practice-balanced/algebra/hi/advanced`. Use one prefix per evaluation. POST /v1/feedback, review proposal.practice_counts, then POST /v1/feedback/{id}/decision. Use the approved feedback_id, suggested_sample_count, topic_weights, language_weights and difficulty_weights as the generate node's feedback_id, count and curriculum topics, languages and difficulty. Set wording to varied and engine to verified.text@1. Estimate the saved recipe before starting a run. The published manifest records quality.curriculum.practice_counts.

Run `uv run python scripts/benchmark_practice.py` to reproduce a five-seed topic recognition diagnostic. Each arm adds 216 examples to the same baseline per seed. The frozen set contains 54 prompts for 18 problems in three languages. The score measures a small classifier's ability to recognize the operation. The diagnostic cannot establish a reasoning gain, generalization to real questions or superiority of either allocation method.
