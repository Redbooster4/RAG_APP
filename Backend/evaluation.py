"""Retrieval metrics. Filename metrics and passage metrics are kept distinct."""
from collections.abc import Iterable


def evaluate_case(results: list[dict], expected_sources: list[str], k: int,
                  expected_passages: list[dict] | None = None) -> dict:
    ranked = results[:k]
    sources = [str(r.get("document") or "").casefold() for r in ranked]
    expected = {s.casefold() for s in expected_sources}
    retrieved = {s for s in sources if s}
    matched_ranks = [i + 1 for i, s in enumerate(sources) if s in expected]
    source_hits = len(retrieved & expected)
    doc_metrics = {
        "hit_at_k": int(bool(matched_ranks)),
        "recall_at_k": source_hits / len(expected) if expected else None,
        "precision_at_k": source_hits / len(ranked) if expected and ranked else (0.0 if expected else None),
        "reciprocal_rank": 1 / matched_ranks[0] if matched_ranks else 0.0,
        "expected_source_coverage_at_k": source_hits / len(expected) if expected else None,
    }
    passage_metrics = None
    if expected_passages:
        # IDs or explicit page/section locations are required; filenames alone
        # do not count as passage ground truth.
        def passage_key(x):
            page_number = x.get("page_number")
            if page_number is None:
                page_number = x.get("page_start", "")
            return (str(x.get("id", "")), str(x.get("document", "")).casefold(),
                    str(page_number),
                    str(x.get("page_end", "")), str(x.get("section", "")).casefold())
        expected_keys = {passage_key(x) for x in expected_passages}
        found = 0
        ranks = []
        for i, result in enumerate(ranked, 1):
            source = result.get("source") or {}
            actual = passage_key({"id": result.get("id"), "document": result.get("document"), **source})
            matches = [key for key in expected_keys if
                (key[0] and key[0] == actual[0]) or
                (key[0] == "" and key[1:] == actual[1:] and any(actual[2:]))]
            if matches:
                found += 1
                ranks.append(i)
        passage_metrics = {"hit_at_k": int(found > 0),
            "recall_at_k": found / len(expected_keys) if expected_keys else None,
            "precision_at_k": found / len(ranked) if expected_keys and ranked else (0.0 if expected_keys else None),
            "reciprocal_rank": 1 / min(ranks) if ranks else 0.0}
    return {"document_level": doc_metrics, "passage_level": passage_metrics}


def aggregate(rows: Iterable[dict]) -> dict:
    rows = list(rows)
    metrics = ("hit_at_k", "recall_at_k", "precision_at_k", "reciprocal_rank",
               "expected_source_coverage_at_k")
    return {metric: (sum(r["document_level"][metric] for r in rows
                         if r["document_level"][metric] is not None) /
                     max(1, sum(r["document_level"][metric] is not None for r in rows)))
            for metric in metrics}
