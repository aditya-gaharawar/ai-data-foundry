"""Deterministic, quota-balanced generation for verifiable text tasks."""

import random
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .practice_templates import PRACTICE_BANKS
from .trajectories import execute, replay
from .verification import Language, Task, Topic, assess

Weight = Annotated[int, Field(strict=True, ge=1, le=10000)]
Level = Literal["foundation", "intermediate", "advanced", "expert"]


class Curriculum(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wording: Literal["classic", "varied"] = "classic"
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


VARIANTS = {
    "addition": (
        "Combine {a} marbles with {b} more. How many altogether?",
        "{a} कंचों में {b} और जोड़ें। कुल कितने हुए?",
        "{a} marbles aur {b} aur milao. Total kitne hue?",
    ),
    "multiplication": (
        "There are {a} trays of {b} cups each. How many cups?",
        "{a} थालियों में प्रत्येक में {b} कप हैं। कुल कितने कप हैं?",
        "{a} trays hain, har tray mein {b} cups. Total cups batao.",
    ),
    "geometry": (
        "A {a} m by {b} m rectangular field needs turf. How many square metres?",
        "आयताकार खेत {a} मीटर लंबा और {b} मीटर चौड़ा है। कितने वर्ग मीटर घास चाहिए?",
        "{a} m lamba aur {b} m chauda rectangular field hai. Kitne square metres grass lagegi?",
    ),
    "algebra": (
        "Find the missing value in {a} times x plus {b} = {c}.",
        "{a} गुना x में {b} जोड़ने से {c} मिलता है। x क्या है?",
        "x ko {a} se multiply karke {b} add kiya to {c} mila. x kya hai?",
    ),
    "motion": (
        "A cart rolls for {b} seconds at {a} metres per second. Give the distance in metres.",
        "गाड़ी {b} सेकंड तक {a} मीटर प्रति सेकंड की चाल से चली। दूरी मीटर में बताइए।",
        "Gaadi {b} second tak {a} metre per second chali. Distance metres mein kitna hai?",
    ),
    "inventory": (
        "A shelf holds {a} books. Remove {b} books. Count the books left.",
        "शेल्फ पर {a} किताबें हैं। {b} निकालने पर कितनी किताबें रहेंगी?",
        "Shelf par {a} books hain. {b} hataane ke baad kitni rahengi?",
    ),
}


DIRECT = {
    "addition": (
        "Compute the sum of {b} and {a}.",
        "{b} तथा {a} को जोड़कर उत्तर दें।",
        "{b} aur {a} ko add karo.",
    ),
    "multiplication": ("Multiply {b} by {a}.", "{b} का {a} गुना निकालें।", "{b} aur {a} ka product nikaalo."),
    "geometry": (
        "What is the area in cm² of a rectangle with sides {b} cm and {a} cm?",
        "{b} सेमी चौड़े और {a} सेमी लंबे आयत का क्षेत्रफल वर्ग सेमी में क्या होगा?",
        "{b} cm wide aur {a} cm long rectangle ka area square cm mein nikaalo.",
    ),
    "motion": (
        "Compute the distance in metres for {b} s at {a} m/s.",
        "{b} सेकंड के लिए गति {a} मीटर प्रति सेकंड है। दूरी कितने मीटर है?",
        "{b} s tak speed {a} m/s hai. Distance metre mein batao.",
    ),
    "algebra": (
        "Which x satisfies {c} = {b} + {a}x?",
        "{c} = {b} + {a}x को हल करें। x कितना है?",
        "{c} = {b} + {a}x ko solve karo. x kitna hai?",
    ),
    "inventory": ("Subtract {b} from {a}.", "{a} में से {b} घटाएँ।", "{a} mein se {b} minus karo."),
}
STORIES = {
    "addition": (
        "A class has {a} students. After {b} newcomers join, what is the new total?",
        "कक्षा में {a} विद्यार्थी थे। {b} नए आए। अब कुल कितने विद्यार्थी हैं?",
        "Class mein {a} students the. {b} naye aaye. Ab total kitne hue?",
    ),
    "multiplication": (
        "One carton contains {b} tiles. How many tiles are in {a} identical cartons?",
        "एक डिब्बे में {b} टाइलें हैं। ऐसे {a} डिब्बों में कुल कितनी टाइलें होंगी?",
        "Ek box mein {b} tiles hain. Aise {a} boxes mein total kitni tiles hongi?",
    ),
    "geometry": (
        "A rectangular poster is {a} cm tall and {b} cm wide. How many square centimetres does it cover?",
        "आयताकार पोस्टर की ऊँचाई {a} सेमी और चौड़ाई {b} सेमी है। यह कितने वर्ग सेमी ढकता है?",
        "Rectangular poster {a} cm uncha aur {b} cm chauda hai. Kitne square cm cover karega?",
    ),
    "motion": (
        "A train moves {a} metres each second for {b} seconds. How many metres does it cover?",
        "रेलगाड़ी प्रति सेकंड {a} मीटर जाती है। {b} सेकंड में कितने मीटर जाएगी?",
        "Train ek second mein {a} metre chalti hai. {b} second mein kitne metre jayegi?",
    ),
    "algebra": (
        "A shop charges {a} per notebook plus {b} for delivery. If the bill is {c}, how many notebooks were bought?",
        "एक कॉपी का दाम {a} रुपये है। {b} रुपये डिलीवरी सहित बिल {c} रुपये है। कितनी कॉपियाँ खरीदी गईं?",
        "Ek notebook ka price {a} hai. Delivery ke {b} jodne par bill {c} hai. Kitni notebooks li?",
    ),
    "inventory": (
        "A baker made {a} rolls and sold {b}. How many are still available?",
        "बेकर ने {a} पाव बनाए और {b} बेच दिए। कितने पाव बचे?",
        "Baker ne {a} pav banaye aur {b} bech diye. Kitne pav bache?",
    ),
}

# Persisted variant indices are append-only.
BANKS = (TEMPLATES, VARIANTS, DIRECT, STORIES)


def render(task, language, variant=0):
    a, b = task.a, task.b
    if type(variant) is not int or (not 0 <= variant < len(BANKS) and variant not in PRACTICE_BANKS):
        raise ValueError("Unknown template")
    bank = PRACTICE_BANKS[variant] if variant in PRACTICE_BANKS else BANKS[variant]
    return bank[task.topic][("en", "hi", "hinglish").index(language)].format(a=a, b=b, c=task.constant)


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
    wording = random.Random(f"wording/{seed}")
    remaining = {}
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
        if plan.wording == "varied":
            choices = remaining.setdefault((topic, language), [])
            if not choices:
                choices.extend(range(len(BANKS)))
                wording.shuffle(choices)
            variant = choices.pop()
        else:
            variant = wording.randrange(2)
        response, evidence = assess(task, str(solve(task)))
        samples.append(
            {
                "prompt": render(task, language, variant),
                "variant": variant,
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
            render(task, language, row.get("variant", 0)) == row["prompt"]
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
