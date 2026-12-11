"""
Charts for the web app, built with Plotly.

Each function takes data the agent already collected and returns a Plotly figure.
Plotly charts are interactive, so you can hover any bar or point to see the exact value.

Color rules used here
- The company being researched is always BLUE, competitors are GRAY. Easy to spot.
- Gains are GREEN, losses are RED, and every bar also shows its number,
  so nobody has to rely on color alone.
"""

import pandas as pd
import plotly.graph_objects as go

BLUE = "#257de0"      # the researched company
GRAY = "#9c9c9c"      # competitors
GREEN = "#008a17"     # gains
RED = "#ec4647"       # losses
ORANGE = "#f47230"    # analyst target marker
TEXT_GRAY = "#6b6b6b"


def _style(fig, title, height=340, y_title=None):
    """Shared look for every chart. Clean, thin gridlines, no clutter."""
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=16)),
        height=height,
        margin=dict(l=10, r=10, t=50, b=10),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        hoverlabel=dict(font_size=13),
        bargap=0.35,
        dragmode=False,  # on phones, swiping over a chart scrolls the page instead of zooming
        font=dict(size=12),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, fixedrange=True, automargin=True)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.15)", zeroline=True,
                     zerolinecolor="rgba(128,128,128,0.4)", title=y_title,
                     fixedrange=True, automargin=True)
    fig.update_traces(marker_line_width=0, selector=dict(type="bar"))
    return fig


# ---------------------------------------------------------------------------
# Charts about the company itself
# ---------------------------------------------------------------------------

