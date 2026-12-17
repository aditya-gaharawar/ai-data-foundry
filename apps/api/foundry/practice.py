"""Bounded joint quotas for approved practice. Only aggregate error counts enter planning."""

import random
from collections import Counter
from typing import get_args

from .curriculum import Curriculum, Level, allocate, generate, render
from .identity import task_key
from .practice_templates import PRACTICE_BANKS
from .verification import Language, Task, Topic

PREFIX = "practice/"
BALANCED = "practice-balanced/"
DIMENSIONS = (get_args(Topic), get_args(Language), get_args(Level))


def parse_cell(cell):
    parts = cell.split("/")
    if len(parts) != 3 or any(label not in allowed for label, allowed in zip(parts, DIMENSIONS, strict=True)):
        raise ValueError("Expected a supported skill/language/difficulty combination")
    return parts


def practice_plan(slices, correct, total, limit):
    if not any(item["name"].startswith((PREFIX, BALANCED)) for item in slices):
        return {}
    prefix = BALANCED if slices[0]["name"].startswith(BALANCED) else PREFIX
    if not 0 <= limit <= 1000:
        raise ValueError("Invalid practice budget")
    weights = {}
    seen = set()
    for item in slices:
        name = item["name"]
        if not name.startswith(prefix) or name in seen:
            raise ValueError("Practice groups must be unique and cannot mix with other slices")
        seen.add(name)
        cell = name.removeprefix(prefix)
        parse_cell(cell)
        hits, n = item["correct"], item["total"]
        if type(n) is not int or type(hits) is not int or not 0 <= hits <= n or not 1 <= n <= 100_000_000:
            raise ValueError("Invalid practice counts")
        if prefix == BALANCED:
            weights[cell] = 1
        elif hits < n:
            # Retain the ten-success prior used by the existing single-topic recommendation.
            weights[cell] = max(1, round(1000 * (n - hits) / (n + 10)))
    if sum(x["correct"] for x in slices) != correct or sum(x["total"] for x in slices) != total:
        raise ValueError("Practice groups must sum to the overall result")
    count = min(limit, 2 * (total - correct))
    quotas = Counter(allocate(weights, count, random.Random(0))) if count else Counter()
    marginals = [Counter() for _ in DIMENSIONS]
    for cell, n in quotas.items():
        for axis, key in zip(marginals, parse_cell(cell), strict=True):
            axis[key] += n
    return {
        "practice_counts": dict(sorted(quotas.items())),
        "practice_strategy": "balanced" if prefix == BALANCED else "error-weighted",
        "topic_weights": dict(marginals[0]),
        "language_weights": dict(marginals[1]),
        "difficulty_weights": dict(marginals[2]),
        "suggested_sample_count": count,
    }


def matches(plan, count, proposal):
    if "practice_counts" not in proposal:
        return True
    return (
        plan.wording == "varied"
        and plan.languages == proposal["language_weights"]
        and plan.difficulty == proposal["difficulty_weights"]
        and count == proposal["suggested_sample_count"] == sum(proposal["practice_counts"].values())
    )


def practice_rows(quotas, seed, excluded=()):
    """Generate fresh training identities only. Preserve the approved intersections exactly."""
    if not quotas or any(type(n) is not int or n < 1 for n in quotas.values()) or sum(quotas.values()) > 1000:
        raise ValueError("Expected 1 to 1000 practice tasks")
    seen = set(excluded)
    samples = []
    for cell, count in sorted(quotas.items()):
        topic, lang, level = parse_cell(cell)
        rng = random.Random(f"practice-v1/{seed}/{cell}")
        plan = Curriculum(topics={topic: 1}, languages={lang: 1}, difficulty={level: 1})
        accepted = 0
        variants = list(PRACTICE_BANKS)
        rng.shuffle(variants)
        for _ in range(8):
            for row in generate(plan, 2 * (count - accepted) + 4, rng.getrandbits(31)):
                task = Task(topic, *row["operands"])
                key = task_key(task)
                # Reserve the entire operand pairs used in the frozen multilingual diagnostic.
                if (
                    key in seen
                    or int(key, 16) % 100 >= 80
                    or tuple(sorted((task.a, task.b))) in {(3, 7), (5, 9), (2, 6)}
                ):
                    continue
                seen.add(key)
                variant = variants[accepted % len(variants)]
                row.update(variant=variant, prompt=render(task, lang, variant))
                samples.append(row)
                accepted += 1
                if accepted == count:
                    break
            if accepted == count:
                break
        else:
            raise ValueError("Practice generation exhausted its candidate budget")
    random.Random(seed).shuffle(samples)
    return samples
