"""
ForecastX cross-validation bridge via xlwings (Excel COM automation).
Requires: xlwings, Microsoft Excel, and ForecastX add-in installed.
Place a pre-built ForecastX template at the path below before activating.

Template setup (one-time):
  1. Open Excel, install ForecastX add-in
  2. Create a sheet named 'Input' with:
     - Column A: historical data values (starting A2)
     - Cell B1: method string
     - Cell C1: horizon integer
  3. Create a sheet named 'Output' with ForecastX forecast formula in D2:D(horizon+1)
  4. Save as: C:\\Claude.md\\blueprint_mcp\\forecastx_template.xlsx
"""
from mcp.server.fastmcp import FastMCP

TEMPLATE_PATH = r"C:\Claude.md\blueprint_mcp\forecastx_template.xlsx"
_STUB_NOTICE = (
    "ForecastX bridge not yet active. "
    "Build the Excel template and set up xlwings before enabling. "
    "See tools/forecastx.py for setup instructions."
)


def run_forecastx(historical_data: list[float], method: str, horizon: int) -> dict:
    try:
        import xlwings as xw
    except ImportError:
        return {"error": "xlwings not installed. Run: pip install xlwings", "tool": "ForecastX"}

    import pathlib
    if not pathlib.Path(TEMPLATE_PATH).exists():
        return {"error": _STUB_NOTICE, "tool": "ForecastX"}

    try:
        app = xw.App(visible=False)
        wb = app.books.open(TEMPLATE_PATH)
        try:
            inp = wb.sheets["Input"]
            out = wb.sheets["Output"]
            inp.range("A2").value = [[v] for v in historical_data]
            inp.range("B1").value = method
            inp.range("C1").value = horizon
            app.calculate()
            forecast_raw = out.range(f"D2:D{horizon + 1}").value
            forecast = [round(float(v), 2) for v in forecast_raw if v is not None]
        finally:
            wb.close()
            app.quit()
        return {
            "method": method,
            "forecast": forecast,
            "tool": "ForecastX",
            "template": TEMPLATE_PATH,
        }
    except Exception as e:
        return {"error": str(e), "tool": "ForecastX"}


def register_forecastx_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_forecastx_run(
        historical_data: list, method: str, horizon: int = 3
    ) -> dict:
        """
        Run a ForecastX forecast for parallel cross-validation against Python statsmodels.
        historical_data: list of historical revenue values (oldest first).
        method: method string passed to ForecastX template (e.g. 'Automatic').
        horizon: number of periods to forecast.
        Returns {forecast: [float], tool: 'ForecastX'} or {error: str} if not configured.
        Validator Agent flags divergence >15% between this and mcp_run_econometrics.
        """
        return run_forecastx(historical_data, method, horizon)
