"""Trusted, minimal CPU inference child. No database or provider credentials are inherited."""

import json
import sys
from pathlib import Path


def main():
    from jsonschema import Draft202012Validator
    from llama_cpp import Llama

    request = json.loads(Path(sys.argv[1]).read_text())
    # Keep generation within the caller's output allowance. The full public
    # schema remains the final authority even when generation is constrained.
    schema = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "minLength": 1, "maxLength": 512},
            "response": {"type": "string", "minLength": 1, "maxLength": 512},
        },
        "required": ["prompt", "response"],
        "additionalProperties": False,
    }
    # Leave room for both field names, quotes and multi-token characters.
    max_chars = max(8, (request["max_output_tokens"] - 24) // 3)
    generation_schema = {
        **schema,
        "properties": {name: {**spec, "maxLength": max_chars} for name, spec in schema["properties"].items()},
    }
    llm = Llama(
        model_path=request["model_path"],
        n_ctx=2048,
        n_threads=2,
        n_gpu_layers=0,
        chat_format="chatml",
        verbose=False,
        seed=request["seed"],
    )
    # The optional wrapper depends on diskcache, which has an unfixed pickle
    # advisory. Never configure/read a disk cache or accept cache paths.
    if llm.cache is not None:
        raise RuntimeError("Disk-backed or user-supplied model caches are forbidden.")
    samples = []
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    for index in range(request["count"]):
        result = llm.create_chat_completion(
            messages=[
                {
                    "role": "system",
                    "content": "Write one short synthetic instruction example. Return JSON with prompt and response strings. Avoid personal information. "
                    + request["instructions"],
                },
                {
                    "role": "user",
                    "content": f"Example {index + 1}. Write one short question and one brief answer.",
                },
            ],
            response_format={"type": "json_object", "schema": generation_schema},
            max_tokens=request["max_output_tokens"],
            temperature=0.2,
        )
        try:
            value = json.loads(result["choices"][0]["message"]["content"])
        except (ValueError, TypeError):
            raise SystemExit(42) from None
        if not Draft202012Validator(schema).is_valid(value):
            raise SystemExit(43)
        samples.append(value)
        for key in usage:
            usage[key] += result["usage"][key]
    Path(sys.argv[2]).write_text(json.dumps({"samples": samples, "usage": usage}))


if __name__ == "__main__":
    main()
