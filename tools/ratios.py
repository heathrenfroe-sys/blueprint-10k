from pydantic import BaseModel
from mcp.server.fastmcp import FastMCP


class FinancialInputs(BaseModel):
    # Income statement
    revenue: float
    gross_profit: float
    ebitda: float
    net_income: float
    interest_expense: float

    # Balance sheet
    total_assets: float
    total_equity: float
    total_debt: float
    current_assets: float
    current_liabilities: float
    inventory: float
    cash_and_equivalents: float

    # Cash flow
    operating_cash_flow: float
    capex: float  # positive number; FCF = OCF - capex


def _safe_divide(numerator: float, denominator: float) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def compute_ratios(d: FinancialInputs) -> dict:
    fcf = d.operating_cash_flow - d.capex

    # Liquidity
    current_ratio = _safe_divide(d.current_assets, d.current_liabilities)
    quick_ratio = _safe_divide(
        d.current_assets - d.inventory, d.current_liabilities
    )

    # Profitability
    gross_margin = _safe_divide(d.gross_profit, d.revenue)
    ebitda_margin = _safe_divide(d.ebitda, d.revenue)
    net_margin = _safe_divide(d.net_income, d.revenue)
    roe = _safe_divide(d.net_income, d.total_equity)
    roa = _safe_divide(d.net_income, d.total_assets)

    # Leverage
    debt_to_equity = _safe_divide(d.total_debt, d.total_equity)
    interest_coverage = _safe_divide(d.ebitda, d.interest_expense)

    # Efficiency
    asset_turnover = _safe_divide(d.revenue, d.total_assets)
    inventory_turnover = _safe_divide(d.revenue, d.inventory) if d.inventory > 0 else None

    # DuPont decomposition: ROE = Net Margin × Asset Turnover × Equity Multiplier
    equity_multiplier = _safe_divide(d.total_assets, d.total_equity)
    dupont_roe = (
        round(net_margin * asset_turnover * equity_multiplier, 4)
        if all(v is not None for v in [net_margin, asset_turnover, equity_multiplier])
        else None
    )

    return {
        "free_cash_flow": round(fcf, 2),
        "liquidity": {
            "current_ratio": current_ratio,
            "quick_ratio": quick_ratio,
        },
        "profitability": {
            "gross_margin": gross_margin,
            "ebitda_margin": ebitda_margin,
            "net_margin": net_margin,
            "roe": roe,
            "roa": roa,
        },
        "leverage": {
            "debt_to_equity": debt_to_equity,
            "interest_coverage": interest_coverage,
        },
        "efficiency": {
            "asset_turnover": asset_turnover,
            "inventory_turnover": inventory_turnover,
        },
        "dupont": {
            "net_margin": net_margin,
            "asset_turnover": asset_turnover,
            "equity_multiplier": equity_multiplier,
            "roe_dupont": dupont_roe,
        },
    }


def register_ratio_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_compute_ratios(
        revenue: float,
        gross_profit: float,
        ebitda: float,
        net_income: float,
        interest_expense: float,
        total_assets: float,
        total_equity: float,
        total_debt: float,
        current_assets: float,
        current_liabilities: float,
        inventory: float,
        cash_and_equivalents: float,
        operating_cash_flow: float,
        capex: float,
    ) -> dict:
        """
        Compute 11 financial ratios + DuPont decomposition + Free Cash Flow
        from raw 10-K line items. All inputs in same currency units (e.g. USD millions).
        """
        inputs = FinancialInputs(
            revenue=revenue,
            gross_profit=gross_profit,
            ebitda=ebitda,
            net_income=net_income,
            interest_expense=interest_expense,
            total_assets=total_assets,
            total_equity=total_equity,
            total_debt=total_debt,
            current_assets=current_assets,
            current_liabilities=current_liabilities,
            inventory=inventory,
            cash_and_equivalents=cash_and_equivalents,
            operating_cash_flow=operating_cash_flow,
            capex=capex,
        )
        return compute_ratios(inputs)
