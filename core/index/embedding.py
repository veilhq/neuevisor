"""Embedding, tokenizer and reranker access."""

import struct
from core.index.constants import RERANK_MODEL_NAME
from core.index.constants import logger


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _serialize_f32(vector) -> bytes:
    """Pack a float vector into the raw byte format sqlite-vec expects."""
    return struct.pack(f"{len(vector)}f", *vector)


class EmbeddingMixin:
    """EmbeddingMixin."""

    @property
    def model(self):
        """Embedding model, loaded on first access (thread-safe)."""
        if self._model is None:
            with self._lock:
                # Double-check after acquiring lock.
                if self._model is None:
                    logger.info("loading embedding model %s", self.model_name)
                    model = self._make_model()
                    self._tokenizer = self._make_tokenizer(model)
                    # Publish after tokenizer is ready so other threads see both.
                    self._model = model
                    logger.info("embedding model ready")
        return self._model

    def _make_model(self):
        """Build the embedding model; tests override this with a light fake."""
        from fastembed import TextEmbedding

        return TextEmbedding(model_name=self.model_name)

    def _make_tokenizer(self, model):
        """Build the counting tokenizer for a model."""
        return self._build_counting_tokenizer(model.model.tokenizer)

    def _make_reranker(self):
        """Build the cross-encoder; tests override this."""
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        return TextCrossEncoder(model_name=RERANK_MODEL_NAME)

    @property
    def reranker(self):
        """Cross-encoder, loaded on first access; None if it cannot load."""
        if self._reranker is None and not self._reranker_failed:
            with self._lock:
                if self._reranker is None and not self._reranker_failed:
                    try:
                        logger.info("loading reranker %s", RERANK_MODEL_NAME)
                        self._reranker = self._make_reranker()
                        logger.info("reranker ready")
                    except Exception as exc:  # noqa: BLE001 - degrade, never fail search
                        self._reranker_failed = True
                        logger.warning("reranker unavailable, using fused order: %s", exc)
        return self._reranker

    @staticmethod
    def _build_counting_tokenizer(model_tokenizer):
        """Return an independent tokenizer with truncation disabled.

        The model's own tokenizer truncates at MODEL_MAX_TOKENS, which is
        correct for inference but wrong for measurement: encoding a 3,000-token
        section would report 512 and expose only the first 512 offsets, so
        windowing over it would silently discard the rest of the section.

        Mutating the shared instance would change inference behaviour, so this
        round-trips through a serialized copy instead.
        """
        from tokenizers import Tokenizer

        counting = Tokenizer.from_str(model_tokenizer.to_str())
        counting.no_truncation()
        counting.no_padding()
        return counting

    @property
    def tokenizer(self):
        """Non-truncating tokenizer used for counting and windowing."""
        if self._tokenizer is None:
            _ = self.model  # triggers load, which sets _tokenizer
        return self._tokenizer
