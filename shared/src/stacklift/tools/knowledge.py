"""Policy search: BM25 over markdown policy documents, split at their headings."""

import math
import re
from collections import Counter
from dataclasses import dataclass

from stacklift.envelope import ToolResult, ok
from stacklift.tools.args import ToolArgs

STOP_WORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "for",
        "from",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "my",
        "of",
        "on",
        "or",
        "our",
        "the",
        "this",
        "to",
        "was",
        "we",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
        "you",
        "your",
    ]
)


@dataclass(frozen=True)
class PolicyChunk:
    doc_id: str
    title: str
    section: str
    text: str


class PolicyIndex:
    K1 = 1.5
    B = 0.75

    def __init__(self, chunks: list[PolicyChunk]):
        self._chunks = chunks
        self._terms = [Counter(tokenize(f"{c.title} {c.section} {c.text}")) for c in chunks]
        self._average_length = sum(sum(t.values()) for t in self._terms) / max(len(chunks), 1)
        document_frequency = Counter(term for terms in self._terms for term in terms)
        self._idf = {
            term: math.log(1 + (len(chunks) - df + 0.5) / (df + 0.5))
            for term, df in document_frequency.items()
        }

    def search(self, query: str, top_k: int = 3) -> list[PolicyChunk]:
        query_terms = tokenize(query)
        scored = [(self._score(query_terms, i), i) for i in range(len(self._chunks))]
        ranked = sorted((pair for pair in scored if pair[0] > 0), reverse=True)
        return [self._chunks[i] for _, i in ranked[:top_k]]

    def _score(self, query_terms: list[str], index: int) -> float:
        terms = self._terms[index]
        length_ratio = sum(terms.values()) / self._average_length
        score = 0.0
        for term in query_terms:
            frequency = terms.get(term, 0)
            norm = frequency + self.K1 * (1 - self.B + self.B * length_ratio)
            score += self._idf.get(term, 0.0) * frequency * (self.K1 + 1) / norm
        return score


def search_policies(index: PolicyIndex, args: ToolArgs) -> ToolResult:
    top_k = min(max(args.integer("top_k", 3), 1), 5)
    hits = index.search(args.text("query"), top_k)
    message = (
        "Cite the doc_id of the policy you rely on."
        if hits
        else "No policy matches. Do not guess; offer to pass the question to staff."
    )
    return ok({"results": [hit.__dict__ for hit in hits]}, message)


def chunk_markdown(doc_id: str, markdown: str) -> list[PolicyChunk]:
    title, section, lines, chunks = doc_id, "Overview", [], []
    for line in markdown.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            chunks.extend(_chunk(doc_id, title, section, lines))
            section, lines = line[3:].strip(), []
        else:
            lines.append(line)
    chunks.extend(_chunk(doc_id, title, section, lines))
    return chunks


def tokenize(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOP_WORDS]


def _chunk(doc_id: str, title: str, section: str, lines: list[str]) -> list[PolicyChunk]:
    text = "\n".join(lines).strip()
    return [PolicyChunk(doc_id, title, section, text)] if text else []
