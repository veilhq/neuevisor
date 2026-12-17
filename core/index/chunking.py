"""Token counting and document chunking."""
from core.index.constants import CONTEXT_PREFIX_BUDGET, FRAGMENT_MERGE_BUDGET_TOKENS, FRAGMENT_TOKENS, MERGE_BUDGET_TOKENS, MIN_CHUNK_TOKENS, MODEL_MAX_TOKENS, OVERLAP_TOKENS, TARGET_BODY_TOKENS
from core.index.corpus import split_h2_sections, strip_metadata_block



class ChunkingMixin:
    """ChunkingMixin."""

    def count_tokens(self, text: str) -> int:
        if not text.strip():
            return 0
        return len(self.tokenizer.encode(text, add_special_tokens=False).ids)

    def _truncate_to_tokens(self, text: str, max_tokens: int) -> str:
        enc = self.tokenizer.encode(text, add_special_tokens=False)
        if len(enc.ids) <= max_tokens:
            return text
        end_char = enc.offsets[max_tokens - 1][1]
        return text[:end_char]

    def _token_windows(self, text: str, target: int, overlap: int) -> list[str]:
        """Split text into overlapping windows at exact token boundaries."""
        enc = self.tokenizer.encode(text, add_special_tokens=False)
        offsets = enc.offsets
        n = len(offsets)
        if n <= target:
            return [text]

        stride = max(1, target - overlap)
        windows = []
        start = 0
        while start < n:
            end = min(start + target, n)
            char_start = offsets[start][0]
            char_end = offsets[end - 1][1]
            piece = text[char_start:char_end].strip()
            if piece:
                windows.append(piece)
            if end >= n:
                break
            start += stride
        return windows

    def chunk_document(self, md_text: str) -> list[tuple[str | None, str]]:
        """Split a document into (section_heading, chunk_text) pairs.

        Structure-aware: splits on `## ` headings, which map to hyperspace's
        document conventions. Oversized sections are sub-split at token
        boundaries with overlap; undersized ones are merged forward so no
        standalone fragment falls below MIN_CHUNK_TOKENS.
        """
        body = strip_metadata_block(md_text)
        if not body.strip():
            return []

        # Short documents stay whole - splitting a self-contained doc into
        # fragments is a net loss.
        if self.count_tokens(body) <= TARGET_BODY_TOKENS:
            return [(None, body)]

        raw: list[tuple[str | None, str]] = []
        for heading, text in split_h2_sections(body):
            if not text.strip():
                continue
            if self.count_tokens(text) > TARGET_BODY_TOKENS:
                for window in self._token_windows(
                    text, TARGET_BODY_TOKENS, OVERLAP_TOKENS
                ):
                    raw.append((heading, window))
            else:
                raw.append((heading, text))

        return self._merge_small(raw)

    def _merge_small(
        self, chunks: list[tuple[str | None, str]]
    ) -> list[tuple[str | None, str]]:
        """Fold undersized sections into neighbours.

        A complete-but-short `## ` section is not the pathological case the
        200-token floor guards against - that was mid-sentence fragments. Still,
        packing short sections together gives the embedding more to work with.
        Tries forward accumulation first, then folds backward into the previous
        chunk, and only emits a short chunk standalone when neither fits.
        """
        if not chunks:
            return []

        out: list[tuple[str | None, str]] = []
        buf: tuple[str | None, str] | None = None

        def budget_for(candidate_text: str) -> int:
            """Fragments get a relaxed ceiling so they always find a home."""
            if self.count_tokens(candidate_text) < FRAGMENT_TOKENS:
                return FRAGMENT_MERGE_BUDGET_TOKENS
            return MERGE_BUDGET_TOKENS

        def fold_backward(candidate: tuple[str | None, str]) -> bool:
            if not out:
                return False
            prev_heading, prev_text = out[-1]
            combined = f"{prev_text}\n\n{candidate[1]}".strip()
            if self.count_tokens(combined) <= budget_for(candidate[1]):
                out[-1] = (prev_heading, combined)
                return True
            return False

        for heading, text in chunks:
            size = self.count_tokens(text)

            if buf is None:
                if size >= MIN_CHUNK_TOKENS:
                    out.append((heading, text))
                else:
                    buf = (heading, text)
                continue

            combined = f"{buf[1]}\n\n{text}".strip()
            if self.count_tokens(combined) <= budget_for(buf[1]):
                buf = (buf[0] or heading, combined)
                if self.count_tokens(buf[1]) >= MIN_CHUNK_TOKENS:
                    out.append(buf)
                    buf = None
                continue

            # Forward merge would overflow. Try backward before giving up.
            if not fold_backward(buf):
                out.append(buf)
            buf = None

            if size >= MIN_CHUNK_TOKENS:
                out.append((heading, text))
            else:
                buf = (heading, text)

        if buf is not None and not fold_backward(buf):
            out.append(buf)

        return out

    def _build_embed_text(
        self, title: str, section: str | None, body: str, work_id: str | None = None
    ) -> str:
        """Prepend structural context, then hard-clamp to the model's limit.

        Carrying the title and section heading into the embedded text is the
        cheap form of contextual retrieval - an isolated chunk like "the third
        requirement" is meaningless without knowing which document and section
        it came from. This is document structure, distinct from the header
        metadata that decision #9 keeps out of embeddings.

        The work item ID is included because it is an identifier, not a label:
        without it, searching "WI-N" cannot find the document whose ID is
        WI-N, since metadata stripping removes the `- ID:` line.
        """
        parts = [p for p in (work_id, title) if p]
        prefix = " \u2014 ".join(parts)
        if section:
            prefix = f"{prefix} - {section}" if prefix else section
        prefix = self._truncate_to_tokens(prefix, CONTEXT_PREFIX_BUDGET)

        text = f"{prefix}\n\n{body}".strip() if prefix else body
        # Guarantee no silent truncation by the model.
        return self._truncate_to_tokens(text, MODEL_MAX_TOKENS)
