"""Recherche dense exacte sur le corpus pédagogique versionné."""

from collections.abc import Callable, Sequence
from functools import lru_cache
import json
from pathlib import Path
from typing import TypedDict

import faiss
import numpy as np
from numpy.typing import ArrayLike

from main import Passage, RankedChunk, RETRIEVAL_CANDIDATES, RETRIEVAL_K, Retrieval


CORPUS_PATH = Path(__file__).parent / "data" / "corpus.jsonl"
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
EMBEDDING_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
CHUNK_WORDS = 200
CHUNK_OVERLAP = 30


class Document(TypedDict):
    doc_id: str
    title: str
    text: str
    provenance: str


class Chunk(TypedDict):
    doc_id: str
    chunk_id: str
    text: str


def load_corpus(path: Path = CORPUS_PATH) -> list[Document]:
    documents = []
    seen = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if not isinstance(record, dict) or not all(isinstance(record.get(key), str) and record[key].strip()
                                                   for key in Document.__required_keys__):
            raise ValueError("Fiche documentaire invalide.")
        if record["doc_id"] in seen:
            raise ValueError("Identifiant documentaire en double.")
        seen.add(record["doc_id"])
        documents.append(record)
    return documents


def _chunks(documents: Sequence[Document]) -> list[Chunk]:
    chunks = []
    for doc in documents:
        words = doc["text"].split()
        for start in range(0, len(words), CHUNK_WORDS - CHUNK_OVERLAP):
            end = start + CHUNK_WORDS
            excerpt = doc["text"] if start == 0 and end >= len(words) else " ".join(words[start:end])
            chunks.append({"doc_id": doc["doc_id"], "chunk_id": f"{doc['doc_id']}:{start + 1}",
                           "text": f"{doc['title']}\n\n{excerpt}"})
            if end >= len(words):
                break
    return chunks


class DenseIndex:
    def __init__(self, documents: Sequence[Document], encode: Callable[[list[str]], ArrayLike]):
        self.chunks = _chunks(documents)
        self.encode = encode
        self.index = None
        if self.chunks:
            vectors = self._encode([f"passage: {chunk['text']}" for chunk in self.chunks])
            self.index = faiss.IndexFlatIP(vectors.shape[1])
            self.index.add(vectors)

    def _encode(self, texts: list[str]) -> np.ndarray:
        vectors = np.array(self.encode(texts), dtype=np.float32, order="C", copy=True)
        if (vectors.ndim != 2 or vectors.shape[0] != len(texts) or not vectors.shape[1]
                or not np.isfinite(vectors).all() or np.any(np.linalg.norm(vectors, axis=1) == 0)):
            raise ValueError("Vecteurs documentaires invalides.")
        faiss.normalize_L2(vectors)
        return vectors

    def retrieve(self, query: str, k: int = RETRIEVAL_K, rerank: bool = False) -> Retrieval:
        if rerank:
            raise NotImplementedError("Le reranking sera décidé après la mesure initiale.")
        if type(k) is not int or k < 1:
            raise ValueError("k doit être un entier positif.")
        if not query.strip() or self.index is None:
            return {"passages": [], "before_rerank": [], "after_rerank": []}

        vector = self._encode([f"query: {query}"])
        if vector.shape[1] != self.index.d:
            raise ValueError("Dimension de la requête incompatible avec l’index.")
        count = min(max(k, RETRIEVAL_CANDIDATES), len(self.chunks))
        scores, indices = self.index.search(vector, count)
        ranking: list[RankedChunk] = []
        passages: list[Passage] = []
        for rank, (score, index) in enumerate(zip(scores[0], indices[0], strict=True), start=1):
            chunk = self.chunks[index]
            item: RankedChunk = {"doc_id": chunk["doc_id"], "chunk_id": chunk["chunk_id"],
                                 "rank": rank, "score": float(score)}
            ranking.append(item)
            if rank <= k:
                passages.append({**item, "text": chunk["text"]})
        return {"passages": passages, "before_rerank": ranking, "after_rerank": ranking.copy()}


@lru_cache(maxsize=1)
def _default_index() -> DenseIndex:
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(EMBEDDING_MODEL, revision=EMBEDDING_REVISION, device="cpu", trust_remote_code=False)
    return DenseIndex(load_corpus(), model.encode)


def retrieve(query: str, k: int = RETRIEVAL_K, rerank: bool = False) -> Retrieval:
    if rerank:
        raise NotImplementedError("Le reranking sera décidé après la mesure initiale.")
    return _default_index().retrieve(query, k=k)
