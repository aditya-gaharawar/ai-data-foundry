"""Independent three-class operation recognition on pinned SVAMP questions."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from statistics import mean

from benchmark_generation import fit
from foundry.curriculum import Curriculum, generate
from foundry.identity import normalize

SHA256 = "5be77703a6d891ae476d7c082787ad361392aa02453b132516cdd5f4e7934e3e"
LABELS = {"+": "addition", "-": "inventory", "*": "multiplication"}
SEEDS = (17, 42, 91, 130, 201)


def examples(rows):
    for item in rows:
        match = re.fullmatch(r"\( (\d+)\.0 ([-+*]) (\d+)\.0 \)", item["Equation"])
        if match:
            a, op, b = match.groups()
            prompt = (item["Body"] + " " + item["Question"]).strip()
            yield prompt, LABELS[op], sorted((int(a), int(b)))


def measure(test, seed):
    pairs = {tuple(pair) for _, _, pair in test}
    prompts = {normalize(prompt) for prompt, _, _ in test}
    results = {}
    identities = None
    for style in ("classic", "varied"):
        curriculum = Curriculum(topics=dict.fromkeys(LABELS.values(), 1), wording=style)
        train = [
            row
            for row in generate(curriculum, 1000, seed)
            if tuple(sorted(row["operands"])) not in pairs and normalize(row["prompt"]) not in prompts
        ]
        keys = [(r["tags"][0], r["operands"]) for r in train]
        if identities is not None and identities != keys:
            raise ValueError("Unmatched training tasks")
        identities = keys
        predict = fit(train)
        by_topic = {label: [] for label in LABELS.values()}
        for prompt, label, _ in test:
            by_topic[label].append(predict({"prompt": prompt}) == label)
        results[style] = {
            "accuracy": mean(hit for group in by_topic.values() for hit in group),
            "balanced_accuracy": mean(mean(group) for group in by_topic.values()),
            "recall": {k: mean(v) for k, v in by_topic.items()},
        }
    return {"seed": seed, "train_size": len(identities), **results}


def benchmark(path):
    with path.open("rb") as stream:
        data = stream.read(339971)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Unexpected SVAMP revision")
    test = list(examples(json.loads(data)))
    counts = Counter(label for _, label, _ in test)
    runs = [measure(test, seed) for seed in SEEDS]
    return {
        "sha256": SHA256,
        "test_size": len(test),
        "support": counts,
        "majority_accuracy": max(counts.values()) / len(test),
        "runs": runs,
        "means": {
            style: {
                metric: mean(run[style][metric] for run in runs)
                for metric in ("accuracy", "balanced_accuracy")
            }
            for style in ("classic", "varied")
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(json.dumps(benchmark(parser.parse_args().path), indent=2))
