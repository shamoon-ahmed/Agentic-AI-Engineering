from pathlib import Path
import logging
import bm25s
import numpy as np
from sentence_transformers import SentenceTransformer, CrossEncoder

# 1. Configure logging once at the top of your file (or app entry point)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

RUNBOOKS_DIR = Path(__file__).resolve().parent / "runbooks"

class HybridSearchRetriever:
    def __init__(self, runbooks_dir: Path = RUNBOOKS_DIR) -> None:

        EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
        RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

        self.docs : list[dict[str, str]] = []
        
        for path in sorted(runbooks_dir.glob("*.md")):
            self.docs.append({
                "doc_id":path.name,
                "content":path.read_text(encoding="utf-8")
                })

        if not self.docs:
            raise ValueError(f"No .md documents found in: {runbooks_dir.resolve()}")

        logger.info("--- Documents created! ---")

        # Now we create a corpus (a list of contents of docs) to pass in our retrievers
        corpus = [doc["content"] for doc in self.docs]

        logger.info("--- Corpus created! ---")

        logger.info("Loading BM25 model...")

        # 1. Build Sparse BM25 Index (exact keyword & error-code matching)
        tokenized_corpus = bm25s.tokenize(corpus, stopwords="en")
        self.bm25 = bm25s.BM25()
        self.bm25.index(tokenized_corpus)

        logger.info("--- Indexed BM25 with corpus ---")

        logger.info("Loading Embedding model...")

        # 2. Build Dense Embedding Matrix (semantic meaning matching)
        # normalize_embeddings=True lets us compute cosine similarity with a fast dot product
        self.embed_model = SentenceTransformer(EMBEDDING_MODEL)
        self.doc_embeddings = self.embed_model.encode(
            corpus, normalize_embeddings=True
        )

        logger.info("--- Encoded Emedding model with corpus ---")

        # 3. Load Cross-Encoder Reranker (scores (query, doc) pairs jointly)
        self.reranker = CrossEncoder(RERANKER_MODEL)

        logger.info("--- Loaded Cross-Encoder model ---")

    def search(self, query: str, top_k: int = 2) -> list[dict]:
        """
        Runs BM25 + Dense search, fuses ranks via RRF, and reranks top candidates.
        Returns top_k runbooks with doc_id, content, and rerank_score.
        """

        num_docs = len(self.docs)

        logger.info(f"Loaded query: {query}")

        logger.info("Retrieving BM25 results...")

        # --- Stage 1A: Sparse BM25 Ranking ---
        query_tokens = bm25s.tokenize([query], stopwords="en")
        bm25_indices, _ = self.bm25.retrieve(query_tokens, k=num_docs)
        bm25_ranked_ids = bm25_indices[0].tolist() # e.g. [0, 3, 1, 2, 4, 5]

        logger.info("--- Retrieved BM25 documents rankings ---")

        logger.info("Retrieving Dense vector results...")

        # --- Stage 1B: Dense Vector Ranking ---
        query_vec = self.embed_model.encode(query, normalize_embeddings=True)
        cosine_scores = np.dot(self.doc_embeddings, query_vec) # shape: (num_docs,)
        dense_ranked_ids = np.argsort(cosine_scores)[::-1].tolist()

        logger.info("--- Retrieved Dense Vector documents rankings ---")

        # --- Stage 2: Reciprocal Rank Fusion (RRF) ---
        k_rrf = 60
        rrf_scores : dict[int, float] = {i: 0.0 for i in range(num_docs)}

        for rank, doc_id in enumerate(bm25_ranked_ids):
            rrf_scores[doc_id] += 1.0 / (k_rrf + rank + 1)

        for rank, doc_id in enumerate(dense_ranked_ids):
            rrf_scores[doc_id] += 1.0 / (k_rrf + rank + 1)

        # Keep top 4 candidates from RRF to pass into the slower Cross-Encoder
        top_candidates = sorted(
            rrf_scores.keys(), key=lambda doc_id: rrf_scores[doc_id], reverse=True
        )[:4]

        logger.info("--- Combined documents using RRF ---")

        # --- Stage 3: Cross-Encoder Reranking ---
        pairs = [(query, self.docs[doc_id]["content"]) for doc_id in top_candidates]
        rerank_scores = self.reranker.predict(pairs)

        logger.info("Reranking documents using Cross-Encoder...")

        reranked = sorted(
            zip(top_candidates, rerank_scores),
            key=lambda item: float(item[1]),
            reverse=True
        )

        logger.info("--- Documents reranked using Cross-Encoder ---")

        results = []
        for doc_id, scores in reranked[:top_k]:
            results.append({
                "doc_id":self.docs[doc_id]["doc_id"],
                "rerank_score":round(float(scores), 4),
                "content":self.docs[doc_id]["content"],
            })

        return results

if __name__ == "__main__":
    retriever = HybridSearchRetriever()

    test_query = """
    A buyer is left staring at an unchanging page after confirming their purchase.
    They need a safe way to try again without being billed twice.
    """
    
    documents = retriever.search(test_query, top_k=2)
    
    for doc in documents:
        print(f"-> Document ID: {doc['doc_id']} \n-> Rerank Score: {doc['rerank_score']} \n-> Content: \n {doc['content']}")
        print("-"*50)
