"""Read-only, local nearest-neighbor suggestions for human curation."""

import argparse
import hashlib
import json
from contextlib import closing
from pathlib import Path

from .identity import prompt_key


def neighbors(rows, model, threshold):
    import numpy as np

    if not 0 < threshold <= 1 or not 1 <= len(rows) <= 500:
        raise ValueError("Use 1–500 records and a threshold in (0,1].")
    vectors = []
    keys = []
    for row in rows:
        key = prompt_key(row)
        if key is None or len(row["prompt"]) > 1024:
            raise ValueError("Requires nonempty prompts of up to 1024 characters")
        keys.append(key)
        values = np.asarray(model.embed(row["prompt"], truncate=False), dtype=np.float32)
        if values.ndim == 2:
            values = values.mean(axis=0)
        norm = np.linalg.norm(values)
        if values.ndim != 1 or not np.isfinite(norm) or norm <= 0:
            raise ValueError("Invalid embedding")
        vectors.append(values / norm)
    matrix = np.stack(vectors)
    similarities = matrix @ matrix.T
    matches = []
    first = {}
    for i, key in enumerate(keys):
        if i:
            j = first.get(key, int(similarities[i, :i].argmax()))
            score = float(similarities[i, j].clip(-1, 1))
            if key in first or score >= threshold:
                matches.append(
                    {"row": i, "previous": j, "cosine": round(score, 6), "normalized_match": key in first}
                )
        first.setdefault(key, i)
    return matches


def inspect(source, sha256, threshold, ref):
    from llama_cpp import Llama

    from .providers import local_model

    if source.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("Export exceeds 20 MiB")
    content = source.read_bytes()
    if hashlib.sha256(content).hexdigest() != sha256:
        raise ValueError("Source digest mismatch")
    items = [json.loads(line) for line in content.splitlines()]
    if not 1 <= len(items) <= 500 or any(
        row["license_policy"].get("allowed_training_use") is not True for row in items
    ):
        raise ValueError("Only permitted training exports of 1–500 records are supported")
    model = local_model(ref)
    if not model:
        raise ValueError("Verified local GGUF required")
    with closing(
        Llama(model_path=model["path"], embedding=True, n_ctx=2048, n_batch=2048, n_threads=2, verbose=False)
    ) as engine:
        if engine.cache is not None:
            raise ValueError("Unsafe model cache")
        matches = neighbors([x["payload"] for x in items], engine, threshold)
    return {
        "model_sha256": model["sha256"],
        "source_sha256": sha256,
        "threshold": threshold,
        "records": len(items),
        "review_candidates": matches,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--threshold", type=float, default=0.97)
    parser.add_argument("--ref")
    print(json.dumps(inspect(**vars(parser.parse_args())), indent=2))
