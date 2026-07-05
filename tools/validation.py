from typing import Optional
from pydantic import BaseModel, field_validator
from mcp.server.fastmcp import FastMCP


class FinancialStatement(BaseModel):
    # Identity
    ticker: str
    fiscal_year: int
    currency: str = "USD"
    units: str = "millions"

    # Income statement
    revenue_current: float
    revenue_prior: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_income: Optional[float] = None
    ebit: Optional[float] = None
    ebitda: Optional[float] = None
    interest_expense: Optional[float] = None
    tax_expense: Optional[float] = None
    net_income: float

    # Balance sheet
    total_assets: float
    total_liabilities: float
    shareholders_equity: float
    total_debt: float
    cash: Optional[float] = None
    current_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    inventory: Optional[float] = None
    accounts_receivable: Optional[float] = None

    # Cash flow
    operating_cash_flow: float
    capex: float
    da: Optional[float] = None
    nwc_change: Optional[float] = None
    free_cash_flow_reported: Optional[float] = None

    # Other
    diluted_shares: Optional[float] = None
    effective_tax_rate: Optional[float] = None

    # Audit fields
    data_gaps: list[str] = []
    assumptions: list[str] = []
    restatements: list[str] = []

    @field_validator("effective_tax_rate")
    @classmethod
    def tax_rate_range(cls, v):
        if v is not None and not (0.0 <= v <= 1.0):
            raise ValueError("effective_tax_rate must be between 0 and 1")
        return v

    @field_validator("fiscal_year")
    @classmethod
    def year_range(cls, v):
        if not (1990 <= v <= 2100):
            raise ValueError("fiscal_year out of reasonable range")
        return v


SCHEMA_REGISTRY: dict[str, type[BaseModel]] = {
    "FinancialStatement": FinancialStatement,
}


def _chunk_by_tokens(text: str, max_tokens: int) -> list[str]:
    """
    Approximate token-based chunking (1 token ≈ 4 chars).
    Splits on paragraph boundaries where possible.
    """
    max_chars = max_tokens * 4
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    paragraphs = text.split("\n\n")
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 2 <= max_chars:
            current += ("\n\n" if current else "") + para
        else:
            if current:
                chunks.append(current.strip())
            # If a single paragraph exceeds limit, hard-split it
            if len(para) > max_chars:
                for i in range(0, len(para), max_chars):
                    chunks.append(para[i : i + max_chars])
                current = ""
            else:
                current = para
    if current:
        chunks.append(current.strip())
    return chunks


def register_validation_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_validate_json_schema(data: dict, schema: str = "FinancialStatement") -> dict:
        """
        Validate a dict against a registered Pydantic schema.
        schema: 'FinancialStatement' (only option currently).
        Returns {is_valid, errors, validated_data}.
        On success, validated_data contains the model with defaults applied.
        """
        model_cls = SCHEMA_REGISTRY.get(schema)
        if model_cls is None:
            return {
                "is_valid": False,
                "errors": [f"Unknown schema '{schema}'. Available: {list(SCHEMA_REGISTRY)}"],
                "validated_data": None,
            }
        try:
            instance = model_cls(**data)
            return {
                "is_valid": True,
                "errors": [],
                "validated_data": instance.model_dump(),
            }
        except Exception as e:
            return {
                "is_valid": False,
                "errors": [str(e)],
                "validated_data": None,
            }

    @mcp.tool()
    def mcp_chunk_text(text: str, max_tokens: int = 6000) -> dict:
        """
        Split a long document into chunks that fit within an LLM context window.
        max_tokens: approximate token budget per chunk (default 6000 ≈ 24 000 chars).
        Returns {chunk_count, chunks: [str]}.
        Splits on paragraph boundaries where possible to preserve coherence.
        """
        chunks = _chunk_by_tokens(text, max_tokens)
        return {
            "chunk_count": len(chunks),
            "max_tokens_per_chunk": max_tokens,
            "chunks": chunks,
        }
