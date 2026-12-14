"""Extractive complaint summarisation.

The summary is built *only* from sentences the citizen actually wrote
(TextRank over a TF-IDF sentence similarity graph). It therefore cannot invent
facts, and it works for any language the citizen types in.
"""

from __future__ import annotations

import logging
import math
import re

import numpy as np
from django.conf import settings
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ai_services.text import STOPWORDS, extract_signals, normalise, split_sentences

logger = logging.getLogger("civicmind.ai")

MAX_SENTENCES = 3
TITLE_TERM_WEIGHT = 0.35
SIGNAL_SENTENCE_BOOST = 0.15


def _finalise(text: str, max_chars: int) -> str:
    text = re.sub(r"\s+", " ", text).strip(" ,;:-")
    if len(text) > max_chars:
        cut = text[:max_chars]
        boundary = max(cut.rfind(". "), cut.rfind("; "), cut.rfind(", "))
        text = cut[: boundary + 1] if boundary > max_chars * 0.5 else cut
        text = text.rstrip(" ,;:-")
    if text and text[-1] not in ".!?":
        text += "."
    return text[:1].upper() + text[1:] if text else text


def _sentence_scores(sentences: list[str], title: str) -> list[float]:
    if len(sentences) == 1:
        return [1.0]
    vectorizer = TfidfVectorizer(
        stop_words=None, ngram_range=(1, 2), token_pattern=r"[^\s]+", sublinear_tf=True
    )
    try:
        matrix = vectorizer.fit_transform(sentences)
    except ValueError:
        return [1.0 / len(sentences)] * len(sentences)

    similarity = cosine_similarity(matrix)
    np.fill_diagonal(similarity, 0.0)
    # PageRank style power iteration over the sentence graph.
    scores = np.ones(len(sentences)) / len(sentences)
    damping = 0.85
    for _ in range(40):
        incoming = similarity @ scores
        column_sums = similarity.sum(axis=0)
        column_sums[column_sums == 0] = 1.0
        scores = (1 - damping) / len(sentences) + damping * (incoming / column_sums)
    scores = np.asarray(scores).ravel()

    title_terms = {token for token in normalise(title).split() if token not in STOPWORDS and len(token) > 2}
    adjusted = []
    for index, sentence in enumerate(sentences):
        boost = 0.0
        tokens = set(normalise(sentence).split())
        if title_terms:
            boost += TITLE_TERM_WEIGHT * (len(tokens & title_terms) / len(title_terms))
        signals = extract_signals(sentence)
        if signals["safety_term_count"] or signals["affected_people"]:
            boost += SIGNAL_SENTENCE_BOOST
        position_bonus = 0.1 if index == 0 else 0.0
        adjusted.append(float(scores[index]) + boost + position_bonus)
    return adjusted


def summarise(
    title: str,
    description: str,
    *,
    max_sentences: int | None = None,
    max_chars: int | None = None,
) -> dict:
    """Return a short, faithful summary plus provenance metadata."""
    max_sentences = max_sentences or settings.AI_SUMMARY_MAX_SENTENCES
    max_chars = max_chars or settings.AI_SUMMARY_MAX_CHARS

    description = (description or "").strip()
    if not description:
        return {
            "summary": _finalise(title, max_chars),
            "method": "title-only",
            "sentences_used": 0,
            "original_chars": 0,
            "summary_chars": len(title),
            "compression_ratio": 1.0,
            "keywords": [],
            "extractive": True,
        }

    sentences = split_sentences(description)
    if not sentences:
        sentences = [description]

    if len(sentences) <= max_sentences:
        chosen = sentences
    else:
        scores = _sentence_scores(sentences, title)
        top_indexes = sorted(
            sorted(range(len(sentences)), key=lambda i: scores[i], reverse=True)[:max_sentences]
        )
        chosen = [sentences[i] for i in top_indexes]

    raw = " ".join(chosen)
    summary = _finalise(raw, max_chars)

    try:
        vectorizer = TfidfVectorizer(
            stop_words=list(STOPWORDS), ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"[a-zA-Z][a-zA-Z\-]{2,}"
        )
        matrix = vectorizer.fit_transform([description])
        names = np.asarray(vectorizer.get_feature_names_out())
        values = matrix.toarray()[0]
        keywords = [str(names[i]) for i in np.argsort(values)[::-1][:8] if values[i] > 0]
    except ValueError:
        keywords = []

    return {
        "summary": summary,
        "method": "extractive-textrank",
        "sentences_used": len(chosen),
        "sentences_available": len(sentences),
        "original_chars": len(description),
        "summary_chars": len(summary),
        "compression_ratio": round(len(summary) / max(1, len(description)), 3),
        "keywords": keywords,
        "extractive": True,
    }


class SummarizerService:
    """Stateless facade (kept as a service for a uniform AI service layer)."""

    @staticmethod
    def summarize(title: str, description: str, **kwargs) -> dict:
        result = summarise(title, description, **kwargs)
        logger.debug(
            "Summarised %s chars -> %s chars (%s)",
            result["original_chars"],
            result["summary_chars"],
            result["method"],
        )
        return result

    @staticmethod
    def estimate_quality(original: str, summary: str) -> dict:
        """Objective, reproducible quality proxies (no human judgement claims)."""
        original_tokens = set(normalise(original).split())
        summary_tokens = set(normalise(summary).split())
        coverage = len(summary_tokens & original_tokens) / max(1, len(summary_tokens))
        return {
            "faithfulness": round(coverage, 3),
            "compression": round(len(summary) / max(1, len(original)), 3),
            "non_empty": bool(summary.strip()),
            "sentence_count": max(1, len(split_sentences(summary))) if summary else 0,
        }


def rouge_l(reference: str, candidate: str) -> float:
    """Longest common subsequence F1 - used by the evaluation command."""
    ref = normalise(reference).split()
    cand = normalise(candidate).split()
    if not ref or not cand:
        return 0.0
    table = [[0] * (len(cand) + 1) for _ in range(len(ref) + 1)]
    for i in range(1, len(ref) + 1):
        for j in range(1, len(cand) + 1):
            table[i][j] = (
                table[i - 1][j - 1] + 1
                if ref[i - 1] == cand[j - 1]
                else max(table[i - 1][j], table[i][j - 1])
            )
    lcs = table[-1][-1]
    precision = lcs / len(cand)
    recall = lcs / len(ref)
    if precision + recall == 0:
        return 0.0
    return round(2 * precision * recall / (precision + recall), 3)


__all__ = ["summarise", "SummarizerService", "rouge_l", "math"]
