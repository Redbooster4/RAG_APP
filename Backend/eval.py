"""Compare the supported dense retrieval modes; results are JSON artifacts."""
import json
from datetime import datetime, timezone
from pathlib import Path

from evaluation import aggregate, evaluate_case
from retrieval import retrieve

BENCHMARK = Path(__file__).with_name("benchmark.json")
OUT = Path(__file__).with_name("evaluation_results")
MODES = (("dense", False), ("dense", True))


def main():
    cases = json.loads(BENCHMARK.read_text(encoding="utf-8"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    OUT.mkdir(exist_ok=True)
    for mode, rerank in MODES:
        tag = f"{mode}{'_rerank' if rerank else ''}"
        rows = []
        for case in cases:
            try:
                results = retrieve(case["question"], mode=mode, k=5, use_reranker=rerank)
                metrics = evaluate_case(results, case.get("expected_sources", []), 5,
                                        case.get("expected_passages"))
                if case.get("expected_abstention"):
                    # Retrieval cannot establish answer abstention. Record this as
                    # pending until an answer-generation evaluator is configured.
                    metrics["abstention"] = "not_evaluated_without_answer_generation"
                rows.append({"case_id": case["id"], "question": case["question"],
                    "results": results, "metrics": metrics})
            except Exception as exc:
                rows.append({"case_id": case["id"], "question": case["question"],
                             "error": str(exc)})
        successful = [r["metrics"] for r in rows if "metrics" in r]
        artifact = {"created_at": datetime.now(timezone.utc).isoformat(), "mode": tag,
                    "k": 5, "aggregate_document_level_metrics": aggregate(successful),
                    "cases": rows}
        target = OUT / f"{stamp}_{tag}.json"
        target.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{tag}: saved {target}")
        print(json.dumps(artifact["aggregate_document_level_metrics"], indent=2))


if __name__ == "__main__":
    main()
