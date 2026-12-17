"""Split page text into passages and rank them against a question with TF-IDF.

Why TF-IDF: it's fast, needs no API or GPU, and every score can be explained
("these words matched, and they are rare in the other passages").
"""

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Passage size: big enough to hold a fact with its context, small enough that the
# Writer and Critic prompts fit Groq's free-tier token limit. Shorter passages also
# make TF-IDF more precise, because each one is about fewer things.
CHUNK_WORDS = 120
OVERLAP_WORDS = 20   # overlap so a sentence cut at a boundary still appears whole in one passage


def chunk_text(text: str, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    """Split text into passages of `size` words, each sharing `overlap` words with the previous one."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    words = text.split()
    if not words:
        return []

    step = size - overlap
    chunks = []
    for start in range(0, len(words), step):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):  # this chunk reached the end of the text
            break
    return chunks


def rank_passages(query: str, passages: list[dict], top_k: int = 3) -> list[dict]:
    """Return the top_k passages most similar to `query`, best first.

    Each passage is a dict with at least a "text" key (e.g. {"source_id": 1, "text": ...}).
    The returned dicts are copies with an added "score" between 0 and 1.
    Passages that share no meaningful words with the query (score 0) are dropped.
    """
    if not passages:
        return []

    # Learn the vocabulary and word weights (IDF) from the passages themselves,
    # then put the query into the same vector space.
    vectorizer = TfidfVectorizer(stop_words="english")
    try:
        passage_vectors = vectorizer.fit_transform([p["text"] for p in passages])
    except ValueError:  # every passage was empty or only stop words
        return []
    query_vector = vectorizer.transform([query])

    scores = cosine_similarity(query_vector, passage_vectors)[0]
    ranked = sorted(zip(scores, range(len(passages))), key=lambda pair: pair[0], reverse=True)

    return [
        {**passages[i], "score": round(float(score), 4)}
        for score, i in ranked[:top_k]
        if score > 0
    ]


def limit_per_source(ranked: list[dict], top_k: int, max_per_source: int, key: str = "url") -> list[dict]:
    """Pick top_k passages from a best-first list, at most max_per_source from any one source.

    Without this, one long page that matches well can fill every slot, and the
    report ends up citing a single website. If there aren't enough other sources,
    the remaining slots are filled with the best leftovers, so we never return
    fewer passages than we could.
    """
    picked, leftovers = [], []
    per_source: dict[str, int] = {}
    for passage in ranked:
        source = passage[key]
        if per_source.get(source, 0) < max_per_source:
            picked.append(passage)
            per_source[source] = per_source.get(source, 0) + 1
        else:
            leftovers.append(passage)
        if len(picked) == top_k:
            return picked
    return picked + leftovers[: top_k - len(picked)]
