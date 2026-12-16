import hashlib

import httpx
import pytest
from datafoundry import DataFoundry


@pytest.mark.parametrize("corrupt", [True, False])
def test_export_is_replaced_only_after_verification(tmp_path, corrupt):
    destination = tmp_path / "data.jsonl"
    destination.write_bytes(b"existing data")
    content = b'{"record":1}\n'

    def serve(request):
        if request.method == "POST":
            return httpx.Response(202, json={"id": "export"})
        if request.url.path == "/v1/exports/export":
            return httpx.Response(200, json={"download_url": "/download"})
        assert request.url.path == "/download"
        checksum = hashlib.sha256(b"wrong" if corrupt else content).hexdigest()
        return httpx.Response(200, content=content, headers={"X-Content-SHA256": checksum})

    with DataFoundry(api_key="test") as sdk:
        sdk.http.close()
        sdk.http = httpx.Client(base_url="https://example.org", transport=httpx.MockTransport(serve))
        if corrupt:
            with pytest.raises(ValueError, match="checksum"):
                sdk.datasets.download("version", destination)
            assert destination.read_bytes() == b"existing data"
        else:
            sdk.datasets.download("version", destination)
            assert destination.read_bytes() == content
        assert list(tmp_path.iterdir()) == [destination]
