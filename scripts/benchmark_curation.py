"""Run with uv run python scripts/benchmark_curation.py in a configured checkout.

For a baseline, pipe this same file into uv run python - in the original checkout.
Compare medians only if the complete report digests match on both revisions.
"""

from statistics import median
from timeit import repeat

from foundry.curation import duplicate_analysis
from foundry.security import canonical, digest


def measure(label, texts):
    samples = [{"payload": {"text": text}} for text in texts]

    def analyze():
        return duplicate_analysis(samples, "text", {"dedupe": "near"})

    checksum = digest(canonical(analyze()))
    elapsed = median(repeat(analyze, number=1, repeat=7))
    print(f"{label:16} n={len(samples):3} median={elapsed * 1000:9.2f} ms report={checksum}")


if __name__ == "__main__":
    for size in (50, 500):
        distinct = [" ".join(f"row{i}word{j}" for j in range(60)) for i in range(size)]
        measure("distinct", distinct)
        measure("exact repeats", [distinct[i % 10] for i in range(size)])
        measure("common prefix", ["a b c d e f g h i j " + row for row in distinct])
        measure("near repeats", [f"{distinct[i % 10]} suffix{i}" for i in range(size)])
