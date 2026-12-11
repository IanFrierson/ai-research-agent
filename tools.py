"""
Tools the agent can use.

Each tool is a normal Python function plus a short description (the "schema")
that tells Claude what the tool does and what inputs it takes. Claude reads the
descriptions and decides on its own which tools to call and in what order.

Every number is labeled with its unit (billions, %, x) so the agent never has
to guess what a raw number means.
"""

import yfinance as yf


# ---------------------------------------------------------------------------
# Helpers for clean, labeled numbers
# ---------------------------------------------------------------------------

def _billions(value):
    """Turn 478800000000 into 478.8 (billions)."""
    return round(value / 1e9, 2) if isinstance(value, (int, float)) else None


def _pct(value):
    """Turn a decimal like 0.488 into 48.8 (%)."""
    return round(value * 100, 2) if isinstance(value, (int, float)) else None


def _num(value, digits=2):
    return round(value, digits) if isinstance(value, (int, float)) else None


def _info(ticker: str) -> dict:
    info = yf.Ticker(ticker).info
    if not info or (info.get("regularMarketPrice") is None and info.get("currentPrice") is None):
        raise ValueError(f"No data found for ticker {ticker}. Check the symbol.")
    return info


# ---------------------------------------------------------------------------
# Tool functions
# ---------------------------------------------------------------------------

def get_company_profile(ticker: str) -> dict:
    """Basic info about the company."""
    info = _info(ticker)
    return {
        "name": info.get("longName"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "employees": info.get("fullTimeEmployees"),
        "website": info.get("website"),
        "market_cap_billions": _billions(info.get("marketCap")),
        "summary": (info.get("longBusinessSummary") or "")[:1500],
    }


def get_financials(ticker: str) -> dict:
    """Key financial numbers and valuation ratios, all clearly labeled."""
    info = _info(ticker)
    cash = info.get("totalCash")
    debt = info.get("totalDebt")
    return {
        "revenue_ttm_billions": _billions(info.get("totalRevenue")),
        "revenue_growth_yoy_pct": _pct(info.get("revenueGrowth")),
        "gross_margin_pct": _pct(info.get("grossMargins")),
        "operating_margin_pct": _pct(info.get("operatingMargins")),
        "net_margin_pct": _pct(info.get("profitMargins")),
        "net_income_billions": _billions(info.get("netIncomeToCommon")),
        "ebitda_billions": _billions(info.get("ebitda")),
        "free_cash_flow_billions": _billions(info.get("freeCashflow")),
        "cash_and_short_term_investments_billions": _billions(cash),
        "total_debt_billions": _billions(debt),
        "net_cash_billions": _billions(cash - debt) if cash is not None and debt is not None else None,
        "note_on_cash": "Cash figure excludes long-term marketable securities.",
        "pe_trailing_x": _num(info.get("trailingPE")),
        "pe_forward_x": _num(info.get("forwardPE")),
        "price_to_sales_x": _num(info.get("priceToSalesTrailing12Months")),
        "peg_ratio": _num(info.get("trailingPegRatio") or info.get("pegRatio")),
        # yfinance already returns dividendYield as a percent (0.31 means 0.31%)
        "dividend_yield_pct": _num(info.get("dividendYield")),
        "return_on_equity_pct": _pct(info.get("returnOnEquity")),
        "debt_to_equity_pct": _num(info.get("debtToEquity")),
    }


def get_price_performance(ticker: str) -> dict:
    """How the stock has moved over the last year."""
    hist = yf.Ticker(ticker).history(period="1y")
    if hist.empty:
        return {"error": f"No price history found for {ticker}"}

    # Yahoo sometimes adds an empty row for today, so drop missing prices first
    close = hist["Close"].dropna()
    if close.empty:
        return {"error": f"No price history found for {ticker}"}
    current = float(close.iloc[-1])

    def pct_change(days_back: int):
        if len(close) <= days_back:
            return None
        past = float(close.iloc[-days_back - 1])
        return round((current / past - 1) * 100, 2)

    return {
        "as_of_date": str(close.index[-1].date()),
        "current_price": round(current, 2),
        "change_1_month_pct": pct_change(21),
        "change_3_month_pct": pct_change(63),
        "change_6_month_pct": pct_change(126),
        "change_1_year_pct": pct_change(len(close) - 1),
        "52_week_high": round(float(close.max()), 2),
        "52_week_high_date": str(close.idxmax().date()),
        "52_week_low": round(float(close.min()), 2),
        "52_week_low_date": str(close.idxmin().date()),
    }


def get_analyst_ratings(ticker: str) -> dict:
    """Wall Street price targets and the consensus rating."""
    info = _info(ticker)
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    mean_target = info.get("targetMeanPrice")
    upside = round((mean_target / price - 1) * 100, 2) if price and mean_target else None
    return {
        "current_price": _num(price),
        "target_mean": _num(mean_target),
        "target_median": _num(info.get("targetMedianPrice")),
        "target_high": _num(info.get("targetHighPrice")),
        "target_low": _num(info.get("targetLowPrice")),
        "upside_to_mean_target_pct": upside,
        "consensus_rating": info.get("recommendationKey"),
        "rating_score_1_strong_buy_to_5_sell": _num(info.get("recommendationMean")),
        "number_of_analysts": info.get("numberOfAnalystOpinions"),
    }


def compare_companies(tickers: list) -> dict:
    """Side-by-side key numbers for several companies."""
    rows = {}
    for t in tickers[:5]:
        try:
            info = _info(t)
            rows[t.upper()] = {
                "name": info.get("shortName"),
                "market_cap_billions": _billions(info.get("marketCap")),
                "revenue_ttm_billions": _billions(info.get("totalRevenue")),
                "revenue_growth_yoy_pct": _pct(info.get("revenueGrowth")),
                "gross_margin_pct": _pct(info.get("grossMargins")),
                "net_margin_pct": _pct(info.get("profitMargins")),
                "pe_trailing_x": _num(info.get("trailingPE")),
                "pe_forward_x": _num(info.get("forwardPE")),
                "price_to_sales_x": _num(info.get("priceToSalesTrailing12Months")),
            }
        except Exception as e:
            rows[t.upper()] = {"error": str(e)}
    return rows


# Map tool names to the functions above so the agent loop can run them
TOOL_FUNCTIONS = {
    "get_company_profile": get_company_profile,
    "get_financials": get_financials,
    "get_price_performance": get_price_performance,
    "get_analyst_ratings": get_analyst_ratings,
    "compare_companies": compare_companies,
}


# ---------------------------------------------------------------------------
# Tool descriptions sent to Claude
# ---------------------------------------------------------------------------

def _ticker_schema(description: str) -> dict:
    return {
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": description},
        },
        "required": ["ticker"],
    }


