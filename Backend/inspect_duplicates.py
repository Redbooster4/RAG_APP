"""Paginated, dry-run Qdrant duplicate audit with affected-point backup.

Deletion is opt-in via ENABLE_QDRANT_DEDUPE_DELETE=true. Text-only matches without
matching reliable source locations are reported for review and never auto-deleted.
"""
import hashlib
import json
import logging
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import PointIdsList

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
LOG = logging.getLogger("qdrant-dedupe")
COLLECTION = os.getenv("QDRANT_COLLECTION", "regulatory_docs")
PAGE_SIZE = int(os.getenv("QDRANT_SCROLL_PAGE_SIZE", "256"))
OUT = Path(os.getenv("QDRANT_DEDUPE_OUTPUT_DIR", "qdrant_dedupe"))


def payload_parts(payload):
    meta = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    identity = str(meta.get("file_id") or payload.get("file_id") or meta.get("file_name")
                   or meta.get("filename") or meta.get("source") or payload.get("file_name")
                   or payload.get("source") or "UNKNOWN").strip()
    content = next((payload.get(k) for k in ("content", "page_content", "text", "chunk")
                    if isinstance(payload.get(k), str)), "")
    norm = re.sub(r"\s+", " ", content).strip()
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest() if norm else None
    merged = {**payload, **meta}
    # loc.lines is explicitly not treated as a PDF page. It is used only as a
    # source-location fingerprint so exact duplicate insertions can be separated.
    loc = merged.get("loc") if isinstance(merged.get("loc"), dict) else {}
    lines = loc.get("lines") if isinstance(loc.get("lines"), dict) else {}
    page_start = merged.get("page_start", merged.get("page_number"))
    page_end = merged.get("page_end", page_start)
    section = merged.get("section") or merged.get("article")
    location_known = bool(page_start is not None or section is not None or lines.get("from") is not None)
    location = {"page_start": page_start, "page_end": page_end, "section": section,
                "line_from": lines.get("from"), "line_to": lines.get("to")}
    return identity, norm, digest, location, location_known


def scan(client):
    groups = defaultdict(list)
    counts = defaultdict(int)
    total = 0
    offset = None
    samples = []
    while True:
        points, next_offset = client.scroll(collection_name=COLLECTION, limit=PAGE_SIZE,
            offset=offset, with_payload=True, with_vectors=False)
        for point in points:
            total += 1
            payload = point.payload or {}
            identity, text, digest, location, known = payload_parts(payload)
            if identity == "UNKNOWN":
                identity = f"UNKNOWN_POINT:{point.id}"
            counts[identity] += 1
            if len(samples) < 5:
                meta = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
                samples.append({"point_id": str(point.id), "payload_keys": sorted(payload),
                                "metadata_keys": sorted(meta),
                                "has_pdf_page_metadata": bool(any("page" in str(k).lower() for k in meta))})
            if digest:
                groups[(identity, digest)].append({"id": point.id, "text": text,
                    "location": location, "location_known": known,
                    "metadata_size": len(payload.get("metadata") or {}) if isinstance(payload.get("metadata"), dict) else 0})
        if next_offset is None:
            break
        offset = next_offset
    return total, counts, groups, samples


def main():
    if not os.getenv("QDRANT_URL"):
        raise SystemExit("QDRANT_URL is not configured")
    client = QdrantClient(url=os.environ["QDRANT_URL"], api_key=os.getenv("QDRANT_API_KEY") or None)
    try:
        collection_info = client.get_collection(COLLECTION)
        total, counts, groups, samples = scan(client)
        definite, review = [], []
        for (identity, digest), records in groups.items():
            if len(records) < 2:
                continue
            by_location = defaultdict(list)
            for record in records:
                if record["location_known"]:
                    by_location[json.dumps(record["location"], sort_keys=True)].append(record)
            for location_key, located in by_location.items():
                if len(located) > 1:
                    # Retain the best-described record; stable string tie break.
                    located.sort(key=lambda r: (-r["metadata_size"], str(r["id"])))
                    definite.append({"document_identity": identity, "normalized_sha256": digest,
                        "location": json.loads(location_key), "canonical_point_id": str(located[0]["id"]),
                        "redundant_point_ids": [str(r["id"]) for r in located[1:]],
                        "all_matching_point_ids": [str(r["id"]) for r in located]})
            # Report repeated text at multiple or unavailable locations; do not delete.
            if len(records) > 1 and not any(e["document_identity"] == identity and e["normalized_sha256"] == digest for e in definite):
                review.append({"document_identity": identity, "normalized_sha256": digest,
                    "point_locations": [{"point_id": str(r["id"]), "location": r["location"],
                                         "location_known": r["location_known"]} for r in records]})

        redundant = [pid for group in definite for pid in group["redundant_point_ids"]]
        exact_duplicate_group_count = sum(len(records) > 1 for records in groups.values())
        exact_duplicate_excess_points = sum(max(0, len(records) - 1) for records in groups.values())
        backup_points = []
        # Back up full payload and vectors for every point that would be deleted.
        for start in range(0, len(redundant), 100):
            ids = redundant[start:start + 100]
            if ids:
                backup_points.extend(client.retrieve(collection_name=COLLECTION, ids=ids,
                    with_payload=True, with_vectors=True))
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        OUT.mkdir(parents=True, exist_ok=True)
        backup_path = OUT / f"affected_points_{stamp}.json"
        backup_path.write_text(json.dumps([{"id": str(p.id), "payload": p.payload, "vector": p.vector}
            for p in backup_points], ensure_ascii=False, default=str, indent=2), encoding="utf-8")
        report = {"generated_at": datetime.now(timezone.utc).isoformat(), "collection": COLLECTION,
            "collection_vector_config": {"dense": str(collection_info.config.params.vectors),
                                         "sparse": str(collection_info.config.params.sparse_vectors)},
            "scroll_total": total, "per_document_counts": dict(counts),
            "exact_normalized_content_duplicate_groups": exact_duplicate_group_count,
            "exact_normalized_content_excess_points_before_location_review": exact_duplicate_excess_points,
            "duplicate_groups_same_known_location": definite,
            "ambiguous_identical_text_groups_review_only": review,
            "proposed_delete_count": len(redundant), "expected_size_after_proposed_cleanup": total-len(redundant),
            "backed_up_point_count": len(backup_points), "backup_file": str(backup_path),
            "deletion_enabled": os.getenv("ENABLE_QDRANT_DEDUPE_DELETE", "false").lower() == "true",
            "payload_samples": samples}
        report_path = OUT / f"duplicate_report_{stamp}.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if report["deletion_enabled"]:
            if len(backup_points) != len(redundant):
                raise RuntimeError("Backup verification failed; refusing deletion")
            for start in range(0, len(redundant), 100):
                client.delete(collection_name=COLLECTION,
                    points_selector=PointIdsList(points=redundant[start:start + 100]), wait=True)
            LOG.warning("Deleted %d duplicate points after backup; report: %s", len(redundant), report_path)
        else:
            LOG.info("Dry run only. No Qdrant points were deleted.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
