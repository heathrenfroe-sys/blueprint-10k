from mcp.server.fastmcp import FastMCP
from tools.market_data import register_market_data_tools
from tools.ratios import register_ratio_tools
from tools.fcf import register_fcf_tools
from tools.options import register_options_tools
from tools.econometrics import register_econometrics_tools
from tools.edgar import register_edgar_tools
from tools.validation import register_validation_tools
from tools.news import register_news_tools
from tools.boilerplate import register_boilerplate_tools
from tools.output import register_output_tools
from tools.var import register_var_tools
from tools.forecastx import register_forecastx_tools
from tools.charts import register_chart_tools

mcp = FastMCP("blueprint-10k")

# Phase 1 & 2 — deterministic math (live)
register_market_data_tools(mcp)
register_ratio_tools(mcp)
register_fcf_tools(mcp)
register_options_tools(mcp)
register_econometrics_tools(mcp)

# Phase 3 — filing retrieval + schema validation
register_edgar_tools(mcp)
register_validation_tools(mcp)

# Phase 4 — risk analysis
register_boilerplate_tools(mcp)

# Phase 4b — news scout
register_news_tools(mcp)

# Phase 5 — output delivery
register_output_tools(mcp)

# Phase 6 — position sizing
register_var_tools(mcp)

# Phase 8 — ForecastX cross-validation (stub until template built)
register_forecastx_tools(mcp)

# Distribution project — chart cards
register_chart_tools(mcp)

if __name__ == "__main__":
    mcp.run()