TOOL_SCHEMAS = [
    {
        "name": "get_company_profile",
        "description": "Get the company's name, sector, industry, size and a business summary.",
        "input_schema": _ticker_schema("Stock ticker symbol, e.g. AAPL"),
    },
    {
        "name": "get_financials",
        "description": (
            "Get revenue, margins, cash, debt, and valuation ratios. Every field name "
            "includes its unit (_billions, _pct, _x)."
        ),
        "input_schema": _ticker_schema("Stock ticker symbol, e.g. AAPL"),
    },
    {
        "name": "get_price_performance",
        "description": "Get the current price, % change over 1, 3, 6 and 12 months, and the 52-week high and low with dates.",
        "input_schema": _ticker_schema("Stock ticker symbol, e.g. AAPL"),
    },
    {
        "name": "get_analyst_ratings",
        "description": "Get Wall Street price targets (mean, median, high, low), upside to the mean target, and the consensus rating.",
        "input_schema": _ticker_schema("Stock ticker symbol, e.g. AAPL"),
    },
    {
        "name": "compare_companies",
        "description": (
            "Compare key numbers (size, growth, margins, valuation) across several companies. "
            "Include the target company plus 2 to 4 of its closest public competitors."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tickers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ticker symbols, target company first, e.g. [\"AAPL\", \"MSFT\", \"GOOGL\"]",
                },
            },
            "required": ["tickers"],
        },
    },
    # Web search runs on Anthropic's servers, so there's no Python function for it.
    {
        "type": "web_search_20250305",
        "name": "web_search",
        "max_uses": 6,
    },
]
