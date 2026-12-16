"""Measure task recognition, never answer quality, using equal-size training sets."""

import json
import math
import re
import statistics
from collections import Counter, defaultdict

from foundry.curriculum import Curriculum, generate, metrics
from foundry.identity import prompt_key


def tokens(row):
    return re.sub(r"\d+", "#", row["prompt"].casefold()).split()


def fit(rows):
    frequencies = defaultdict(Counter)
    counts = Counter()
    words = set()
    for row in rows:
        label = row["tags"][0]
        counts[label] += 1
        frequencies[label].update(tokens(row))
        words.update(tokens(row))
    totals = {label: sum(freq.values()) + len(words) + 1 for label, freq in frequencies.items()}

    def predict(row):
        parts = tokens(row)

        def score(label):
            return math.log(counts[label]) + sum(
                math.log((frequencies[label][w] + 1) / totals[label]) for w in parts
            )

        return max(sorted(counts), key=score)

    return predict


def evaluate(training, held):
    identities = {prompt_key(x) for x in training}
    if any(prompt_key(x) in identities for x in held):
        raise ValueError("Training and test problems overlap")
    predict = fit(training)
    by_language = defaultdict(list)
    for item in held:
        by_language[item["tags"][1]].append(int(predict(item) == item["tags"][0]))
    return {
        "train": len(training),
        "test": len(held),
        "unique_tasks": len(identities),
        "accuracy": sum(map(sum, by_language.values())) / len(held),
        "languages": {lang: statistics.mean(hits) for lang, hits in by_language.items()},
    }


def experiment(seed):
    def dataset(n, offset, weights, level="intermediate"):
        return generate(Curriculum(languages=weights, difficulty={level: 1}), n, seed + offset)

    uniform = {"en": 1, "hi": 1, "hinglish": 1}
    held = dataset(360, 10000, uniform, "advanced")
    base = dataset(180, 0, {"en": 1})
    english = dataset(180, 1, {"en": 1})
    skewed = dataset(180, 2, {"en": 96, "hi": 3, "hinglish": 1})
    balanced = dataset(180, 3, uniform)
    if metrics(balanced)["verified"] != len(balanced):
        raise ValueError("Invalid curriculum")
    return {
        name: evaluate(base + extra, held)
        for name, extra in [("english", english), ("skewed", skewed), ("balanced", balanced)]
    }


if __name__ == "__main__":
    runs = [experiment(seed) for seed in (17, 42, 91, 130, 201)]
    print(
        json.dumps(
            {
                "task": "Multinomial naive Bayes topic classification on shared templates and disjoint operands",
                "runs": runs,
                "mean_accuracy": {k: statistics.mean(x[k]["accuracy"] for x in runs) for k in runs[0]},
            },
            indent=2,
        )
    )
