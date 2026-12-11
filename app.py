"""
Web app for the Company Research Agent, built with Streamlit.

Run it on your computer:
    streamlit run app.py

Streamlit reruns this whole script from top to bottom every time someone clicks
something. st.session_state is how we remember things (like the finished report)
between those reruns.
"""

import glob
import json
import os
from datetime import date

import pandas as pd
import streamlit as st
import yfinance as yf

import charts
from agent import research

# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------

st.set_page_config(page_title="AI Company Research Agent", page_icon="📈", layout="wide")

# Phone friendly tweaks. On small screens, trim the empty space around the page
# and shrink the big numbers so four of them fit nicely in a 2 x 2 grid.
st.markdown(
    """
    <style>
    @media (max-width: 640px) {
        .block-container { padding: 2.5rem 0.8rem 2rem 0.8rem !important; }
        h1 { font-size: 1.6rem !important; }
        [data-testid="stMetricValue"] { font-size: 1.35rem !important; }
        [data-testid="stMetricLabel"] p { font-size: 0.8rem !important; }
        /* keep metric pairs side by side instead of stacking 4 tall rows */
        [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {
            flex-wrap: nowrap !important; gap: 0.5rem !important;
        }
        [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > div {
            min-width: 0 !important; width: 50% !important; flex: 1 1 50% !important;
        }
        button[data-baseweb="tab"] { padding-left: 0.4rem; padding-right: 0.4rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📈 AI Company Research Agent")
st.caption(
    "Type a ticker and an AI agent researches the company on its own. It pulls "
    "financials, compares competitors, searches recent news, and writes a one-page brief."
)


def get_secret(name: str):
    """Read a setting from Streamlit secrets or environment variables."""
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass  # no secrets file, that's fine when running locally
    return os.environ.get(name)


# ---------------------------------------------------------------------------
# Sample reports. Anyone can view these without a password, and they cost
# nothing because they load a saved run instead of calling the API.
# ---------------------------------------------------------------------------

EXAMPLES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")


def list_samples() -> dict:
    """Map a label like 'AAPL (Dec 10, 2026)' to its saved JSON file."""
    samples = {}
    for path in sorted(glob.glob(os.path.join(EXAMPLES_DIR, "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                meta = json.load(f)
            label = f"{meta['company'].upper()} ({meta.get('date', 'saved run')})"
            samples[label] = path
        except Exception:
            continue
    return samples


def save_sample(result: dict, history: pd.DataFrame | None) -> str:
    """Save a finished run so it can be shown later as a free sample."""
    os.makedirs(EXAMPLES_DIR, exist_ok=True)
    name = "".join(c for c in result["company"] if c.isalnum()).upper() or "SAMPLE"
    payload = dict(result)
    payload["date"] = f"{date.today():%b %d, %Y}"
    if history is not None and not history.empty:
        col = history.columns[0]
        payload["price_history"] = {
            "ticker": col,
            "dates": [d.strftime("%Y-%m-%d") for d in history.index],
            "close": [round(float(v), 2) for v in history[col]],
        }
    with open(os.path.join(EXAMPLES_DIR, f"{name}.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=1, default=str)
    # A readable copy that shows up nicely on GitHub
    with open(os.path.join(EXAMPLES_DIR, f"{name}_report.md"), "w", encoding="utf-8") as f:
        f.write(result["report"])
    return name


samples = list_samples()
if samples:
    with st.container(border=True):
        st.markdown("**👀 See it in action, no password needed**")
        s1, s2 = st.columns([3, 1])
        choice = s1.selectbox("Sample report", list(samples), label_visibility="collapsed")
        if s2.button("View sample", width="stretch"):
            with open(samples[choice], encoding="utf-8") as f:
                st.session_state["result"] = json.load(f)
            st.session_state["result"]["is_sample"] = True


# ---------------------------------------------------------------------------
# Password gate and API key. Only needed to research a NEW ticker, since that
# calls the paid API. Shown on the main page because phones hide the sidebar.
# ---------------------------------------------------------------------------

app_password = get_secret("APP_PASSWORD")
unlocked = not app_password or st.session_state.get("unlocked", False)

api_key = get_secret("ANTHROPIC_API_KEY")

with st.sidebar:
    st.markdown(
        "**How it works**\n\n"
        "1. Claude gets a goal and a set of tools\n"
        "2. It decides which tool to call next\n"
        "3. The app runs the tool and returns the result\n"
        "4. It repeats until it has enough to write the brief"
    )
    st.caption("Research only, not financial advice.")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

FRIENDLY_NAMES = {
    "get_company_profile": "🏢 Getting company profile",
    "get_financials": "💰 Pulling financials",
    "get_price_performance": "📊 Checking stock performance",
    "get_analyst_ratings": "🎯 Getting analyst price targets",
    "compare_companies": "⚖️ Comparing competitors",
}

COLUMN_NAMES = {
    "name": "Company",
    "market_cap_billions": "Market Cap ($B)",
    "revenue_ttm_billions": "Revenue ($B)",
    "revenue_growth_yoy_pct": "Rev Growth %",
    "gross_margin_pct": "Gross Margin %",
    "net_margin_pct": "Net Margin %",
    "pe_trailing_x": "P/E",
    "pe_forward_x": "Fwd P/E",
    "price_to_sales_x": "P/S",
}


@st.cache_data(ttl=3600)
def price_history(ticker: str) -> pd.DataFrame:
    """One year of closing prices. Cached for an hour so reruns are fast."""
    hist = yf.Ticker(ticker).history(period="1y")
    return hist[["Close"]].dropna().rename(columns={"Close": ticker})


def fmt(value, prefix="", suffix=""):
    return f"{prefix}{value:,.2f}{suffix}" if isinstance(value, (int, float)) else "n/a"


# ---------------------------------------------------------------------------
# Input form
# ---------------------------------------------------------------------------

if not unlocked:
    with st.expander("🔒 Research a new ticker (password required)"):
        with st.form("login"):
            entered = st.text_input("Password", type="password", placeholder="Enter the app password")
            if st.form_submit_button("Unlock", type="primary", width="stretch"):
                if entered == app_password:
                    st.session_state["unlocked"] = True
                    st.rerun()
                else:
                    st.error("Wrong password.")
    submitted = False
    company = ""
else:
    if not api_key:
        api_key = st.text_input(
            "Anthropic API key",
            type="password",
            help="Get one at console.anthropic.com. It's only used for this session.",
        )
    with st.form("research_form"):
        col1, col2 = st.columns([4, 1])
        company = col1.text_input(
            "Ticker or company name", placeholder="e.g. NVDA, Costco, TSLA", label_visibility="collapsed"
        )
        submitted = col2.form_submit_button("Research", type="primary", width="stretch")

if submitted:
    if not company.strip():
        st.warning("Type a ticker or company name first.")
        st.stop()
    if not api_key:
        st.warning("Add your Anthropic API key above first.")
        st.stop()

    tool_data = {}  # saves each tool's output so we can chart it

    with st.status(f"Researching {company}...", expanded=True) as status:

        def on_event(kind, data):
            """The agent calls this every time it does something."""
            if kind == "tool":
                st.write(f"{FRIENDLY_NAMES.get(data['name'], data['name'])}  `{data['input']}`")
            elif kind == "search":
                st.write(f"🔎 Searching the web for *{data['query']}*")
            elif kind == "tool_result":
                try:
                    tool_data[data["name"]] = {"input": data["input"], "output": json.loads(data["output"])}
                except json.JSONDecodeError:
                    pass
            elif kind == "done":
                st.write(f"✅ Done in {data['steps']} steps, {data['seconds']:.0f} seconds")
                tool_data["_stats"] = data

        try:
            report = research(company.strip(), on_event=on_event, api_key=api_key)
            status.update(label=f"Research on {company} complete", state="complete", expanded=False)
        except Exception as e:
            status.update(label="Something went wrong", state="error")
            st.error(f"Error: {e}")
            st.stop()

    # Remember the results so they survive Streamlit reruns (like clicking download)
    st.session_state["result"] = {"company": company.strip(), "report": report, "data": tool_data}


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

result = st.session_state.get("result")

if result:
    if result.get("is_sample"):
        st.info(f"Showing a saved sample run from {result.get('date', 'an earlier date')}. Numbers reflect that day.")
    data = result["data"]
    perf = data.get("get_price_performance", {}).get("output", {})
    fin = data.get("get_financials", {}).get("output", {})
    ratings = data.get("get_analyst_ratings", {}).get("output", {})
    ticker = data.get("get_price_performance", {}).get("input", {}).get("ticker")

    # Top row of key numbers
    # Two rows of two. Fits a phone screen and still looks clean on a laptop.
    m1, m2 = st.columns(2)
    m1.metric("Price", fmt(perf.get("current_price"), "$"),
              f"{perf['change_1_year_pct']}% 1Y" if perf.get("change_1_year_pct") is not None else None)
    m2.metric("Revenue (TTM)", fmt(fin.get("revenue_ttm_billions"), "$", "B"),
              f"{fin['revenue_growth_yoy_pct']}% YoY" if fin.get("revenue_growth_yoy_pct") is not None else None)
    m3, m4 = st.columns(2)
    m3.metric("P/E (trailing)", fmt(fin.get("pe_trailing_x"), suffix="x"))
    m4.metric("Avg Analyst Target", fmt(ratings.get("target_mean"), "$"),
              f"{ratings['upside_to_mean_target_pct']}% upside" if ratings.get("upside_to_mean_target_pct") is not None else None)

    comp = data.get("compare_companies", {}).get("output") or {}
    comp_ok = {k: v for k, v in comp.items() if "error" not in v}

    tab_dash, tab_report, tab_data = st.tabs(["📊 Dashboard", "📝 Report", "🗂️ Raw Data"])

    def show(fig):
        if fig is not None:
            st.plotly_chart(fig, width="stretch", theme="streamlit",
                            config={"displayModeBar": False, "scrollZoom": False})

    # ---- Dashboard tab. All the visuals ----
    with tab_dash:
        if ticker:
            t = ticker.upper()
            try:
                saved = result.get("price_history")
                if saved:
                    series = pd.Series(saved["close"], index=pd.to_datetime(saved["dates"]))
                else:
                    series = price_history(t)[t]
                show(charts.price_chart(series, t, perf, ratings))
            except Exception as e:
                st.info(f"Couldn't load the price chart ({e}).")

            c1, c2 = st.columns(2)
            with c1:
                show(charts.returns_chart(perf))
            with c2:
                show(charts.margin_chart(fin, t))

            show(charts.analyst_range_chart(ratings))

        if len(comp_ok) >= 2:
            st.subheader("How it stacks up against competitors")
            show(charts.growth_vs_valuation(comp_ok, ticker))
            c3, c4 = st.columns(2)
            with c3:
                show(charts.competitor_bar(comp_ok, ticker, "net_margin_pct", "Net profit margin", "%", "% of revenue"))
                show(charts.competitor_bar(comp_ok, ticker, "pe_trailing_x", "P/E ratio (lower = cheaper)", "x", "Price / earnings"))
            with c4:
                show(charts.competitor_bar(comp_ok, ticker, "revenue_growth_yoy_pct", "Revenue growth, year over year", "%", "% growth"))
                show(charts.competitor_bar(comp_ok, ticker, "market_cap_billions", "Market cap", "B", "$ billions"))

        if not ticker and not comp_ok:
            st.info("No chart data for this run.")

    # ---- Report tab. The written brief ----
    with tab_report:
        # Escape dollar signs so Streamlit doesn't read "$1 ... $2" as a math formula
        st.markdown(result["report"].replace("$", "\\$"))
        st.download_button(
            "Download report (.md)",
            data=result["report"],
            file_name=f"{result['company'].upper().replace(' ', '_')}_report.md",
            mime="text/markdown",
        )
        if unlocked and not result.get("is_sample"):
            if st.button("Save as a sample report"):
                hist = None
                t_sym = data.get("get_price_performance", {}).get("input", {}).get("ticker")
                if t_sym:
                    try:
                        hist = price_history(t_sym.upper())
                    except Exception:
                        pass
                name = save_sample(result, hist)
                st.success(f"Saved to examples/{name}.json and examples/{name}_report.md. Push to GitHub to make it public.")

    # ---- Raw data tab. Tables of everything the tools returned ----
    with tab_data:
        if comp:
            st.subheader("Competitor comparison")
            df = pd.DataFrame(comp).T.rename(columns=COLUMN_NAMES)
            st.dataframe(df.drop(columns=["error"], errors="ignore"), width="stretch")
        for name, label in [("get_financials", "Financials"), ("get_price_performance", "Price performance"),
                            ("get_analyst_ratings", "Analyst ratings")]:
            out = data.get(name, {}).get("output")
            if out:
                st.subheader(label)
                st.dataframe(pd.Series(out, name="value").astype(str), width="stretch")
else:
    if unlocked:
        st.info("Enter a ticker above to start. A full report takes about a minute.")
    else:
        st.info("Pick a sample above to see a full report and dashboard.")
