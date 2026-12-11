"""
Company Research Agent

Give it a company or ticker. It decides which tools to use, gathers the data,
compares it against competitors, searches the web for recent news, and writes a
one-page investment brief with a list of sources.

Run it:
    python agent.py NVDA
"""

import json
import os
import sys
import time
from datetime import date

import anthropic

from tools import TOOL_FUNCTIONS, TOOL_SCHEMAS


def load_saved_key():
    """
    If ANTHROPIC_API_KEY isn't set in the terminal, read it from
    .streamlit/secrets.toml so you don't have to retype it every time.
    That file is listed in .gitignore, so it never gets pushed to GitHub.
    """
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".streamlit", "secrets.toml")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            name, _, value = line.partition("=")
            if name.strip() == "ANTHROPIC_API_KEY":
                key = value.strip().strip('"').strip("'")
                if key and key != "paste-your-key-here":
                    os.environ["ANTHROPIC_API_KEY"] = key
                return


load_saved_key()

MODEL = "claude-sonnet-5-5"
MAX_STEPS = 20  # safety limit so the agent can't loop forever

TODAY = date.today()

SYSTEM_PROMPT = f"""You are a financial research analyst. Today is {TODAY:%A, %B %d, %Y}.

Your job is to research a public company and write a one-page investment brief.

How to work
1. Get the company profile, financials, price performance and analyst ratings.
2. Pick 2 to 4 of the company's closest public competitors and use compare_companies
   with the target company listed first.
3. Use web search to find the most important news from the last few months.
4. If a tool fails or data is missing, say so in the brief instead of guessing.
5. When you have enough information, write the final brief.

Rules for the brief
- Always write exact dates like "December 2, 2026". Never write relative dates like
  "Thursday", "yesterday" or "last week", because the report will be read later.
- Every tool field name includes its unit (_billions, _pct, _x). Use those units.
- When you state a fact from a web article, name the source in the sentence
  (for example "according to Counterpoint").
- Do not write a sources section. The program adds one automatically.

Format the final brief in Markdown with these sections
# <Company Name> (<TICKER>) Research Brief
*Generated {TODAY:%B %d, %Y}*
## Snapshot
## What the Company Does
## Financial Health
## Stock Performance
## Analyst View
## Competitor Comparison
(include a Markdown table of the compare_companies numbers)
## Recent News
## Bull Case
## Bear Case
## Bottom Line

Keep it to about one page plus the comparison table. This is research, not financial
advice, so end with a one-line disclaimer."""


def run_tool(name: str, tool_input: dict) -> str:
    """Run one of our Python tools and return the result as text."""
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        return json.dumps({"error": f"Unknown tool {name}"})
    try:
        return json.dumps(func(**tool_input), default=str)
    except Exception as e:  # send the error back so the agent can adapt
        return json.dumps({"error": str(e)})


def collect_sources(content, sources: dict, cited: set):
    """
    Save every web page the agent found or cited.
    sources maps url -> title. cited holds the urls Claude actually used in its text.
    """
    for block in content:
        if block.type == "web_search_tool_result" and isinstance(block.content, list):
            for result in block.content:
                url = getattr(result, "url", None)
                if url:
                    sources.setdefault(url, getattr(result, "title", None) or url)
        elif block.type == "text":
            for c in getattr(block, "citations", None) or []:
                url = getattr(c, "url", None)
                if url:
                    sources.setdefault(url, getattr(c, "title", None) or url)
                    cited.add(url)


def format_sources(sources: dict, cited: set) -> str:
    # Prefer pages Claude actually cited. If it cited none, list what it searched.
    urls = [u for u in sources if u in cited] or list(sources)
    if not urls:
        return ""
    lines = ["", "## Sources"]
    lines += [f"{i}. [{sources[u]}]({u})" for i, u in enumerate(urls, 1)]
    lines.append("")
    lines.append("*Financial data from Yahoo Finance via yfinance.*")
    return "\n".join(lines)


def print_event(kind: str, data: dict):
    """Default way to show progress, printing to the terminal."""
    if kind == "tool":
        print(f"  [step {data['step']}] calling {data['name']}({data['input']})")
    elif kind == "search":
        print(f"  [step {data['step']}] web search -> {data['query']}")
    elif kind == "done":
        print(f"\nFinished in {data['steps']} steps, {data['seconds']:.1f} seconds")


def research(company: str, on_event=print_event, api_key: str = None) -> str:
    """
    Run the agent. on_event gets called as the agent works so a terminal or a
    webpage can show progress. Event kinds are tool, search, tool_result and done.
    """
    # Uses api_key if given, otherwise reads ANTHROPIC_API_KEY from your environment.
    # Pasted keys often pick up hidden spaces, line breaks or curly quotes, which
    # break the connection, so strip anything that can't be part of a real key.
    key = api_key or os.environ.get("ANTHROPIC_API_KEY") or ""
    key = "".join(c for c in key if c.isascii() and not c.isspace()).strip("\"'")
    if not key:
        raise ValueError("No Anthropic API key found. Set ANTHROPIC_API_KEY or paste it into the app.")
    client = anthropic.Anthropic(api_key=key)

    messages = [{
        "role": "user",
        "content": f"Research {company} and write the investment brief.",
    }]
    sources, cited = {}, set()
    start = time.time()

    for step in range(1, MAX_STEPS + 1):
        response = client.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=SYSTEM_PROMPT,
            tools=TOOL_SCHEMAS,
            messages=messages,
        )

        # Show what the agent is doing so you can watch it think
        for block in response.content:
            if block.type == "tool_use":
                on_event("tool", {"step": step, "name": block.name, "input": block.input})
            elif block.type == "server_tool_use":
                on_event("search", {"step": step, "query": block.input.get("query")})

        collect_sources(response.content, sources, cited)

        # Save the assistant's turn to the conversation history
        messages.append({"role": "assistant", "content": response.content})

        # Case 1. Agent is done, return its final text plus the sources
        if response.stop_reason == "end_turn":
            text = "".join(b.text for b in response.content if b.type == "text")
            on_event("done", {"steps": step, "seconds": time.time() - start})
            return text.strip() + "\n" + format_sources(sources, cited)

        # Case 2. Long web search got paused, just send the history back to continue
        if response.stop_reason == "pause_turn":
            continue

        # Case 3. Agent wants to use our Python tools, run them and send results back
        if response.stop_reason == "tool_use":
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    output = run_tool(block.name, block.input)
                    on_event("tool_result", {"name": block.name, "input": block.input, "output": output})
                    results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": output,
                    })
            messages.append({"role": "user", "content": results})
            continue

        # Anything else (like hitting max_tokens) ends the run
        on_event("stopped", {"reason": response.stop_reason})
        print(f"Stopped early, reason was {response.stop_reason}")
        text = "".join(b.text for b in response.content if b.type == "text")
        return text + "\n" + format_sources(sources, cited)

    return "Agent hit the step limit before finishing."


def save_report(company: str, report: str) -> str:
    os.makedirs("reports", exist_ok=True)
    safe_name = "".join(c for c in company if c.isalnum()) or "report"
    path = os.path.join("reports", f"{safe_name.upper()}_{TODAY}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(report)
    return path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python agent.py <ticker or company name>")
        sys.exit(1)

    company = " ".join(sys.argv[1:])
    print(f"Researching {company}...\n")
    report = research(company)
    path = save_report(company, report)
    print(f"Report saved to {path}")
