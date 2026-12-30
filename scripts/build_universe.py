#!/usr/bin/env python3
"""Build scripts/universe.json — US liquid universe for 🏝️ 보물섬.

Sources (public, one-time bake — the daily scanner reads the bundled JSON, never Wikipedia):
  1) S&P 500            — Wikipedia "List of S&P 500 companies"        (~503)
  2) Nasdaq-100         — slickcharts.com/nasdaq100                   (~101)
  3) Liquid small caps  — S&P SmallCap 600 (Wikipedia), top N by 40-day median dollar volume (yfinance)
NO Korean stocks. Target ~600-800 unique tickers.
"""
import io
import json
import os
import sys

import numpy as np
import pandas as pd
import requests
import yfinance as yf

HERE = os.path.dirname(os.path.abspath(__file__))
H = {"User-Agent": "Mozilla/5.0 (compatible; treasure-island-universe/1.0)"}
HELD = ["AAPL", "AMSC", "AMZN", "AVGO", "BMNR", "BWXT", "CEG", "DIS", "DJT", "DKNG", "GOOGL",
        "INTC", "KO", "MA", "META", "MP", "MRK", "MSFT", "MSTR", "NFLX", "NVDA", "OXY", "PLTR",
        "ROBO", "SMH", "SOXX", "V", "XRPN"]
SMALLCAP_N = 230


def norm_ticker(t):
    return str(t).strip().upper().replace(".", "-")


def main():
    out = {}
    # 1) S&P 500
    sp = pd.read_html(io.StringIO(requests.get(
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers=H, timeout=30).text))[0]
    for _, r in sp.iterrows():
        out[norm_ticker(r["Symbol"])] = {"n": str(r["Security"]).strip(), "g": str(r["GICS Sector"]).strip(), "src": "SP500"}
    # 2) Nasdaq-100
    try:
        ndx = pd.read_html(io.StringIO(requests.get(
            "https://www.slickcharts.com/nasdaq100", headers=H, timeout=30).text))[0]
        for _, r in ndx.iterrows():
            t = norm_ticker(r["Symbol"])
            if t not in out:
                out[t] = {"n": str(r["Company"]).strip(), "g": "Nasdaq-100", "src": "NDX100"}
    except Exception as e:  # noqa: BLE001
        print("nasdaq100 fetch failed:", e, file=sys.stderr)
    # 3) S&P 600 small caps, top liquid by 40-day median dollar volume
    try:
        sc = pd.read_html(io.StringIO(requests.get(
            "https://en.wikipedia.org/wiki/List_of_S%26P_600_companies", headers=H, timeout=30).text))[0]
        cand = []
        for _, r in sc.iterrows():
            t = norm_ticker(r["Symbol"])
            if t in out:
                continue
            cand.append((t, str(r["Security"]).strip(), str(r["GICS Sector"]).strip()))
        tick = [c[0] for c in cand]
        px = yf.download(tick, period="6mo", interval="1d", auto_adjust=False, progress=False,
                         threads=True, group_by="ticker")
        scored = []
        for t, name, sec in cand:
            try:
                sub = px[t].dropna(subset=["Close"])
                if len(sub) < 30:
                    continue
                last = float(sub["Close"].iloc[-1])
                if last < 5:
                    continue
                dv = (sub["Close"].iloc[-40:] * sub["Volume"].iloc[-40:]).median()
                if not np.isfinite(dv) or dv <= 0:
                    continue
                scored.append((float(dv), t, name, sec))
            except Exception:  # noqa: BLE001
                continue
        scored.sort(reverse=True)
        for dv, t, name, sec in scored[:SMALLCAP_N]:
            out[t] = {"n": name, "g": sec, "src": "SC600"}
        print("small caps ranked:", len(scored), "-> took", min(SMALLCAP_N, len(scored)))
    except Exception as e:  # noqa: BLE001
        print("smallcap step failed:", e, file=sys.stderr)

    rows = [{"t": t, "n": v["n"], "g": v["g"], "src": v["src"]} for t, v in sorted(out.items())]
    payload = {"built_at_kst": pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M KST"),
               "count": len(rows), "held": HELD, "tickers": rows}
    with open(os.path.join(HERE, "universe.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=0)
    from collections import Counter
    print("universe total:", len(rows), Counter(r["src"] for r in rows))


if __name__ == "__main__":
    main()
