"""One bounded CPU worker per host process. Switch tenant or model by replacing it."""

import atexit
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from .errors import Problem


class LocalWorker:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.owner = None

    def close(self):
        child, self.process = self.process, None
        self.owner = None
        if child is None:
            return
        child.stdin.close()
        try:
            child.wait(timeout=1)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()

    def generate(self, tenant, model, config, heartbeat, cancelled):
        started = time.monotonic()

        def check():
            heartbeat()
            if cancelled():
                raise Problem(409, "CANCELLED", "Generation cancelled before acceptance.")
            if time.monotonic() - started > 300:
                raise Problem(422, "PROVIDER_TIMEOUT", "Local model exceeded its five-minute limit.")

        while not self.lock.acquire(timeout=0.5):
            check()
        try:
            check()
            key = (tenant, model["sha256"])
            warm = self.process is not None and self.process.poll() is None and self.owner == key
            if not warm:
                self.close()
                self.process = subprocess.Popen(
                    [sys.executable, "-m", "foundry.inference_runtime"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    bufsize=1,
                    start_new_session=True,
                    env={
                        "PATH": os.environ.get("PATH", ""),
                        "LANG": "C.UTF-8",
                        "OMP_NUM_THREADS": "2",
                        "OPENBLAS_NUM_THREADS": "2",
                    },
                )
                self.owner = key
            with tempfile.TemporaryDirectory(prefix="foundry-inference-") as directory:
                output = Path(directory) / "result.json"
                self.process.stdin.write(
                    json.dumps(
                        {**config, "model_path": str(Path(model["path"]).resolve()), "output": str(output)}
                    )
                    + "\n"
                )
                while not output.exists():
                    if self.process.poll() is not None:
                        raise Problem(
                            422,
                            "PROVIDER_OUTPUT_INVALID",
                            f"Local inference failed (exit {self.process.returncode}). No output accepted.",
                        )
                    check()
                    time.sleep(0.25)
                check()
                result = json.loads(output.read_text())
            result.update(
                model={k: v for k, v in model.items() if k != "path"},
                duration_ms=round((time.monotonic() - started) * 1000),
                worker_reused=warm,
            )
            return result
        except BaseException:
            self.close()
            raise
        finally:
            self.lock.release()


pool = LocalWorker()
atexit.register(pool.close)
