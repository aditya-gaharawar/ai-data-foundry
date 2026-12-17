"""Read bounded windows from sealed checkpoints, including legacy full-file versions."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .errors import Problem
from .models import SearchEntry, Version
from .recipes import parse_jsonl
from .security import canonical, digest
from .storage import read_artifact

CHUNK_ROWS = 100


def sample_page(version: Version, offset: int, limit: int) -> list[dict]:
    manifest = version.manifest
    if digest(canonical(manifest)) != version.manifest_hash:
        raise Problem(409, "MANIFEST_CORRUPT", "Version evidence failed its sealed manifest checksum.")
    layout = manifest.get("sample_pages")
    if not layout:
        return parse_jsonl(read_artifact(manifest["data_artifact"]))[offset : offset + limit]
    end = min(offset + limit, version.sample_count)
    if offset >= end:
        return []
    width = layout["rows_per_chunk"]
    rows = []
    for number in range(offset // width, (end - 1) // width + 1):
        start = number * width
        batch = parse_jsonl(read_artifact(layout["chunks"][number]))
        if len(batch) != min(width, version.sample_count - start):
            raise Problem(409, "ARTIFACT_CORRUPT", "Checkpoint length differs from the published version.")
        rows.extend(batch[max(0, offset - start) : end - start])
    return rows


def find_sample(db: Session, version: Version, sample_id: str) -> dict | None:
    if "sample_pages" not in version.manifest:
        rows = sample_page(version, 0, version.sample_count)
        return next((row for row in rows if row["sample_id"] == sample_id), None)
    index = db.scalar(
        select(SearchEntry.sample_index)
        .where(
            SearchEntry.organization_id == version.organization_id,
            SearchEntry.version_id == version.id,
            SearchEntry.sample_id == sample_id,
        )
        .order_by(SearchEntry.sample_index)
        .limit(1)
    )
    if index is None:
        return None
    rows = sample_page(version, index, 1)
    if not rows or rows[0]["sample_id"] != sample_id:
        raise Problem(409, "INDEX_MISMATCH", "Sample index does not match the published version.")
    return rows[0]
