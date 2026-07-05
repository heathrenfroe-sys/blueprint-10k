from mcp.server.fastmcp import FastMCP


def compute_fcf(ebit: float, tax_rate: float, da: float,
                capex: float, nwc_change: float) -> dict:
    """EBIT(1-t) + D&A - CapEx - ΔNWC. All inputs in same currency units."""
    nopat = ebit * (1 - tax_rate)
    fcf = nopat + da - capex - nwc_change
    return {
        "fcf": round(fcf, 2),
        "nopat": round(nopat, 2),
        "components": {
            "ebit": ebit,
            "tax_shield": round(ebit * tax_rate, 2),
            "da_addback": da,
            "capex": capex,
            "nwc_change": nwc_change,
        },
        "formula": "EBIT(1-t) + D&A - CapEx - ΔNWC",
    }


def register_fcf_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_compute_fcf(
        ebit: float,
        tax_rate: float,
        da: float,
        capex: float,
        nwc_change: float,
    ) -> dict:
        """
        Compute Free Cash Flow: EBIT(1-t) + D&A - CapEx - ΔNWC.
        All values in same currency units (e.g. USD millions).
        nwc_change: positive = NWC increased (cash outflow), negative = NWC decreased.
        capex: positive number (will be subtracted).
        """
        return compute_fcf(ebit, tax_rate, da, capex, nwc_change)
