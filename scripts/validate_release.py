"""Read-only probes through the same web proxy that serves the console."""

import argparse
import json
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def validate(origin):
    url = urlsplit(origin)
    if not (
        (url.scheme == "https" or (url.scheme == "http" and url.hostname == "127.0.0.1"))
        and url.hostname
        and re.fullmatch(r"[A-Za-z0-9.-]+(:[0-9]{1,5})?", url.netloc)
        and url.path in ("", "/")
        and not url.query
        and not url.fragment
    ):
        raise ValueError("Use an HTTPS origin or HTTP on 127.0.0.1")
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def probe(path, expected=200):
        try:
            response = client.open(origin.rstrip("/") + "/api/v1/" + path, timeout=10)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            if response.status != expected:
                raise ValueError(f"{path} returned {response.status}, expected {expected}")
            if "no-store" not in {
                x.strip() for x in response.headers.get("Cache-Control", "").lower().split(",")
            }:
                raise ValueError(f"Missing no-store on {path}")
            content = response.read(16385)
            if len(content) > 16384:
                raise ValueError(f"Oversized response on {path}")
            return json.loads(content)

    if probe("health/live").get("status") != "ok":
        raise ValueError("Liveness failed")
    ready = probe("health/ready")
    if ready.get("status") != "ready" or any(
        ready.get("dependencies", {}).get(name) is not True
        for name in ("database", "object_storage", "workflow")
    ):
        raise ValueError("Missing or degraded dependency")
    if probe("datasets", 401).get("code") != "UNAUTHENTICATED":
        raise ValueError("Unexpected anonymous access response")
    return {"origin": origin, "live": True, "ready": True, "anonymous_datasets": 401}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?", default="http://127.0.0.1:3000")
    print(json.dumps(validate(parser.parse_args().origin)))