def price_chart(history: pd.Series, ticker: str, perf: dict, ratings: dict):
    """12-month price line with the 52-week high and the average analyst target."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=history.index, y=history.values, mode="lines",
        line=dict(color=BLUE, width=2), name=ticker,
        hovertemplate="%{x|%b %d, %Y}<br>$%{y:,.2f}<extra></extra>",
    ))
    high = perf.get("52_week_high")
    if high:
        fig.add_hline(y=high, line=dict(color=GRAY, width=1, dash="dot"),
                      annotation_text=f"52-wk high ${high:,.0f}", annotation_position="top left",
                      annotation_font_color=TEXT_GRAY)
    target = ratings.get("target_mean")
    if target:
        fig.add_hline(y=target, line=dict(color=ORANGE, width=1.5, dash="dash"),
                      annotation_text=f"Avg target ${target:,.0f}",
                      annotation_position="bottom left", annotation_font_color=TEXT_GRAY)
    _style(fig, f"{ticker} price, last 12 months", height=340, y_title="Price ($)")
    # Labels sit on the left, where the line is usually lower, so they don't cover it.
    # If the stock spent the early months near the top, put them on the right instead.
    values = [v for v in [high, target] if v]
    if values and len(history):
        early = history.iloc[: max(1, len(history) // 4)]
        if early.max() >= min(values) * 0.97:
            for a in fig.layout.annotations:
                a.xanchor = "right"
                a.x = 1
    # A little headroom so the line and labels don't touch the top edge
    top = max([float(history.max())] + values)
    bottom = float(history.min())
    pad = (top - bottom) * 0.08
    fig.update_yaxes(range=[bottom - pad, top + pad])
    fig.update_layout(hovermode="x unified")
    return fig


def returns_chart(perf: dict):
    """How much the stock gained or lost over 1, 3, 6 and 12 months."""
    periods = {"1 Month": "change_1_month_pct", "3 Months": "change_3_month_pct",
               "6 Months": "change_6_month_pct", "1 Year": "change_1_year_pct"}
    labels, values = [], []
    for label, key in periods.items():
        if perf.get(key) is not None:
            labels.append(label)
            values.append(perf[key])
    if not values:
        return None
    fig = go.Figure(go.Bar(
        x=labels, y=values,
        marker_color=[GREEN if v >= 0 else RED for v in values],
        text=[f"{v:+.1f}%" for v in values], textposition="outside",
        hovertemplate="%{x}<br>%{y:+.2f}%<extra></extra>",
    ))
    return _style(fig, "Stock returns by period", y_title="% change")


def analyst_range_chart(ratings: dict):
    """Where today's price sits inside Wall Street's low-to-high target range."""
    low, high = ratings.get("target_low"), ratings.get("target_high")
    mean, price = ratings.get("target_mean"), ratings.get("current_price")
    if not (low and high):
        return None
    fig = go.Figure()
    fig.add_trace(go.Scatter(  # the range bar
        x=[low, high], y=[0, 0], mode="lines+markers+text",
        line=dict(color=GRAY, width=10), marker=dict(size=10, color=GRAY),
        text=[f"Low ${low:,.0f}", f"High ${high:,.0f}"], textposition=["top right", "top left"],
        hoverinfo="skip",
    ))
    if mean:
        fig.add_trace(go.Scatter(
            x=[mean], y=[0], mode="markers+text",
            marker=dict(size=18, color=ORANGE, symbol="diamond", line=dict(color="white", width=2)),
            text=[f"Target ${mean:,.0f}"], textposition="top center",
            hovertemplate="Average target $%{x:,.2f}<extra></extra>",
        ))
    if price:
        fig.add_trace(go.Scatter(
            x=[price], y=[0], mode="markers+text",
            marker=dict(size=16, color=BLUE, line=dict(color="white", width=2)),
            text=[f"Now ${price:,.0f}"], textposition="bottom center",
            hovertemplate="Current price $%{x:,.2f}<extra></extra>",
        ))
    n = ratings.get("number_of_analysts")
    rating = (ratings.get("consensus_rating") or "").replace("_", " ").title()
    subtitle = f"<br><sup>{n} analysts, consensus {rating}</sup>" if n else ""
    _style(fig, f"Analyst price targets{subtitle}", height=240)
    fig.update_yaxes(visible=False, range=[-1, 1])
    fig.update_xaxes(title="Price ($)", showgrid=True, gridcolor="rgba(128,128,128,0.15)")
    fig.update_layout(margin=dict(l=30, r=30, t=60, b=10))
    # pad both ends so the Low and High labels don't get cut off on narrow screens
    lo_end = min(v for v in [low, price, mean] if v)
    hi_end = max(v for v in [high, price, mean] if v)
    pad = (hi_end - lo_end) * 0.15
    fig.update_xaxes(range=[lo_end - pad, hi_end + pad])
    return fig


def margin_chart(fin: dict, ticker: str):
    """Out of every $100 in sales, how much is left at each level of profit."""
    items = {"Gross margin": "gross_margin_pct", "Operating margin": "operating_margin_pct",
             "Net margin": "net_margin_pct"}
    labels = [k for k, v in items.items() if fin.get(v) is not None]
    values = [fin[items[k]] for k in labels]
    if not values:
        return None
    fig = go.Figure(go.Bar(
        x=labels, y=values, marker_color=BLUE,
        text=[f"{v:.1f}%" for v in values], textposition="outside",
        hovertemplate="%{x}<br>%{y:.2f}%<extra></extra>",
    ))
    return _style(fig, f"{ticker} profit margins", y_title="% of revenue")


# ---------------------------------------------------------------------------
# Charts comparing the company against competitors
# ---------------------------------------------------------------------------

def _comp_frame(comp: dict) -> pd.DataFrame:
    df = pd.DataFrame(comp).T
    df = df[[c for c in df.columns if c != "error"]].dropna(how="all")
    for col in df.columns:
        if col != "name":
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def competitor_bar(comp: dict, target: str, column: str, title: str, suffix: str = "", y_title=None):
    """One metric across all companies. The researched company is blue, rivals gray."""
    df = _comp_frame(comp)
    if column not in df.columns:
        return None
    s = df[column].dropna().sort_values(ascending=False)
    if s.empty:
        return None
    target = (target or "").upper()
    fig = go.Figure(go.Bar(
        x=s.index, y=s.values,
        marker_color=[BLUE if t == target else GRAY for t in s.index],
        text=[f"{v:,.1f}{suffix}" for v in s.values], textposition="outside",
        hovertemplate="%{x}<br>%{y:,.2f}" + suffix + "<extra></extra>",
    ))
    return _style(fig, title, y_title=y_title)


def growth_vs_valuation(comp: dict, target: str):
    """
    Bubble chart. Right = faster growth, higher = more expensive, bigger bubble =
    bigger company. Fast growth at a low price (bottom right) is what investors want.
    """
    df = _comp_frame(comp)
    pe_col = "pe_forward_x" if df.get("pe_forward_x") is not None and df["pe_forward_x"].notna().sum() >= 2 else "pe_trailing_x"
    needed = ["revenue_growth_yoy_pct", pe_col, "market_cap_billions"]
    if not all(c in df.columns for c in needed):
        return None
    df = df.dropna(subset=needed)
    if len(df) < 2:
        return None
    target = (target or "").upper()
    max_cap = df["market_cap_billions"].max()
    sizes = (df["market_cap_billions"] / max_cap) ** 0.5 * 60 + 14
    fig = go.Figure(go.Scatter(
        x=df["revenue_growth_yoy_pct"], y=df[pe_col], mode="markers+text",
        text=df.index, textposition="top center",
        marker=dict(size=sizes, color=[BLUE if t == target else GRAY for t in df.index],
                    opacity=0.85, line=dict(color="white", width=2)),
        customdata=df[["market_cap_billions"]].values,
        hovertemplate=("<b>%{text}</b><br>Revenue growth %{x:.1f}%<br>"
                       "P/E %{y:.1f}x<br>Market cap $%{customdata[0]:,.0f}B<extra></extra>"),
    ))
    pe_label = "Forward P/E" if pe_col == "pe_forward_x" else "Trailing P/E"
    _style(fig, "Growth vs. valuation<br><sup>Bubble size = market cap</sup>", height=380, y_title=f"{pe_label} (x)")
    fig.update_xaxes(title="Revenue growth YoY (%)", showgrid=True,
                     gridcolor="rgba(128,128,128,0.15)")
    return fig
