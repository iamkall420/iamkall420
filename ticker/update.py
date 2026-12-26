#!/usr/bin/env python3
"""Xyvara Labs — live crypto ticker for the profile README.

Fetches BTC / ETH / SOL prices (USD + 24h change) from the free
CoinGecko API (no key required) and rewrites the block between the
<!-- TICKER:START --> and <!-- TICKER:END --> markers in README.md,
stamped with the current date/time in IST (Asia/Kolkata).

Graceful failure: on any network/API/parse error, or if the markers
are missing, the README is left completely untouched and the script
exits 0 — so the hourly workflow never commits stale/broken content
and never fails noisily because CoinGecko rate-limited a request.

Usage:
    python3 ticker/update.py [--readme PATH]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo

    IST = ZoneInfo("Asia/Kolkata")
except Exception:  # pragma: no cover - very old Python fallback
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")

START = "<!-- TICKER:START -->"
END = "<!-- TICKER:END -->"

API_URL = (
    "https://api.coingecko.com/api/v3/simple/price"
    "?ids=bitcoin,ethereum,solana&vs_currencies=usd"
    "&include_24hr_change=true"
)

# (CoinGecko id, symbol, display name)
ASSETS = [
    ("bitcoin", "BTC", "Bitcoin"),
    ("ethereum", "ETH", "Ethereum"),
    ("solana", "SOL", "Solana"),
]


def fetch_prices() -> dict:
    req = urllib.request.Request(
        API_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": "xyvara-labs-ticker/1.0 (+https://github.com/iamkall420)",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status != 200:
            raise RuntimeError(f"CoinGecko returned HTTP {resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def render_block(data: dict, now_ist: datetime) -> str:
    rows = []
    for coin_id, symbol, name in ASSETS:
        entry = data[coin_id]
        price = float(entry["usd"])
        change = float(entry["usd_24h_change"])
        arrow = "▲" if change >= 0 else "▼"
        sign = "+" if change >= 0 else ""
        rows.append(
            f"| **{symbol}** · {name} | ${price:,.2f} | {arrow} {sign}{change:.2f}% |"
        )
    stamp = now_ist.strftime("%d %b %Y, %I:%M %p IST")
    lines = [
        START,
        "",
        "| Asset | Price (USD) | 24h change |",
        "|---|---|---|",
        *rows,
        "",
        f"<sub>🕒 Updated {stamp} · Source: "
        "[CoinGecko](https://www.coingecko.com) · auto-updated hourly by GitHub Actions</sub>",
        "",
        END,
    ]
    return "\n".join(lines)


def default_readme() -> Path:
    cwd_readme = Path.cwd() / "README.md"
    if cwd_readme.exists():
        return cwd_readme
    # ticker/update.py -> repo root is one level up
    return Path(__file__).resolve().parent.parent / "README.md"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readme", type=Path, default=None,
                        help="Path to README.md (default: ./README.md or ../README.md)")
    args = parser.parse_args()
    readme = args.readme or default_readme()

    try:
        text = readme.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"ticker: cannot read {readme}: {exc} — leaving untouched", file=sys.stderr)
        return 0

    if START not in text or END not in text:
        print("ticker: markers not found in README — leaving untouched", file=sys.stderr)
        return 0

    try:
        data = fetch_prices()
        block = render_block(data, datetime.now(IST))
    except Exception as exc:  # network, HTTP, JSON, missing keys...
        print(f"ticker: fetch failed ({exc}) — keeping previous content", file=sys.stderr)
        return 0

    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
    new_text, count = pattern.subn(lambda _m: block, text, count=1)
    if count != 1:
        print("ticker: marker block not replaced — leaving untouched", file=sys.stderr)
        return 0

    if new_text == text:
        print("ticker: prices unchanged, README already up to date")
        return 0

    readme.write_text(new_text, encoding="utf-8")
    print(f"ticker: updated {readme}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
