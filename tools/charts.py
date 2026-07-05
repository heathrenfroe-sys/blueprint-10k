"""
Chart card generator for social posts and dashboard headers.
Templates: forecast_fan | ratio_compare | options_payoff | risk_radar
Sizes: 1080x1080 (Instagram), 1200x675 (LinkedIn/Twitter), 1920x1080 (dashboard)
"""
import pathlib
from mcp.server.fastmcp import FastMCP

WATERMARK = "/heath-renfroe"
DPI = 100


def _apply_style(fig, ax):
    fig.patch.set_facecolor("#0d1117")
    ax.set_facecolor("#161b22")
    ax.tick_params(colors="#c9d1d9", labelsize=9)
    ax.spines["bottom"].set_color("#30363d")
    ax.spines["left"].set_color("#30363d")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.yaxis.label.set_color("#c9d1d9")
    ax.xaxis.label.set_color("#c9d1d9")
    ax.title.set_color("#f0f6fc")


def _add_watermark(fig):
    fig.text(
        0.99, 0.01, WATERMARK,
        ha="right", va="bottom", fontsize=7,
        color="#484f58", transform=fig.transFigure
    )


def _wh(dimensions: str) -> tuple[int, int]:
    presets = {
        "instagram": (1080, 1080),
        "linkedin": (1200, 675),
        "dashboard": (1920, 1080),
    }
    if dimensions in presets:
        return presets[dimensions]
    parts = dimensions.lower().split("x")
    if len(parts) == 2:
        return int(parts[0]), int(parts[1])
    return 1200, 675


def _forecast_fan(data: dict, ax, fig):
    import numpy as np
    years = data.get("years", [1, 2, 3])
    bear = data["scenarios"]["bear"]
    base = data["scenarios"]["base"]
    bull = data["scenarios"]["bull"]
    ticker = data.get("ticker", "")
    method = data.get("method", "")

    ax.plot(years, base, color="#58a6ff", lw=2.5, label="Base", zorder=3)
    ax.plot(years, bull, color="#3fb950", lw=1.5, ls="--", label="Bull", zorder=2)
    ax.plot(years, bear, color="#f85149", lw=1.5, ls="--", label="Bear", zorder=2)
    ax.fill_between(years, bear, bull, alpha=0.15, color="#58a6ff")
    ax.set_xlabel("Year")
    ax.set_ylabel("Revenue ($M)")
    ax.set_title(f"{ticker} — Revenue Forecast ({method.upper()})", fontsize=12, pad=10)
    ax.legend(facecolor="#161b22", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)
    _apply_style(fig, ax)


def _ratio_compare(data: dict, ax, fig):
    import numpy as np
    ratios = data.get("ratios", {})
    ticker = data.get("ticker", "")
    labels = list(ratios.keys())
    current = [v.get("current") for v in ratios.values()]
    prior = [v.get("prior") for v in ratios.values()]
    x = np.arange(len(labels))
    w = 0.35
    ax.bar(x - w/2, prior, w, label="Prior Year", color="#484f58", zorder=2)
    ax.bar(x + w/2, current, w, label="Current Year", color="#58a6ff", zorder=2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=8)
    ax.set_title(f"{ticker} — Financial Ratios", fontsize=12, pad=10)
    ax.legend(facecolor="#161b22", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)
    ax.yaxis.grid(True, color="#30363d", lw=0.5)
    _apply_style(fig, ax)


