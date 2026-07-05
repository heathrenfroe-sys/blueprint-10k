import json
import os
import re
import time
import requests
from bs4 import BeautifulSoup
from mcp.server.fastmcp import FastMCP

HEADERS = {"User-Agent": "Heath Renfroe Research heath.renfroe081202@gmail.com"}
_CIK_CACHE: dict[str, str] = {}


def _ticker_to_cik(ticker: str) -> str:
    ticker = ticker.upper()
    if ticker in _CIK_CACHE:
        return _CIK_CACHE[ticker]
    r = requests.get(
        "https://www.sec.gov/files/company_tickers.json",
        headers=HEADERS, timeout=15
    )
    r.raise_for_status()
    for entry in r.json().values():
        if entry["ticker"].upper() == ticker:
            cik = str(entry["cik_str"]).zfill(10)
            _CIK_CACHE[ticker] = cik
            return cik
    raise ValueError(f"Ticker '{ticker}' not found in SEC EDGAR")


def _latest_accession(cik: str, form_type: str) -> tuple[str, str, str]:
    """Return (accession_number, filing_date, primary_doc) for the most recent filing."""
    r = requests.get(
        f"https://data.sec.gov/submissions/CIK{cik}.json",
        headers=HEADERS, timeout=15
    )
    r.raise_for_status()
    data = r.json()
    filings = data["filings"]["recent"]
    forms = filings["form"]
    accessions = filings["accessionNumber"]
    dates = filings["filingDate"]
    primary_docs = filings.get("primaryDocument", [""] * len(forms))
    for form, acc, date, pdoc in zip(forms, accessions, dates, primary_docs):
        if form == form_type:
            return acc, date, pdoc
    raise ValueError(f"No {form_type} found for CIK {cik}")


def _fetch_filing_text(cik: str, accession: str, primary_doc: str = "") -> str:
    """Fetch the primary 10-K document. Uses primaryDocument filename when available."""
    acc_clean = accession.replace("-", "")
    cik_int = int(cik)
    base = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_clean}"

    # Fast path: submissions API gave us the filename directly
    if primary_doc and primary_doc.endswith((".htm", ".html")):
        doc_url = f"{base}/{primary_doc}"
        r = requests.get(doc_url, headers=HEADERS, timeout=60)
        r.encoding = "utf-8"
        if r.ok and len(r.text) > 1000:
            return r.text

    # Fallback: parse the filing index page to find the main document
    index_url = f"{base}/{accession}-index.htm"
    r = requests.get(index_url, headers=HEADERS, timeout=20)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    # EDGAR index tables: Seq | Description | Document | Type | Size
    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) < 4:
            continue
        doc_type = cells[3].get_text(strip=True)
        href_tag = cells[2].find("a", href=True)
        if not href_tag:
            continue
        href = href_tag["href"]
        if doc_type in ("10-K", "10-K/A") and href.endswith((".htm", ".html")):
            doc_url = "https://www.sec.gov" + href
            time.sleep(0.15)
            doc_r = requests.get(doc_url, headers=HEADERS, timeout=60)
            doc_r.encoding = "utf-8"
            if doc_r.ok and len(doc_r.text) > 1000:
                return doc_r.text

    # Last resort: first large .htm file in the index
    for a in soup.find_all("a", href=True):
        if a["href"].endswith((".htm", ".html")):
            doc_url = "https://www.sec.gov" + a["href"]
            doc_r = requests.get(doc_url, headers=HEADERS, timeout=60)
            doc_r.encoding = "utf-8"
            if doc_r.ok and len(doc_r.text) > 1000:
                return doc_r.text

    raise ValueError("Could not locate primary document in filing index")


def _table_to_text(table) -> str:
    """Convert an HTML table to readable pipe-delimited text so financial numbers survive."""
    rows = []
    for tr in table.find_all("tr"):
        cells = [td.get_text(separator=" ", strip=True) for td in tr.find_all(["td", "th"])]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def _clean(raw_html: str) -> str:
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    # Convert tables to text before stripping tags so financial numbers are preserved
    for table in soup.find_all("table"):
        table.replace_with(soup.new_string("\n" + _table_to_text(table) + "\n"))
    text = soup.get_text(separator="\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


# Item boundary patterns — word-boundary anchored so "Item 7" doesn't match "Item 7A"
_ITEM_RE = {
    "1A": re.compile(r"(?im)^\s*item\s+1a\b"),
    "7":  re.compile(r"(?im)^\s*item\s+7\b"),
    "8":  re.compile(r"(?im)^\s*item\s+8\b"),
    "9":  re.compile(r"(?im)^\s*item\s+9\b"),
}

_TOC_MIN_CHARS = 2000  # anything shorter is a table-of-contents entry, not real content


def _extract_item(text: str, start_key: str, end_key: str) -> str:
    start_re = _ITEM_RE.get(start_key)
    end_re = _ITEM_RE.get(end_key)
    if not start_re:
        return ""

    # Iterate over ALL occurrences of the start pattern; skip TOC hits
    for start_m in start_re.finditer(text):
        start = start_m.start()
        if end_re:
            end_m = end_re.search(text, start + 500)
            end = end_m.start() if end_m else len(text)
        else:
            end = len(text)
        content = text[start:end].strip()
        if len(content) >= _TOC_MIN_CHARS:
            return content

    return ""  # all matches were TOC stubs


FILINGS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "filings")


