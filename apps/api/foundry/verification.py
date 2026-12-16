"""Closed, integer-valued tasks. Never evaluate generated code or expressions."""

from dataclasses import dataclass
from typing import Literal

Topic = Literal["addition", "multiplication", "algebra", "geometry", "motion", "inventory"]
Language = Literal["en", "hi", "hinglish"]


@dataclass(frozen=True)
class Task:
    topic: Topic
    a: int
    b: int
    rhs: int | None = None

    @property
    def constant(self):
        # Retain support for early two-operand algebra exports.
        return self.a * self.a + self.b if self.rhs is None else self.rhs

    def identity(self):
        if self.topic in {"addition", "multiplication", "geometry", "motion"}:
            return (self.topic, *sorted((self.a, self.b)))
        if self.topic == "algebra" and self.constant != self.a * self.a + self.b:
            return self.topic, self.a, self.b, self.constant
        return self.topic, self.a, self.b

    def accepts(self, response: str) -> bool:
        if (
            not isinstance(response, str)
            or not response.isascii()
            or not response.isdigit()
            or len(response) > 12
        ):
            return False
        y = int(response)
        if str(y) != response:
            return False
        a, b = self.a, self.b
        match self.topic:
            case "addition":
                return y - a == b
            case "multiplication" | "geometry" | "motion":
                return a > 0 and divmod(y, a) == (b, 0)
            case "algebra":
                return a > 0 and a * y + b == self.constant
            case "inventory":
                return y + b == a
            case _:
                return False


def assess(task: Task, candidate: str, *, retries: int = 1) -> tuple[str, dict]:
    """Record bounded deterministic repairs. Reject unresolved answers."""
    original = candidate
    for attempt in range(retries + 1):
        if task.accepts(candidate):
            evidence = {"method": "integer-inverse@1", "passed": True, "repairs": attempt}
            if attempt:
                evidence.update(original=original, reason="failed integer constraint")
            return candidate, evidence
        if attempt == retries:
            break
        a, b = task.a, task.b
        match task.topic:
            case "addition":
                candidate = str(a + b)
            case "multiplication" | "motion" | "geometry":
                candidate = str(a * b)
            case "algebra":
                candidate = str((task.constant - b) // a)
            case "inventory":
                candidate = str(a - b)
    raise ValueError("Unverified response")
