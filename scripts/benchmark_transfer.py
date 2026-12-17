"""Paired wording ablation. Model input contains the question alone."""

import json
from statistics import mean

from benchmark_answers import LANGUAGES, cases
from benchmark_generation import fit, paraphrase
from foundry.curriculum import Curriculum, generate, metrics
from foundry.identity import normalize, prompt_key
from foundry.verification import Task


def experiment(seed):
    languages = dict.fromkeys(LANGUAGES, 1)
    held = generate(Curriculum(languages=languages, difficulty={"advanced": 1}), 360, seed + 10000)
    frozen = list(cases())
    outcomes = {}
    baseline = None
    for style in ("classic", "varied"):
        train = generate(
            Curriculum(languages=languages, difficulty={"intermediate": 1}, wording=style), 360, seed
        )
        keys = [prompt_key(row) for row in train]
        if baseline is None:
            baseline = keys
        if keys != baseline or metrics(train)["verified"] != len(train):
            raise ValueError("Training problems changed or failed verification")
        identities = {Task(r["tags"][0], *r["operands"]).identity() for r in train}
        excluded = {task.identity() for _, task, _ in frozen}
        excluded.update(Task(r["tags"][0], *r["operands"]).identity() for r in held)
        if identities & excluded:
            raise ValueError("Training problems overlap the evaluation")
        predict = fit(train)
        outcomes[style] = {
            "classic_test": mean(predict({"prompt": r["prompt"]}) == r["tags"][0] for r in held),
            "development": mean(predict(paraphrase(r)) == r["tags"][0] for r in held),
            "frozen": mean(predict({"prompt": p}) == task.topic for _, task, p in frozen),
            **{
                lang: mean(
                    predict({"prompt": p}) == task.topic for language, task, p in frozen if language == lang
                )
                for lang in LANGUAGES
            },
        }
    return outcomes


def check_templates():
    from benchmark_answers import QUESTIONS
    from benchmark_generation import PROBES
    from foundry.curriculum import BANKS
    from foundry.practice_templates import PRACTICE_BANKS

    templates = {
        normalize(p) for bank in (*BANKS, *PRACTICE_BANKS.values()) for group in bank.values() for p in group
    }
    for suite in (PROBES, QUESTIONS):
        if any(normalize(p) in templates for group in suite.values() for p in group):
            raise ValueError("Evaluation template in training bank")


if __name__ == "__main__":
    check_templates()
    runs = [experiment(seed) for seed in (17, 42, 91, 130, 201)]
    for style, columns in runs[0].items():
        print(
            "Topic accuracy",
            style,
            json.dumps({k: round(mean(run[style][k] for run in runs), 5) for k in columns}),
        )