def _write_filing_artifacts(ticker: str, accession: str, filing_date: str,
                            item_1a: str, item_7: str, item_8: str,
                            filing_url: str) -> dict:
    """Write each item to its own file in filings/{ticker}_{accession}/."""
    os.makedirs(FILINGS_DIR, exist_ok=True)
    folder_name = f"{ticker.upper()}_{accession}"
    folder = os.path.join(FILINGS_DIR, folder_name)
    os.makedirs(folder, exist_ok=True)

    paths = {}
    for name, content in [("item_1a", item_1a), ("item_7", item_7), ("item_8", item_8)]:
        p = os.path.join(folder, f"{name}.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(content or f"[{name} not found]")
        paths[f"{name}_path"] = p
        paths[f"{name}_chars"] = len(content or "")

    metadata = {
        "ticker": ticker.upper(),
        "accession": accession,
        "filing_date": filing_date,
        "filing_url": filing_url,
        **paths,
    }
    meta_path = os.path.join(folder, "metadata.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    metadata["metadata_path"] = meta_path
    return metadata


def fetch_10k(ticker: str, form_type: str = "10-K") -> dict:
    cik = _ticker_to_cik(ticker)
    accession, filing_date, primary_doc = _latest_accession(cik, form_type)
    raw_html = _fetch_filing_text(cik, accession, primary_doc)
    text = _clean(raw_html)

    item_1a = _extract_item(text, "1A", "7")
    item_7 = _extract_item(text, "7", "8")
    item_8 = _extract_item(text, "8", "9")

    base_url = (
        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
        f"{accession.replace('-', '')}/{accession}-index.htm"
    )

    artifact = _write_filing_artifacts(ticker, accession, filing_date,
                                        item_1a, item_7, item_8, base_url)
    artifact["cik"] = cik
    artifact["full_text_length"] = len(text)
    return artifact


def clean_html(raw_html: str) -> str:
    return _clean(raw_html)


def _parse_edgar_url(url: str) -> tuple[str, str]:
    """
    Extract (cik, accession) from an EDGAR Archives URL.
    Supports formats:
      /Archives/edgar/data/789019/000078901924000012/...
      /Archives/edgar/data/789019/000078901924000012-index.htm
    """
    m = re.search(r"/Archives/edgar/data/(\d+)/(\d{18})", url)
    if not m:
        m = re.search(r"/Archives/edgar/data/(\d+)/([0-9-]{20})", url)
    if not m:
        raise ValueError(f"Cannot parse CIK/accession from URL: {url}")
    cik_raw = m.group(1)
    acc_raw = m.group(2).replace("-", "")
    cik = cik_raw.zfill(10)
    accession = f"{acc_raw[:10]}-{acc_raw[10:12]}-{acc_raw[12:]}"
    return cik, accession


def register_edgar_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_sec_edgar_fetch(ticker: str, form_type: str = "10-K") -> dict:
        """
        Fetch the most recent SEC EDGAR 10-K for a ticker.
        Returns cleaned text for Item 1A (Risk Factors), Item 7 (MD&A), Item 8 (Financial Statements).
        Retries on rate-limit with exponential backoff.
        """
        last_err = None
        for attempt in range(5):
            try:
                return fetch_10k(ticker, form_type)
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code == 429:
                    wait = 2 ** attempt
                    time.sleep(wait)
                    last_err = e
                else:
                    raise
        raise RuntimeError(f"EDGAR rate-limited after 5 attempts: {last_err}")

    @mcp.tool()
    def mcp_edgar_fetch_by_url(url: str) -> dict:
        """
        Fetch a specific SEC EDGAR 10-K by pasting any EDGAR URL.
        Parses CIK + accession number from the URL automatically.
        Use this when the user provides a direct filing URL instead of a ticker.
        Returns the same schema as mcp_sec_edgar_fetch.
        """
        cik, accession = _parse_edgar_url(url)
        raw_html = _fetch_filing_text(cik, accession)
        text = _clean(raw_html)
        item_1a = _extract_item(text, "1A", "7")
        item_7 = _extract_item(text, "7", "8")
        item_8 = _extract_item(text, "8", "9")
        base_url = (
            f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
            f"{accession.replace('-', '')}/{accession}-index.htm"
        )
        artifact = _write_filing_artifacts(
            f"CIK{cik}", accession, None, item_1a, item_7, item_8, base_url
        )
        artifact["cik"] = cik
        artifact["full_text_length"] = len(text)
        return artifact

    @mcp.tool()
    def mcp_clean_html(raw_html: str) -> str:
        """
        Strip HTML/JS/CSS from a raw EDGAR document and return plain text.
        Always run this before passing EDGAR content to any agent.
        """
        return clean_html(raw_html)
