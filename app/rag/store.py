"""RAG: семантический поиск по базе знаний.

Бюджетный вариант из ТЗ: эмбеддинги + поиск своими силами, без Vector Store API.

Стратегия эмбеддинга выбирается автоматически:
  1) sentence-transformers + FAISS  — если библиотеки установлены (prod-качество);
  2) лёгкий TF-IDF + косинус на numpy — fallback, работает офлайн без моделей
     (чтобы demo запускался где угодно за секунды).

Все данные (индекс, тексты) хранятся локально / на Я.Облаке — внешних
зависимостей нет (требование ТЗ: хранение только на наших ресурсах).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np


@dataclass
class Chunk:
    text: str
    source: str


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[а-яёa-z0-9]+", text.lower())


class _TfidfEmbedder:
    """Простой TF-IDF + косинусное сходство. Без внешних моделей."""

    def __init__(self) -> None:
        self._vocab: dict[str, int] = {}
        self._idf: np.ndarray | None = None
        self._matrix: np.ndarray | None = None

    def fit(self, docs: list[str]) -> None:
        tokenized = [_tokenize(d) for d in docs]
        vocab: dict[str, int] = {}
        for toks in tokenized:
            for t in toks:
                vocab.setdefault(t, len(vocab))
        self._vocab = vocab
        n = len(docs)
        df = np.zeros(len(vocab))
        for toks in tokenized:
            for t in set(toks):
                df[vocab[t]] += 1
        self._idf = np.log((1 + n) / (1 + df)) + 1.0
        self._matrix = np.vstack([self._vectorize(toks) for toks in tokenized])

    def _vectorize(self, toks: list[str]) -> np.ndarray:
        vec = np.zeros(len(self._vocab))
        if not toks:
            return vec
        counts = Counter(toks)
        for t, c in counts.items():
            idx = self._vocab.get(t)
            if idx is not None:
                vec[idx] = c / len(toks)
        vec = vec * self._idf
        norm = np.linalg.norm(vec)
        return vec / norm if norm else vec

    def search(self, query: str, top_k: int) -> list[tuple[int, float]]:
        q = self._vectorize(_tokenize(query))
        sims = self._matrix @ q
        idx = np.argsort(-sims)[:top_k]
        return [(int(i), float(sims[i])) for i in idx]


class _StEmbedder:
    """sentence-transformers + FAISS. Качество прод-уровня."""

    def __init__(self, model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2") -> None:
        from sentence_transformers import SentenceTransformer  # type: ignore

        self._model = SentenceTransformer(model_name)
        self._index = None
        self._dim = 0

    def fit(self, docs: list[str]) -> None:
        import faiss  # type: ignore

        emb = self._model.encode(docs, normalize_embeddings=True)
        emb = np.asarray(emb, dtype="float32")
        self._dim = emb.shape[1]
        self._index = faiss.IndexFlatIP(self._dim)
        self._index.add(emb)

    def search(self, query: str, top_k: int) -> list[tuple[int, float]]:
        q = self._model.encode([query], normalize_embeddings=True).astype("float32")
        scores, idx = self._index.search(q, top_k)
        return [(int(i), float(s)) for i, s in zip(idx[0], scores[0]) if i >= 0]


class VectorStore:
    def __init__(self) -> None:
        self._chunks: list[Chunk] = []
        self._embedder = self._build_embedder()

    @staticmethod
    def _build_embedder():
        try:
            return _StEmbedder()
        except Exception:
            # библиотеки не установлены или нет интернета для загрузки модели
            return _TfidfEmbedder()

    @property
    def backend(self) -> str:
        return type(self._embedder).__name__

    def index(self, chunks: list[Chunk]) -> None:
        self._chunks = chunks
        self._embedder.fit([c.text for c in chunks])

    def search(self, query: str, top_k: int = 4) -> list[tuple[Chunk, float]]:
        if not self._chunks:
            return []
        results = self._embedder.search(query, top_k)
        return [(self._chunks[i], score) for i, score in results]
