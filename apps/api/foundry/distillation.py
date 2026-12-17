"""Verified arithmetic targets for synthetic generation and sequence distillation."""

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .curriculum import BANKS, Curriculum, generate, render, solve
from .identity import prompt_key, task_key
from .training import partition, verified
from .verification import Task

SYSTEM = (
    "Solve the problem. Return only one equation ending in = and the integer answer. "
    "Use the given numbers and ASCII operators + - * /. For ax+b=c use (c-b)/a. "
    "You may distribute multiplication over a sum. No units, prose or hidden reasoning."
)


@dataclass(frozen=True)
class Example:
    task: Task
    prompt: str
    language: str
    difficulty: str
    variant: int
    sample_id: str
    key: str
    split: str

    @property
    def messages(self):
        return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": self.prompt}]


def formula(task):
    a, b = task.a, task.b
    if task.topic == "algebra":
        return f"({task.constant}-{b})/{a}"
    if task.topic == "inventory":
        return f"{a}-{b}"
    if task.topic == "addition":
        return f"{a}+{b}"
    return f"{a}*{b}"


def certificate(task, text):
    """Accept only grounded equations. No expression evaluator or text repair."""
    if not isinstance(text, str) or len(text) > 128 or not re.fullmatch(r"[0-9+*/()= -]+", text):
        return None
    if re.search(r"\d +\d", text):
        return None
    lhs, _, answer = text.replace(" ", "").partition("=")
    if not task.accepts(answer):
        return None
    if lhs == formula(task):
        return lhs + "=" + answer
    a, b = task.a, task.b
    if task.topic == "addition" and lhs == f"{b}+{a}":
        return lhs + "=" + answer
    if task.topic in {"geometry", "motion", "multiplication"}:
        if lhs == f"{b}*{a}":
            return lhs + "=" + answer
        match = re.fullmatch(r"([1-9][0-9]{0,3})\*([1-9][0-9]{0,3})\+\1\*([1-9][0-9]{0,3})", lhs)
        if match:
            factor, left, right = map(int, match.groups())
            if sorted((factor, left + right)) == sorted((a, b)):
                return lhs + "=" + answer
    return None


def synthetic(count, seed):
    if not 1 <= count <= 10000 or not 0 <= seed < 2**31:
        raise ValueError("Invalid sample count or seed")
    plan = Curriculum(wording="varied", languages={"en": 1, "hi": 1, "hinglish": 1})
    for data in generate(plan, count, seed):
        yield data, Task(data["tags"][0], *data["operands"]), None


def exported(path: Path, sha256):
    with path.open("rb") as stream:
        raw = stream.read(32 * 1024 * 1024 + 1)
    if len(raw) > 32 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != sha256:
        raise ValueError("Oversized export or checksum mismatch")
    version = None
    samples = set()
    for index, line in enumerate(raw.splitlines(), 1):
        if index > 10000 or len(line) > 65536:
            raise ValueError("Export exceeds record limits")
        try:
            row = json.loads(line)
            task = verified(row)
            sample = row["sample_id"]
            current = row["dataset_version_id"]
            if not version:
                version = current
            if (
                not isinstance(sample, str)
                or not sample.strip()
                or sample in samples
                or not isinstance(current, str)
                or not current.strip()
                or current != version
                or not row.get("content_hash")
            ):
                raise ValueError
            samples.add(sample)
            yield row["payload"], task, sample
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            raise ValueError(f"Invalid source at line {index}") from exc


def select(rows, held):
    examples = []
    seen = set()
    excluded = Counter()
    for data, task, sample in rows:
        key = prompt_key(data)
        if not key or key != task_key(task):
            raise ValueError("Ambiguous problem identity")
        if task.identity() in held:
            excluded["benchmark"] += 1
            continue
        if key in seen:
            excluded["duplicate"] += 1
            continue
        seen.add(key)
        _, lang, level = data["tags"]
        if level not in ("foundation", "intermediate", "advanced", "expert") or not task.accepts(
            data["response"]
        ):
            raise ValueError("Invalid level or answer")
        examples.append(
            Example(
                task, data["prompt"], lang, level, data.get("variant", 0), sample or key, key, partition(data)
            )
        )
    if not examples:
        raise ValueError("No eligible problems")
    return examples, dict(excluded)


def reference(task):
    target = certificate(task, f"{formula(task)}={solve(task)}")
    if target is None:
        raise ValueError("Invalid reference target")
    return target


def parallel_rows(items):
    """Two new templates and languages for each retained training identity."""
    languages = ("en", "hi", "hinglish")
    for item, target in items:
        for offset in (1, 2):
            lang = languages[(languages.index(item.language) + offset) % 3]
            variant = (item.variant + offset) % len(BANKS)
            prompt = render(item.task, lang, variant)
            if prompt_key({"prompt": prompt}) != item.key:
                raise ValueError("Augmentation changed problem identity")
            yield (
                offset,
                {
                    "messages": [
                        item.messages[0],
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": target},
                    ]
                },
            )


def publish(dest, examples, metadata, teacher=None, minimum=90):
    """Publish aligned audit records and pure chat JSONL. Never backfill failed teacher answers."""
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    if not 1 <= minimum <= 100:
        raise ValueError("Invalid minimum acceptance percentage")
    groups = {"train": [], "validation": [], "test": [], "audit": []}
    coverage = {
        split: {name: Counter() for name in ("topic", "language", "difficulty")}
        for split in ("train", "validation", "test")
    }
    rejected = 0
    retained = []
    for item in examples:
        taught = teacher is not None and item.split == "train"
        if taught:
            target = certificate(item.task, teacher[item.key])
        else:
            target = reference(item.task)
        split = item.split
        audit = {
            "sample_id": item.sample_id,
            "problem": item.key,
            "split": split,
            "topic": item.task.topic,
            "language": item.language,
            "difficulty": item.difficulty,
            "source": "teacher" if taught else "verified.text@1",
        }
        if target is None:
            rejected += 1
            audit["rejected"] = "invalid_certificate"
        else:
            groups[split].append({"messages": [*item.messages, {"role": "assistant", "content": target}]})
            audit["line"] = len(groups[split])
            if split == "train":
                retained.append((item, target))
            for field, counts in coverage[split].items():
                counts[audit[field]] += 1
        groups["audit"].append(audit)
    trained = len(groups["train"])
    if not trained or trained * 100 < minimum * (trained + rejected):
        raise ValueError(f"Insufficient accepted training rows ({trained} accepted, {rejected} rejected)")
    if metadata.get("parallel_languages"):
        for offset, record in parallel_rows(retained):
            groups.setdefault(f"additional-{offset}", []).append(record)
    manifest = {
        **metadata,
        "format": "quassar-equations@1",
        "minimum_accept_percent": minimum,
        "coverage": coverage,
        "rejected": rejected,
        "files": {},
    }
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        for name, records in groups.items():
            if not records:
                continue
            path = folder / (name + ".jsonl")
            with path.open("x", encoding="utf8") as stream:
                for record in records:
                    print(json.dumps(record, ensure_ascii=False, allow_nan=False), file=stream)
            manifest["files"][path.name] = {
                "count": len(records),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        (folder / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
        folder.rename(dest)
    return manifest