def _options_payoff(data: dict, ax, fig):
    import numpy as np
    legs = data.get("legs", [])
    ticker = data.get("ticker", "")
    strategy = data.get("strategy_name", "Options Strategy")
    spot = data.get("spot", 100)

    spot_range = np.linspace(spot * 0.6, spot * 1.4, 500)
    pnl = np.zeros(len(spot_range))

    for leg in legs:
        strike = leg.get("strike", spot)
        premium = leg.get("premium", 0)
        qty = leg.get("quantity", 1) * 100
        action = leg.get("action", "buy")
        ltype = leg.get("type", "call")
        mult = 1 if action == "buy" else -1
        if ltype == "call":
            payoff = np.maximum(spot_range - strike, 0)
        elif ltype == "put":
            payoff = np.maximum(strike - spot_range, 0)
        else:
            payoff = spot_range - strike
        pnl += mult * (payoff - premium) * qty

    ax.plot(spot_range, pnl, color="#58a6ff", lw=2)
    ax.axhline(0, color="#484f58", lw=1, ls="--")
    ax.axvline(spot, color="#e3b341", lw=1, ls=":", label=f"Spot ${spot:.0f}")
    ax.fill_between(spot_range, pnl, 0, where=(pnl > 0), alpha=0.15, color="#3fb950")
    ax.fill_between(spot_range, pnl, 0, where=(pnl < 0), alpha=0.15, color="#f85149")
    ax.set_xlabel("Stock Price at Expiry")
    ax.set_ylabel("P&L ($)")
    ax.set_title(f"{ticker} — {strategy}", fontsize=12, pad=10)
    ax.legend(facecolor="#161b22", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)
    _apply_style(fig, ax)


def _risk_radar(data: dict, ax, fig):
    import numpy as np
    categories = data.get(
        "categories",
        ["Financial", "Operational", "Regulatory", "Market", "News-Driven"]
    )
    scores = data.get("scores", [0.5] * len(categories))
    ticker = data.get("ticker", "")

    n = len(categories)
    angles = [2 * np.pi * i / n for i in range(n)] + [0]
    scores_plot = scores + [scores[0]]

    ax_radar = fig.add_subplot(111, polar=True)
    ax_radar.plot(angles, scores_plot, color="#58a6ff", lw=2)
    ax_radar.fill(angles, scores_plot, alpha=0.2, color="#58a6ff")
    ax_radar.set_xticks(angles[:-1])
    ax_radar.set_xticklabels(categories, color="#c9d1d9", fontsize=9)
    ax_radar.set_ylim(0, 1)
    ax_radar.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax_radar.set_yticklabels(["Low", "", "High", ""], color="#484f58", fontsize=7)
    ax_radar.set_facecolor("#161b22")
    fig.patch.set_facecolor("#0d1117")
    ax_radar.set_title(f"{ticker} — Risk Profile", color="#f0f6fc", fontsize=12, pad=20)
    return ax_radar


def generate_chart(data: dict, template: str, output_path: str, dimensions: str = "linkedin") -> dict:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    w, h = _wh(dimensions)
    fig_w, fig_h = w / DPI, h / DPI

    output = pathlib.Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    if template == "risk_radar":
        fig = plt.figure(figsize=(fig_w, fig_h), dpi=DPI)
        ax = fig.add_subplot(111)
        ax.set_visible(False)
        _risk_radar(data, ax, fig)
    else:
        fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=DPI)
        if template == "forecast_fan":
            _forecast_fan(data, ax, fig)
        elif template == "ratio_compare":
            _ratio_compare(data, ax, fig)
        elif template == "options_payoff":
            _options_payoff(data, ax, fig)
        else:
            ax.text(0.5, 0.5, f"Unknown template: {template}",
                    ha="center", va="center", transform=ax.transAxes, color="red")

    _add_watermark(fig)
    plt.tight_layout(pad=1.5)
    plt.savefig(str(output), bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)

    return {
        "path": str(output),
        "template": template,
        "dimensions": f"{w}x{h}",
    }


def register_chart_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_generate_chart_card(
        data: dict,
        template: str,
        output_path: str,
        dimensions: str = "linkedin",
    ) -> dict:
        """
        Render a branded chart card as a PNG image.
        template: 'forecast_fan' | 'ratio_compare' | 'options_payoff' | 'risk_radar'
        dimensions: 'instagram' (1080x1080) | 'linkedin' (1200x675) | 'dashboard' (1920x1080) | 'WxH'
        data keys vary by template:
          forecast_fan:   {ticker, method, years:[int], scenarios:{bear:[],base:[],bull:[]}}
          ratio_compare:  {ticker, ratios:{name:{current:float, prior:float}}}
          options_payoff: {ticker, strategy_name, spot, legs:[{type,action,strike,premium,quantity}]}
          risk_radar:     {ticker, categories:[str], scores:[0-1 float]}
        Returns {path, template, dimensions}.
        """
        return generate_chart(data, template, output_path, dimensions)
