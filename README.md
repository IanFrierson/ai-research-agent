# Company Research Agent

An AI agent that researches any public company and writes a one-page investment brief on its own.

You give it a ticker. It decides which tools to use, pulls the company profile, financials, stock performance and analyst price targets, picks the company's closest competitors and compares them, searches the web for recent news, and writes a structured report with a bull case, bear case and a list of clickable sources.

## Demo

**Live app** with free sample reports, no login needed. [Open the app](https://ian-research-agent.streamlit.app/)

**Read a real report** the agent wrote in the [examples folder](examples/).

![Agent working through each step live](docs/live-steps.png)

![Interactive dashboard with 9 charts](docs/dashboard.png)

![Works on phones](docs/mobile.png)

```
python agent.py NVDA
```

```
Researching NVDA...

  [step 1] calling get_company_profile({'ticker': 'NVDA'})
  [step 1] calling get_financials({'ticker': 'NVDA'})
  [step 1] calling get_price_performance({'ticker': 'NVDA'})
  [step 1] calling get_analyst_ratings({'ticker': 'NVDA'})
  [step 2] calling compare_companies({'tickers': ['NVDA', 'AMD', 'AVGO', 'INTC']})
  [step 3] web search -> NVIDIA news December 2026
  ...
Finished in 4 steps, 52.3 seconds
Report saved to reports/NVDA_2026-12-03.md
```

## Web app

There's also a webpage version with a live dashboard.

```
streamlit run app.py
```

Your browser opens to the app. Type a ticker, hit Research, and watch each step happen live. When it finishes you get three tabs.

- **Dashboard** has 9 interactive charts. Price history with the analyst target, returns by period, profit margins, the analyst target range, a growth vs. valuation bubble chart against competitors, and side-by-side competitor bars. Hover anything to see exact numbers
- **Report** has the written brief with a download button
- **Raw Data** has tables of every number the tools pulled

## How it works

This is not a chatbot. It's an agent loop.

1. The agent gets a goal ("research NVDA") and a list of tools it's allowed to use
2. Claude decides which tool to call next
3. The code runs that tool and sends the result back
4. Repeat until Claude decides it has enough to write the brief

Nothing tells it what order to go in. If a tool fails, it gets the error and works around it.

| File        | What it does                                                                                                             |
| ----------- | ------------------------------------------------------------------------------------------------------------------------ |
| `agent.py`  | The agent loop and the instructions for the AI                                                                           |
| `tools.py`  | The 5 data tools (profile, financials, price performance, analyst ratings, competitor comparison) and their descriptions |
| `app.py`    | The Streamlit webpage                                                                                                    |
| `charts.py` | The 9 Plotly charts on the dashboard                                                                                     |
| `reports/`  | Finished briefs get saved here (terminal version)                                                                        |

## Setup

1. Install Python 3.10 or newer
2. Get an API key at [console.anthropic.com](https://console.anthropic.com) and add a few dollars of credit. Each report costs pennies
3. Install the libraries

```
pip install -r requirements.txt
```

4. Set your key (Mac/Linux)

```
export ANTHROPIC_API_KEY="your-key-here"
```

Windows PowerShell

```
$env:ANTHROPIC_API_KEY="your-key-here"
```

5. Run it

```
python agent.py AAPL
```

Never put your API key in the code or push it to GitHub.

## Roadmap

Build it in stages. Each stage is a commit you can show.

**Stage 1. Get it running** ✅
Ran it on Apple and reviewed the report for weak spots.

**Stage 2. Fix what the first reports got wrong** ✅

- Added a clickable sources list built from the pages the agent actually cited
- Labeled every number with its unit so the agent stops guessing (the first version misread dividend yield)
- Forced exact dates instead of "Thursday" or "last week"
- Added an analyst ratings tool (price targets and consensus)
- Added a competitor comparison tool, where the agent picks the rivals itself

**Stage 2.5. More data**

- Earnings history and upcoming earnings date

**Stage 3. Make it smarter**

- Have the agent check its own work and fix missing sections before finishing
- Track cost and time per report

**Stage 4. Give it a face** ✅

- Built a Streamlit web app with live progress and an interactive chart dashboard
- Next, deploy it to Streamlit Community Cloud so recruiters can try it with one click
- Later, rebuild the frontend in React with a FastAPI backend

**Stage 5. Prove it works**

- Run 20 companies and measure time saved vs doing it by hand
- Write a LinkedIn post with a demo GIF

## Resume bullet (fill in your real numbers)

> Built an autonomous AI research agent in Python using the Claude API with tool calling and web search that produces investment briefs on any public company in under 60 seconds, reducing research time by ~95% across 20+ test companies

## Disclaimer

Reports are for research and learning only, not financial advice.
