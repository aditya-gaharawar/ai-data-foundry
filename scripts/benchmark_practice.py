"""Offline topic-recognition experiment. No student answers or LLM quality are measured."""

import json
from statistics import mean

from benchmark_answers import cases
from benchmark_generation import fit
from benchmark_transfer import check_templates
from foundry.distillation import select, synthetic
from foundry.identity import prompt_key
from foundry.practice import BALANCED, PREFIX, practice_plan, practice_rows
from student_loop import counts, question


def experiment(seed):
    frozen = list(cases())
    examples, _ = select(synthetic(3000, seed), {task.identity() for _, task, _ in frozen})
    base = [{"prompt": item.prompt, "tags": [item.task.topic]} for item in examples if item.split == "train"]
    validation = [item for item in examples if item.split == "validation"]
    predict = fit(base)
    results = counts((item, predict({"prompt": question(item)}) == item.task.topic) for item in validation)
    proposal = practice_plan(results, sum(r["correct"] for r in results), len(validation), 216)
    n = proposal["suggested_sample_count"]
    if not n:
        raise ValueError("No observed errors for this experiment")
    excluded = {e.key for e in examples}
    adaptive = practice_rows(proposal["practice_counts"], seed + 1, excluded)
    uniform = [{**row, "name": row["name"].replace(PREFIX, BALANCED, 1)} for row in results]
    equal_plan = practice_plan(uniform, sum(r["correct"] for r in results), len(validation), 216)
    balanced = practice_rows(equal_plan["practice_counts"], seed + 1, excluded)
    if len(balanced) != len(adaptive) or any(prompt_key(row) in excluded for row in balanced + adaptive):
        raise ValueError("Unmatched sample budgets or overlapping identities")

    def accuracy(extra):
        classifier = fit(base + extra)
        return mean(classifier({"prompt": prompt}) == task.topic for _, task, prompt in frozen)

    return {
        "seed": seed,
        "training": len(base),
        "extra": n,
        "original": accuracy([]),
        "balanced": accuracy(balanced),
        "adaptive": accuracy(adaptive),
    }


if __name__ == "__main__":
    check_templates()
    runs = [experiment(seed) for seed in (17, 42, 91, 130, 201)]
    print(
        json.dumps(
            {
                "runs": runs,
                "mean_accuracy": {
                    name: mean(x[name] for x in runs) for name in ("original", "balanced", "adaptive")
                },
            },
            indent=2,
        )
    )
