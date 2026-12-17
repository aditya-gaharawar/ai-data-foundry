# Quassar research loop

This offline operator workflow closes one arithmetic research cycle: diagnose a pinned baseline, propose training quotas for observed errors, approve and verify fresh practice, compare two model revisions on the same independently authored holdout, and review whether another round is warranted. It supports English, Hindi and Hinglish and the six existing arithmetic skills. It scores grounded equations, not hidden reasoning. Models, fine-tuning jobs, and requests to providers are not launched by this command.

## Freeze the campaign

Create a private campaign outside the checkout and author a separate holdout per scheduled round independently of training. Freeze all rounds before running. Keep prompts, responses, artifacts and model manifests private. Each holdout JSONL row contains `topic`, `language`, `difficulty`, `operands` (include the right-hand constant for algebra), and the manually authored `prompt`. A minimal example is:

```json
{"topic":"addition","language":"en","difficulty":"advanced","operands":[955001,330221],"prompt":"Two deliveries contain 955001 and 330221 components. How many components arrived?"}
```

An operator must check each prompt matches the labeled operation and operands; the parser does not infer an arbitrary prompt's ground truth. Avoid known prompt templates in the independent evaluation, cover important slices with enough distinct questions, and keep holdouts away from both training and tuning. Each holdout is checksummed. The generator excludes all frozen holdout task identities, previous training identities, the synthetic base pool and the built-in diagnostic. It rejects reused holdout identities, not every possible paraphrase overlap. The one-row example is for understanding the schema, not evidence of generalization.

Campaign JSON:

```json
{
  "protocol": "quassar-research@1",
  "base": {"count": 3000, "seed": 42},
  "budget": {"rows": 400, "rows_per_round": 200, "evaluation_tokens": 250000},
  "rounds": [
    {
      "baseline": {"id": "served-baseline-revision", "weights_sha256": "<actual sha256>"},
      "candidate": {"id": "reserved-candidate-revision"},
      "holdout": "holdout-1.jsonl",
      "holdout_sha256": "<actual sha256>"
    }
  ]
}
```

Pin the initial baseline weights and reserve served IDs for the candidate in each round. Pass the actual candidate weight digest at comparison time with `--candidate-weights` unless already pinned in the campaign. Set each next baseline ID to the previous candidate's ID; its weights come from the approved previous receipt. A model digest is an operator attestation. Imported responses must match the configured served ID but do not prove the identity of loaded weights.

## Execute and review

After bootstrap, with your own private file paths:

```bash
uv run python scripts/research_loop.py prepare campaign.json requests-round1
uv run python scripts/research_loop.py plan campaign.json plan.json --diagnosis diagnosis-results.jsonl
uv run python scripts/research_loop.py generate campaign.json practice-round1 \
  --diagnosis diagnosis-results.jsonl --approve "$REVIEWED_PLAN_SHA"
uv run python scripts/research_loop.py compare campaign.json round1.json \
  --diagnosis diagnosis-results.jsonl --pack practice-round1 \
  --baseline baseline-results.jsonl --candidate candidate-results.jsonl \
  --candidate-weights "$CANDIDATE_WEIGHTS_SHA"
```

1. `prepare` emits three answer-free OpenAI-compatible request sets. Run the **diagnosis** set on the baseline using an independently authorized runner or export. Do not use the comparison request sets for diagnosis or training. Import Batch-style JSONL envelopes with exact request IDs, model revision and token usage. Incomplete, duplicate or inconsistent results are rejected.
2. `plan` scores baseline answers with the existing equation verifier and allocates a bounded quota to weak skill/language/difficulty combinations. An operator reviews the plan and passes its printed SHA-256 to `generate`. The approved dataset is training-only, includes a manifest and audit rows, and checks each new example against the approved quotas and prior exclusions.
3. The operator trains the candidate in a separate approved environment, keeping the base checkpoint, training budget, data recipe, seed and configuration recorded. This CLI does not train or verify the training job. For causal evidence, train a matched-budget balanced control and evaluate it beside the adaptive arm. A before/after result alone does not isolate the data recipe.
4. `compare` evaluates baseline and candidate on identical holdout prompts and reports gains, regressions and slice counts. It recommends review for a next round only with net gains, no slice regression, a remaining round and available budgets. This is a decision rule, not statistical significance. It never promotes models automatically. When reviewing a campaign, include uncertainty across distinct problem templates and a final untouched release benchmark.

For round 2, add `--round 2 --prior round1.json "$REVIEWED_RESULT_SHA"` to each command, using the hash printed by `compare`; for later rounds pass every approved result in order. The campaign and receipt chain must match exactly. Generation caps newly produced identities across rounds. Evaluation-token accounting applies to **imported** runs and is not a provider-side billing cap. Before dispatching any job, set real limits in the authorized runner and provider account; do not treat offline checks as payment authorization. File hashes and the receipt chain are integrity checks, not signatures or access control. Run from a private directory controlled by the reviewer.
