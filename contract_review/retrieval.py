"""Small BM25 baseline; deterministic, no embeddings and no model calls."""
import math
import re
from collections import Counter

QUERIES = {
    "Governing Law": "governed construed interpreted laws law jurisdiction state",
    "Renewal Term": "renew renewal renewed automatically successive extension term year month",
    "Notice Period To Terminate Renewal": "renew renewal notice prior days terminate expiration nonrenewal",
}


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.counts = [Counter(tokens(c["text"])) for c in chunks]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = sum(self.lengths) / max(1, len(chunks))
        self.df = Counter(word for c in self.counts for word in c)

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        ranked = []
        for chunk, counts, length in zip(self.chunks, self.counts, self.lengths):
            score = 0.0
            for word in set(tokens(query)):
                freq = counts[word]
                if freq:
                    idf = math.log(1 + (len(self.chunks) - self.df[word] + .5) / (self.df[word] + .5))
                    score += idf * freq * 2.5 / (freq + 1.5 * (.25 + .75 * length / self.average))
            if score > 0:
                ranked.append({**chunk, "score": score})
        return sorted(ranked, key=lambda c: (-c["score"], c["chunk_id"]))[:top_k]
