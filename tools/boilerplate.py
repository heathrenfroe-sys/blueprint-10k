"""
Boilerplate filter for 10-K Risk Factor sections.
Scores each sentence against a corpus of standard SEC filing boilerplate using
Jaccard similarity on word sets. Sentences above the threshold are flagged as
boilerplate so the Risk Analyst can focus on novel, material risks.
"""
import re
from mcp.server.fastmcp import FastMCP

# Standard phrases that appear in nearly every 10-K — assembled from common filings.
# Extend this corpus over time as you review more filings.
BOILERPLATE_CORPUS: list[frozenset[str]] = [frozenset(s.lower().split()) for s in [
    "this annual report on form 10-k contains forward-looking statements within the meaning of the private securities litigation reform act",
    "forward-looking statements involve known and unknown risks uncertainties and other factors that may cause actual results to differ materially",
    "we cannot assure you that any of our forward-looking statements will prove to be correct",
    "competition in our industry is intense and we may not be able to compete successfully",
    "we operate in highly competitive markets and face competition from companies that may have greater resources",
    "our business could be adversely affected by general economic conditions including inflation interest rates and recessionary pressures",
    "our results of operations may fluctuate significantly from quarter to quarter and from year to year",
    "we may not be able to attract and retain qualified personnel",
    "the loss of key personnel could have a material adverse effect on our business",
    "we are subject to extensive government regulation and failure to comply could harm our business",
    "changes in laws and regulations could adversely affect our business",
    "we are subject to risks associated with our international operations including foreign currency fluctuations",
    "we may be subject to claims of intellectual property infringement",
    "our intellectual property rights may not adequately protect our business",
    "we may be unable to protect our proprietary technology and intellectual property rights",
    "we may be unable to successfully integrate future acquisitions",
    "acquisitions involve numerous risks including difficulties in integrating operations",
    "our debt obligations may limit our operating flexibility",
    "we have incurred significant debt and our debt service obligations may harm our financial condition",
    "we are subject to cybersecurity risks and data breaches could harm our reputation",
    "a breach of our information technology systems could adversely affect our business",
    "natural disasters and other catastrophic events could disrupt our operations",
    "climate change and related regulations may adversely affect our business",
    "our stock price may be volatile and could decline significantly",
    "we do not intend to pay dividends on our common stock for the foreseeable future",
    "our certificate of incorporation and bylaws contain provisions that could discourage takeover attempts",
    "we may be subject to securities class action litigation which could be costly and time-consuming",
    "we may need additional capital in the future and such capital may not be available on acceptable terms",
    "we may be unable to successfully implement our growth strategy",
    "our business depends on continued growth of the internet and related technologies",
    "we may be unable to manage our growth effectively",
]]

_THRESHOLD = 0.35  # Jaccard similarity above this → boilerplate


def _tokenize(sentence: str) -> frozenset[str]:
    words = re.findall(r"\b[a-z]{3,}\b", sentence.lower())
    return frozenset(words)


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _split_sentences(text: str) -> list[str]:
    # Simple sentence splitter — handles most 10-K prose
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
    return [p.strip() for p in parts if len(p.strip()) > 30]


def filter_boilerplate(text: str) -> dict:
    sentences = _split_sentences(text)
    boilerplate: list[dict] = []
    novel: list[str] = []

    for sent in sentences:
        tokens = _tokenize(sent)
        max_sim = max((_jaccard(tokens, corpus_item) for corpus_item in BOILERPLATE_CORPUS), default=0.0)
        if max_sim >= _THRESHOLD:
            boilerplate.append({"sentence": sent, "similarity": round(max_sim, 3)})
        else:
            novel.append(sent)

    return {
        "total_sentences": len(sentences),
        "boilerplate_count": len(boilerplate),
        "novel_count": len(novel),
        "boilerplate_ratio": round(len(boilerplate) / max(len(sentences), 1), 3),
        "novel_sentences": novel,
        "boilerplate_sentences": boilerplate,
    }


def register_boilerplate_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_boilerplate_filter(text: str) -> dict:
        """
        Score each sentence in a 10-K Item 1A section against a corpus of standard
        SEC filing boilerplate using Jaccard word-set similarity.
        Returns novel_sentences (for the Risk Analyst) and boilerplate_sentences (to skip).
        Threshold: Jaccard >= 0.35 → boilerplate.
        Extend BOILERPLATE_CORPUS in tools/boilerplate.py as you review more filings.
        """
        return filter_boilerplate(text)
