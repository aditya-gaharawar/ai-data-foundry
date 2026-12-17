"""Answer-independent identities for supported tasks and normalized prompt copies."""

import hashlib
import re
import unicodedata
from itertools import chain

from .curriculum import BANKS
from .practice_templates import PRACTICE_BANKS
from .verification import Task


def normalize(prompt):
    value = unicodedata.normalize("NFKC", prompt).casefold()
    return re.sub(r"^example\s+\d+:\s*", "", " ".join(value.split())).rstrip("?.!।")


def patterns():
    for topic, templates in chain.from_iterable(bank.items() for bank in (*BANKS, *PRACTICE_BANKS.values())):
        for template in templates:
            pattern = normalize(template)
            for field in "abc":
                pattern = pattern.replace("{" + field + "}", f"NUMBER{field}")
            pattern = re.escape(pattern)
            for field in "abc":
                pattern = pattern.replace("NUMBER" + field, rf"(?P<{field}>[0-9]{{1,10}})")
            yield topic, re.compile(pattern)
    for operator, topic in [(r"\+", "addition"), (r"[x×*]", "multiplication")]:
        yield (
            topic,
            re.compile(rf"(?:what is |calculate )?(?P<a>[0-9]{{1,10}})\s*{operator}\s*(?P<b>[0-9]{{1,10}})"),
        )
    yield (
        "multiplication",
        re.compile(r"(?:what is )?(?:the )?product of (?P<a>[0-9]{1,10}) and (?P<b>[0-9]{1,10})"),
    )


RULES = list(patterns())


def task_key(task: Task) -> str:
    return hashlib.sha256(repr(task.identity()).encode()).hexdigest()


def prompt_key(payload):
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    normalized = normalize(prompt)
    identity = ("literal", normalized)
    if len(normalized) < 512:
        for topic, rule in RULES:
            if match := rule.fullmatch(normalized):
                a, b = int(match["a"]), int(match["b"])
                return task_key(Task(topic, a, b, int(match["c"]) if topic == "algebra" else None))
    return hashlib.sha256(repr(identity).encode()).hexdigest()
