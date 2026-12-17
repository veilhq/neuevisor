"""Light stand-ins for the embedding model, tokenizer and reranker."""
import hashlib
import math
import re
import types

from core.index.constants import EMBEDDING_DIM
from core.index.engine import HyperspaceRAG

_WORD = re.compile(r"\S+")


class FakeTokenizer:
    """Whitespace tokens with character offsets."""

    def encode(self, text, add_special_tokens=False):
        spans = [m.span() for m in _WORD.finditer(text)]
        return types.SimpleNamespace(ids=list(range(len(spans))), offsets=spans)


class FakeModel:
    """Hashed bag-of-words vectors; texts that share words are close."""

    def _vector(self, text):
        vec = [0.0] * EMBEDDING_DIM
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            h = int.from_bytes(hashlib.md5(word.encode()).digest()[:4], "little")
            vec[h % EMBEDDING_DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed(self, texts, batch_size=1):
        return [self._vector(t) for t in texts]

    def query_embed(self, texts):
        return [self._vector(t) for t in texts]


class FakeReranker:
    def rerank(self, query, docs):
        words = set(re.findall(r"[a-z0-9]+", query.lower()))
        return [float(len(words & set(re.findall(r"[a-z0-9]+", d.lower())))) - 1.0 for d in docs]


class FakeRAG(HyperspaceRAG):
    """The real engine with the model, tokenizer and reranker replaced."""

    def _make_model(self):
        return FakeModel()

    def _make_tokenizer(self, model):
        return FakeTokenizer()

    def _make_reranker(self):
        return FakeReranker()
