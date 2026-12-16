"""Deterministic, quota-balanced generation for verifiable text tasks."""

import random
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .trajectories import execute, replay
from .verification import Language, Task, Topic, assess

Weight = Annotated[int, Field(strict=True, ge=1, le=10000)]
Level = Literal["foundation", "intermediate", "advanced", "expert"]


class Curriculum(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topics: dict[Topic, Weight] = Field(
        default_factory=lambda: {
            "addition": 1,
            "multiplication": 1,
            "algebra": 1,
            "geometry": 1,
            "motion": 1,
            "inventory": 1,
        },
        min_length=1,
    )
    languages: dict[Language, Weight] = Field(default_factory=lambda: {"en": 1}, min_length=1)
    difficulty: dict[Level, Weight] = Field(
        default_factory=lambda: {"foundation": 2, "intermediate": 3, "advanced": 2, "expert": 1}, min_length=1
    )


def allocate(weights, count, rng):
    total = sum(weights.values())
    counts = {key: weight * count // total for key, weight in weights.items()}
    order = sorted(weights, key=lambda k: (-(weights[k] * count % total), k))
    for key in order[: count - sum(counts.values())]:
        counts[key] += 1
    labels = [key for key in sorted(counts) for _ in range(counts[key])]
    rng.shuffle(labels)
    return labels


TEMPLATES = {
    "addition": ("What is {a} + {b}?", "{a} और {b} का योग कितना है?", "{a} aur {b} ka sum kya hai?"),
    "multiplication": ("Calculate {a} × {b}.", "{a} और {b} का गुणनफल क्या है?", "{a} ko {b} se multiply karo."),
    "geometry": (
        "A rectangle is {a} cm by {b} cm. Find its area in square cm.",
        "एक आयत की लंबाई {a} सेमी और चौड़ाई {b} सेमी है। क्षेत्रफल वर्ग सेमी में निकालें।",
        "Rectangle ki length {a} cm aur width {b} cm hai. Area square cm mein batao.",
    ),
    "algebra": (
        "Solve {a}x + {b} = {c} for x.",
        "{a}x + {b} = {c} में x का मान निकालें।",
        "{a}x + {b} = {c} mein x ki value batao.",
    ),
    "motion": (
        "At a constant speed of {a} m/s for {b} s, how many metres are travelled?",
        "{a} मीटर प्रति सेकंड की स्थिर चाल से {b} सेकंड में कितने मीटर तय होंगे?",
        "{a} m/s ki constant speed se {b} seconds mein kitne metres chale?",
    ),
    "inventory": (
        "A store stocks {a} units and ships {b}. How many units remain?",
        "दुकान में {a} इकाइयाँ थीं और {b} भेज दी गईं। कितनी बचीं?",
        "Store mein {a} units the, {b} bhej diye. Kitne bache?",
    ),
}


def render(task, language):
    a, b = task.a, task.b
    return TEMPLATES[task.topic][("en", "hi", "hinglish").index(language)].format(a=a, b=b, c=task.constant)


def solve(task):
    a, b = task.a, task.b
    if task.topic == "algebra":
        return (task.constant - b) // a
    if task.topic == "inventory":
        return a - b
    if task.topic == "addition":
        return a + b
    return a * b


def generate(plan: Curriculum, count: int, seed: int):
    rng = random.Random(seed)
    topics = allocate(plan.topics, count, rng)
    languages = allocate(plan.languages, count, rng)
    levels = allocate(plan.difficulty, count, rng)
    seen = set()
    samples = []
    for topic, language, level in zip(topics, languages, levels, strict=True):
        low, high = {
            "foundation": (1, 200),
            "intermediate": (201, 999),
            "advanced": (1000, 4999),
            "expert": (5000, 9999),
        }[level]
        for _ in range(64):
            a, b = rng.randint(low, high), rng.randint(low, high)
            if topic == "inventory":
                a, b = max(a, b), min(a, b)
            rhs = a * rng.randint(low, high) + b if topic == "algebra" else None
            task = Task(topic, a, b, rhs)
            if task.identity() not in seen:
                break
        else:
            raise ValueError("Unique task budget exhausted")
        seen.add(task.identity())
        response, evidence = assess(task, str(solve(task)))
        samples.append(
            {
                "prompt": render(task, language),
                "response": response,
                "tags": [topic, language, level],
                "operands": [a, b, rhs] if rhs is not None else [a, b],
                "verification": evidence,
            }
        )
        if task.topic == "inventory":
            samples[-1]["trajectory"] = execute(task)
    return samples


def metrics(samples):
    result = {"verified": 0, "repairs": 0}
    unique = set()
    for i, key in enumerate(("topics", "languages", "difficulty")):
        result[key] = dict(Counter(row["tags"][i] for row in samples))
    for row in samples:
        topic, language, _ = row["tags"]
        task = Task(topic, *row["operands"])
        unique.add(task.identity())
        if (
            render(task, language) == row["prompt"]
            and task.accepts(row["response"])
            and (topic != "inventory" or replay(task, row.get("trajectory")))
        ):
            result["verified"] += 1
        result["repairs"] += row["verification"]["repairs"]
    result["unique_problems"] = len(unique)
    result["verification_rate"] = result["verified"] / max(1, len(samples))
    return result


def recommend(slices):
    """Only allow aggregate counts and known skill names to influence weights."""
    weights = {}
    for item in slices:
        topic = item["name"].strip().casefold()
        failed = item["total"] - item["correct"]
        if failed <= 0:
            continue
        names = ("addition", "multiplication") if topic == "arithmetic" else (topic,)
        for name in names:
            if name in TEMPLATES:
                # Discount tiny slices using ten prior successful observations.
                weight = max(1, round(1000 * failed / (item["total"] + 10)))
                weights[name] = max(weights.get(name, 0), weight)
    return weights
