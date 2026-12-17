"""Model, chunking, ranking and storage constants for the vector index."""

import re
from config import INDEX_DB_FILE
from core.log import get_logger


logger = get_logger("index")


# ---------------------------------------------------------------------------
# Model + storage configuration (values verified against fastembed 0.8.0)
# ---------------------------------------------------------------------------

MODEL_NAME = "BAAI/bge-small-en-v1.5"


EMBEDDING_DIM = 384


# Documents are embedded one chunk per ONNX call. ONNX Runtime's CPU memory
# arena keeps its peak allocation for the life of the session, and that peak is
# set by the largest single inference: fastembed's default batch (256) pads
# every chunk of a document to the longest one and runs them together, so one
# large document permanently pins ~1.4 GB of arena. With one chunk per call the
# peak is bounded by a single 512-token sequence. Measured over a full-corpus
# pass: ~1.6 GB -> ~340 MB resident, throughput unchanged (~70 ms/chunk - the
# session already parallelizes inside each call), vectors identical (cosine
# >= 0.9999996). Disabling the arena instead bounds memory slightly lower but
# doubles embed time.
EMBED_BATCH_SIZE = 1


# The model's tokenizer reports max_length=512 with right-truncation. Text past
# that boundary is silently discarded from the embedding, so 512 is a hard
# ceiling, not a target. Body chunks aim lower to leave room for the context
# prefix (title + section heading) prepended before embedding.
MODEL_MAX_TOKENS = 512


TARGET_BODY_TOKENS = 400


CONTEXT_PREFIX_BUDGET = 60


# Sections below this are short enough that packing them with a neighbour helps.
# A complete-but-short `## ` section is still a coherent retrieval unit, so this
# is a preference, not an invariant - see FRAGMENT_TOKENS for the hard case.
MIN_CHUNK_TOKENS = 200


# Below this a chunk is a genuine fragment with too little signal to stand
# alone. The benchmark failure case was chunks averaging 43 tokens. These get a
# relaxed merge budget so they always find a home.
FRAGMENT_TOKENS = 100


# Ceiling for merge operations. Higher than TARGET_BODY_TOKENS so undersized
# sections have room to combine, still low enough that the context prefix keeps
# the total under MODEL_MAX_TOKENS.
MERGE_BUDGET_TOKENS = 430


# Relaxed ceiling used only to rescue a fragment. Absorbing 100 tokens into a
# full chunk beats leaving a 47-token orphan in the index.
FRAGMENT_MERGE_BUDGET_TOKENS = 470


# Overlap between sub-chunks of an oversized section (~19% of target, inside
# the 10-25% range the benchmarks converge on).
OVERLAP_TOKENS = 75


DB_PATH = INDEX_DB_FILE


# VACUUM is a full-file rewrite, so it runs on a cadence rather than every
# reindex: the cheap FTS merge + WAL checkpoint handle routine churn, and
# VACUUM only fires once accumulated row deletions since the last VACUUM cross
# this threshold. Keyed off deletions because tombstones from re-saved and
# removed documents are what actually bloat the main file. Tunable - set from
# the measured reclaim-per-VACUUM during verification.
VACUUM_DELETE_THRESHOLD = 500


# Per-save writes go through index_document/remove_document directly, never
# through reindex_changed, so a long-lived service would otherwise never
# compact between restarts. Standalone saves trigger the cheap compaction once
# this many chunk rows have been written or deleted since the last one - a few
# saves of a typical document. Measured cost of the cheap path is ~1 ms.
COMPACT_ROW_THRESHOLD = 50


# RRF constant. 60 is the value from the original Cormack et al. formulation
# and the de-facto default across implementations.
RRF_K = 60


# MMR relevance/diversity balance. Leans toward relevance.
MMR_LAMBDA = 0.7


# Recency boost ceiling - a document updated today scores this much higher than
# one untouched for RECENCY_HALFLIFE_DAYS. Deliberately small per decision #5.
RECENCY_BOOST = 0.15


RECENCY_HALFLIFE_DAYS = 90


# Cross-encoder rerank. Scores the top fused candidates against the query as a
# pair, which is far more precise than bi-encoder cosine. Small English
# MS MARCO model (~80 MB); its raw logit is squashed with a sigmoid to 0..1.
RERANK_MODEL_NAME = "Xenova/ms-marco-MiniLM-L-6-v2"


RERANK_TOP_N = 25


# Results whose normalized rerank score falls below this are flagged low
# confidence. Lowest floor in the eval sweep that flags every no-answer query.
RERANK_CONFIDENCE_FLOOR = 0.05


# Fallback floor on dense cosine similarity, used when the reranker is
# unavailable. Keyword-only hits (no similarity) are low confidence there.
SIMILARITY_CONFIDENCE_FLOOR = 0.5


# Bump when the FTS layout or chunk text changes. A mismatch with the stored
# value rebuilds the keyword index and forces the next reindex to re-embed.
SCHEMA_VERSION = 2


# bm25() column weights for fts_chunks(title, section, content).
FTS_BM25_WEIGHTS = (8.0, 4.0, 1.0)


# A bare ID, optionally introduced by a label such as "work item" or "story".
_WORK_ID_QUERY_RE = re.compile(
    r"^\s*(?:(?:work\s*item|work\s*story|item|story|ticket|task|id)\s*[:#]?\s*)?(WI-\d+)\s*$",
    re.IGNORECASE,
)
