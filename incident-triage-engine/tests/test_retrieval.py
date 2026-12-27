import json
from pathlib import Path
from app.retriever import HybridSearchRetriever
import math

DATASET_PATH = Path(__file__).parent / "golden_dataset.json"

def compute_ndcg(ranked_ids: list[str], expected_doc: str):

    for index, doc_id in enumerate(ranked_ids):
        if doc_id == expected_doc:
            rank = index + 1
            return 1.0 / math.log2(rank + 1)
    
    return 0.0

def test_hybrid_retriever_ndcg():

    retriever = HybridSearchRetriever()
    cases = json.loads(DATASET_PATH.read_text(encoding="utf-8"))

    scores = []
    top1_hits = 0

    for case in cases:
       # Ask for top 6 (all runbooks) so we can measure exact rank position 
        results = retriever.search(case["query"], top_k=6)
        ranked_ids = [result["doc_id"] for result in results]

        ndcg = compute_ndcg(ranked_ids, case["expected_doc"])
        scores.append(ndcg)
        
        if ranked_ids and ranked_ids[0] == case["expected_doc"]:
            top1_hits += 1

    avg_ndcg = sum(scores) / len(scores)
    top1_accuracy = top1_hits / len(cases)

    print(f"\n[EVAL] Cases: {len(cases)} | Top-1 Accuracy: {top1_accuracy:.2%} | NDCG@10: {avg_ndcg:.4f}")

    assert avg_ndcg >= 0.90, f"NDCG@10 dropped to {avg_ndcg:.4f} | (threshold = 0.90)" 