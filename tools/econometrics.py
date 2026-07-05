from typing import Literal
import numpy as np
from mcp.server.fastmcp import FastMCP


def _cagr_forecast(revenues: list[float], params: dict, horizon: int) -> dict:
    n = len(revenues)
    cagr = (revenues[-1] / revenues[0]) ** (1 / (n - 1)) - 1
    base_rate = cagr
    bear_rate = cagr * params.get("bear_cagr_mult", 0.4)
    bull_rate = cagr * params.get("bull_cagr_mult", 1.5)
    last = revenues[-1]
    return {
        "method": "cagr",
        "cagr": round(cagr, 6),
        "scenarios": {
            "bear": [round(last * (1 + bear_rate) ** i, 2) for i in range(1, horizon + 1)],
            "base": [round(last * (1 + base_rate) ** i, 2) for i in range(1, horizon + 1)],
            "bull": [round(last * (1 + bull_rate) ** i, 2) for i in range(1, horizon + 1)],
        },
    }


def _regression_forecast(revenues: list[float], params: dict, horizon: int) -> dict:
    x = np.arange(len(revenues), dtype=float)
    slope, intercept = np.polyfit(x, revenues, 1)
    last_x = len(revenues) - 1
    base = [round(intercept + slope * (last_x + i), 2) for i in range(1, horizon + 1)]
    bear_adj = params.get("bear_margin_adj", -0.1)
    bull_adj = params.get("bull_margin_adj", 0.1)
    return {
        "method": "regression",
        "slope": round(float(slope), 4),
        "intercept": round(float(intercept), 4),
        "scenarios": {
            "bear": [round(v * (1 + bear_adj), 2) for v in base],
            "base": base,
            "bull": [round(v * (1 + bull_adj), 2) for v in base],
        },
    }


def _holts_forecast(revenues: list[float], params: dict, horizon: int) -> dict:
    """Holt's double exponential smoothing."""
    alpha = params.get("alpha", 0.4)
    beta = params.get("beta", 0.3)

    level = revenues[0]
    trend = revenues[1] - revenues[0]
    for i in range(1, len(revenues)):
        prev_level = level
        level = alpha * revenues[i] + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend

    base = [round(level + i * trend, 2) for i in range(1, horizon + 1)]
    bear_mult = params.get("bear_cagr_mult", 0.6)
    bull_mult = params.get("bull_cagr_mult", 1.3)
    base_arr = np.array(base)
    last = revenues[-1]
    return {
        "method": "holts",
        "final_level": round(level, 4),
        "final_trend": round(trend, 4),
        "scenarios": {
            "bear": [round(float(last + (v - last) * bear_mult), 2) for v in base],
            "base": base,
            "bull": [round(float(last + (v - last) * bull_mult), 2) for v in base],
        },
    }


def _arima_forecast(revenues: list[float], params: dict, horizon: int) -> dict:
    try:
        from statsmodels.tsa.arima.model import ARIMA
        order = tuple(params.get("arima_order", [1, 1, 0]))
        model = ARIMA(revenues, order=order).fit()
        forecast = model.forecast(steps=horizon)
        conf_int = model.get_forecast(steps=horizon).conf_int(alpha=0.2)
        base = [round(float(v), 2) for v in forecast]
        bear = [round(float(v), 2) for v in conf_int[:, 0]]
        bull = [round(float(v), 2) for v in conf_int[:, 1]]
        return {
            "method": "arima",
            "order": list(order),
            "aic": round(float(model.aic), 2),
            "scenarios": {"bear": bear, "base": base, "bull": bull},
        }
    except Exception as e:
        # Fallback to Holt's if ARIMA fails to converge
        result = _holts_forecast(revenues, params, horizon)
        result["method"] = "holts_fallback_from_arima"
        result["arima_error"] = str(e)
        return result


def run_econometrics(
    historical_data: dict,
    method: str,
    scenario_params: dict,
    horizon_years: int = 3,
) -> dict:
    revenues = historical_data.get("revenues", [])
    if len(revenues) < 2:
        return {"error": "Need at least 2 years of revenue data"}

    dispatchers = {
        "cagr": _cagr_forecast,
        "regression": _regression_forecast,
        "holts": _holts_forecast,
        "arima": _arima_forecast,
    }
    fn = dispatchers.get(method)
    if fn is None:
        return {"error": f"Unknown method '{method}'. Use: cagr, regression, holts, arima"}

    result = fn(revenues, scenario_params, horizon_years)
    result["horizon_years"] = horizon_years
    result["input_revenues"] = revenues

    # Attach margin scenarios if margin data provided
    margins = historical_data.get("net_margins")
    if margins:
        avg_margin = sum(margins) / len(margins)
        bear_margin = avg_margin + scenario_params.get("bear_margin_bps", -300) / 10000
        bull_margin = avg_margin + scenario_params.get("bull_margin_bps", 200) / 10000
        result["net_income_scenarios"] = {
            "bear": [round(r * max(bear_margin, 0), 2) for r in result["scenarios"]["bear"]],
            "base": [round(r * avg_margin, 2) for r in result["scenarios"]["base"]],
            "bull": [round(r * bull_margin, 2) for r in result["scenarios"]["bull"]],
        }

    return result


def register_econometrics_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_run_econometrics(
        historical_data: dict,
        method: str,
        scenario_params: dict,
        horizon_years: int = 3,
    ) -> dict:
        """
        Run a revenue forecast using the specified econometric method.
        method: 'cagr' | 'regression' | 'holts' | 'arima'
        historical_data: {revenues: [yr1, yr2, yr3, ...], net_margins: [...] (optional)}
        scenario_params: {bear_cagr_mult: 0.4, bull_cagr_mult: 1.5,
                          bear_margin_bps: -300, bull_margin_bps: 200,
                          arima_order: [1,1,0]}
        Returns Bear/Base/Bull scenarios for horizon_years forward.
        Falls back to Holt's if ARIMA fails to converge.
        """
        return run_econometrics(historical_data, method, scenario_params, horizon_years)
