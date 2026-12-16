from random import Random

import pytest
from foundry.curation import duplicate_analysis, text_shingles


def reference(texts, threshold):
    seen, representatives, excluded = {}, {}, {}
    for index, text in enumerate(texts):
        if text in seen:
            excluded[str(index)] = {"reason": "exact_duplicate", "representative": seen[text]}
            continue
        seen[text] = index
        tokens = text_shingles({"text": text})
        for previous, other in representatives.items():
            if len(tokens & other) / len(tokens | other) >= threshold:
                excluded[str(index)] = {"reason": "near_duplicate", "representative": previous}
                break
        else:
            representatives[index] = tokens
    return excluded


@pytest.mark.parametrize("threshold", [0.5, 2 / 3, 0.85, 1.0])
def test_index_preserves_first_match_and_exact_precedence(threshold):
    rng = Random(73)
    texts = ["A B C D", "b c d e", "a b c d e", "a b c d e", "Ａ B c d", "", "!!!"]
    for _ in range(160):
        text = " ".join(rng.choices("abcdef", k=rng.randint(3, 25)))
        texts.extend([text, text + " x", text + " x"])
    samples = [{"payload": {"text": text}} for text in texts]
    expected = reference(texts, threshold)
    for mode in ("none", "exact", "near"):
        result = duplicate_analysis(samples, "text", {"dedupe": mode, "text_similarity": threshold})
        exact = {i: row for i, row in expected.items() if row["reason"] == "exact_duplicate"}
        assert result["exact_duplicates"] == len(exact)
        assert result["near_duplicates"] == len(expected) - len(exact)
        assert result["excluded"] == {"none": {}, "exact": exact, "near": expected}[mode]
