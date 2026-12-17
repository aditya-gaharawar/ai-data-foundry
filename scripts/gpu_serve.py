"""Launch an operator-installed vLLM server on a dedicated GPU host."""

import argparse
import os
import re
import shutil
import subprocess
from pathlib import Path


def command(weights: Path, revision: str, gpus: int, sequences: int, tokens: int, port: int):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,159}", revision):
        raise ValueError("Supply an immutable served model name")
    if (
        not weights.is_dir()
        or not (weights / "config.json").is_file()
        or not any(weights.glob("*.safetensors"))
    ):
        raise ValueError("Expected an approved local safetensors model directory")
    if (
        gpus not in (1, 2, 4, 8)
        or not 1 <= sequences <= 256
        or not 512 <= tokens <= 65536
        or not 1024 <= port <= 65535
    ):
        raise ValueError("Invalid GPU, request, token or port bounds")
    return [
        "vllm",
        "serve",
        str(weights.resolve()),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--served-model-name",
        revision,
        "--load-format",
        "safetensors",
        "--tensor-parallel-size",
        str(gpus),
        "--enable-chunked-prefill",
        "--max-num-batched-tokens",
        str(tokens),
        "--max-num-seqs",
        str(sequences),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--gpus", type=int, default=1)
    parser.add_argument("--sequences", type=int, default=32)
    parser.add_argument("--tokens", type=int, default=4096)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    argv = command(**vars(args))
    token = os.environ.get("FOUNDRY_INFERENCE_TOKEN", "")
    if len(token) < 32:
        parser.error("Set a private FOUNDRY_INFERENCE_TOKEN of at least 32 characters")
    if not shutil.which("vllm") or not shutil.which("nvidia-smi"):
        parser.error("Operator-installed vLLM and NVIDIA drivers are required")
    devices = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], timeout=10, text=True
    ).splitlines()
    if len(devices) < args.gpus:
        parser.error("Insufficient GPUs")
    env = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "LD_LIBRARY_PATH", "CUDA_VISIBLE_DEVICES", "LANG", "CUDA_HOME")
        if key in os.environ
    }
    env.update(VLLM_API_KEY=token, HF_HUB_OFFLINE="1", VLLM_NO_USAGE_STATS="1", DO_NOT_TRACK="1")
    os.execvpe(argv[0], argv, env)


if __name__ == "__main__":
    main()
