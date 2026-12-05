"""
Polished versions of the BM25 and dense retrievers built in 2-bm25.py and
3-embed.py. The later files import from here so each one can focus on the new
idea it introduces (fusion, reranking, evaluation) instead of re-loading state.

This is the same pattern Dave uses in agents/agentic-search: numbered files
teach the construction, then the cleaned-up version graduates to a helper.
"""

import os
from pathlib import Path
import bm25s
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

# Go up two levels from utils/retriever.py -> utils/ -> project root folder
ROOT = Path(__file__).parent.parent
# Cap the dataset at 1,000 rows instead of the full ~57,000-row FiQA corpus
NUM_ROWS = 1000
DATA_DIR = ROOT / "data" / "fiqa"
BM25_DIR = ROOT / "indexes" / "bm25"
DENSE_DIR = ROOT / "indexes" / "dense"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"  # or "sentence-transformers/all-MiniLM-L6-v2"
# Load the local embedding model once when this module is imported (no paid API calls)
EMBEDDING_MODEL = SentenceTransformer(EMBEDDING_MODEL_NAME)


def load_corpus() -> pd.DataFrame:
    df = pd.read_parquet(DATA_DIR / "corpus.parquet").head(NUM_ROWS).reset_index(drop=True)
    df["_id"] = df["_id"].astype(str)
    return df


# --------------------------------------------------------------
# BM25
# --------------------------------------------------------------


class BM25Retriever:
    def __init__(self) -> None:
        # Load the pre-built sparse keyword index from disk once instead of rebuilding every time
        self._retriever = bm25s.BM25.load(str(BM25_DIR))
        # Load the list of document IDs; position `i` here matches corpus row `i`
        self._doc_ids = (BM25_DIR / "doc_ids.txt").read_text().splitlines()

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        # Wrap `query` in a list `[query]` because bm25s expects a batch of queries, and remove English stopwords
        tokens = bm25s.tokenize([query], stopwords="en")
        # Returns 2D arrays of shape (1, k) — 1 query row across the top `k` matching documents
        indices, scores = self._retriever.retrieve(tokens, k=k)
        # indices (shape 1 x 3): 
        # `indices[0]` has the corpus row numbers (`i`) of the top-k docs; `scores[0]` has their BM25 scores.
        # BM25 can search multiple queries at once (batch  of queries)
        #   Query 0's top doc row numbers -->  [[ 3,   1,   4 ]]
        #                                        ↑    ↑    ↑
        #                                       j=0  j=1  j=2

        # scores (shape 1 x 3):
        #   Query 0's matching BM25 scores --> [[ 4.2, 2.9, 1.5 ]]
        #                                        ↑    ↑    ↑
        #                                       j=0  j=1  j=2
        
        # `j` is the rank position (0, 1, 2...) in the top-k results (used for `scores[0][j]`),
        # while `i` is the corpus row index (used for `self._doc_ids[i]`).
        return [
            (self._doc_ids[i], float(scores[0][j]))
            for j, i in enumerate(indices[0].tolist())
        ]


# --------------------------------------------------------------
# Dense
# --------------------------------------------------------------


class DenseRetriever:
    def __init__(self) -> None:
        # Load the 1,000-row corpus so `self._doc_ids` lines up with each row in `embeddings.npy`
        corpus = load_corpus()
        self._doc_ids = corpus["_id"].tolist()
        # Load the saved (1000, 384) embedding matrix from disk
        raw = np.load(DENSE_DIR / "embeddings.npy")
        # Divide each document vector by its length (norm) so every row has length 1 (unit vector)
        self._embeddings = raw / np.linalg.norm(raw, axis=1, keepdims=True)

    def _embed_query(self, query: str) -> np.ndarray:
        vectors = EMBEDDING_MODEL.encode(
            [query],
            batch_size=1,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=False,
        )
        vec = vectors[0].astype(np.float32)
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        # Matrix multiply (`@`) compares the normalized query vector against all 1,000 normalized doc vectors at once
        scores = self._embeddings @ self._embed_query(query)
        # Negate `scores` so `argsort` (which sorts smallest-to-largest) puts the highest similarity scores first, then take top `k`
        top_k = np.argsort(-scores)[:k]
        # Pair each winning row index `i` with its document ID and cosine similarity score
        return [(self._doc_ids[i], float(scores[i])) for i in top_k]