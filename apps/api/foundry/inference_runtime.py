"""Trusted, minimal CPU inference child. No database or provider credentials are inherited."""

import json
import sys
from pathlib import Path


def generate(request, llm):
    from jsonschema import Draft202012Validator
    from llama_cpp import Llama

    schema = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "minLength": 1, "maxLength": 512},
            "response": {"type": "string", "minLength": 1, "maxLength": 512},
        },
        "required": ["prompt", "response"],
        "additionalProperties": False,
    }
    if llm is None:
        llm = Llama(
            model_path=request["model_path"],
            n_ctx=2048,
            n_threads=2,
            n_gpu_layers=0,
            chat_format="chatml",
            verbose=False,
            seed=request["seed"],
        )
    else:
        llm.reset()
        llm.set_seed(request["seed"])
    # The optional wrapper depends on diskcache, which has an unfixed pickle
    # advisory. Never configure/read a disk cache or accept cache paths.
    if llm.cache is not None:
        raise RuntimeError("Disk-backed or user-supplied model caches are forbidden.")
    samples = []
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    validator = Draft202012Validator(schema)
    budget = request["max_output_tokens"]

    def complete(system, message, limit):
        result = llm.create_chat_completion(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": message},
            ],
            max_tokens=limit,
            temperature=request["temperature"],
            top_p=request["top_p"],
        )
        for key in usage:
            usage[key] += result["usage"][key]
        text = result["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise SystemExit(42)
        return text.strip()

    if "review" in request:
        reviews = [
            complete(
                "Independently critique the proposed answer. Explain any error in one sentence.",
                json.dumps(item),
                min(budget, 96),
            )
            for item in request["review"]
        ]
        return llm, {"reviews": reviews, "usage": usage}
    # Both fields come from the model. Encode the envelope in Python so JSON
    # quoting and punctuation never consume the user's completion allowance.
    for index in range(request["count"]):
        before = usage["completion_tokens"]
        prompt = complete(
            "Write only one short synthetic question. Avoid personal information.",
            f"Example {index + 1}. {request['instructions']} Return just the question.",
            budget // 2,
        )
        remaining = budget - (usage["completion_tokens"] - before)
        if remaining < 1:
            raise SystemExit(43)
        response = complete(
            "Answer briefly without personal information. " + request["instructions"],
            prompt,
            remaining,
        )
        value = {"prompt": prompt, "response": response}
        if not validator.is_valid(value) or usage["completion_tokens"] - before > budget:
            raise SystemExit(43)
        samples.append(value)
    return llm, {"samples": samples, "usage": usage}


def main():
    llm = None
    for line in sys.stdin:
        request = json.loads(line)
        llm, result = generate(request, llm)
        output = Path(request["output"])
        temporary = output.with_suffix(".partial")
        temporary.write_text(json.dumps(result))
        temporary.replace(output)


if __name__ == "__main__":
    main()
