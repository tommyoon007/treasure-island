#!/usr/bin/env python3
"""🎯 v9 시황 자동 프리셋 — 가벼운 regime 전용 갱신기.

전체 scan.py(778종목 · 수 분)를 다시 돌리지 않고, 이미 저장된 data/data.json 의
SPY 행(p · m[0] = 150일선 이격%)을 그대로 써서 거시 JSON 2종만 새로 읽어
data/data.json 의 `regime` 객체만 바꿔 쓴다.

실행
  python3 scripts/update_regime.py            # data/data.json 의 regime 갱신
  python3 scripts/update_regime.py --dry-run  # 출력만 (파일 안 씀)
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_PATH = os.path.join(ROOT, "data", "data.json")
sys.path.insert(0, HERE)
from regime import RULE_TEXT, build_regime  # noqa: E402


def main():
    dry = "--dry-run" in sys.argv
    with open(DATA_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    prev = doc.get("regime")
    spy = next((r for r in doc.get("stocks", []) if r.get("t") == "SPY"), None)
    spy_price = spy.get("p") if spy else None
    spy_ma150 = (spy.get("m") or [None])[0] if spy else None
    if spy_price is None:
        try:
            import yfinance as yf
            h = yf.download("SPY", period="1y", interval="1d", auto_adjust=False, progress=False, threads=False)
            close = h["Close"].dropna()
            spy_price = round(float(close.iloc[-1]), 2)
            spy_ma150 = round((spy_price / float(close.rolling(150).mean().iloc[-1]) - 1) * 100, 2)
        except Exception as e:  # noqa: BLE001
            print(f"  ! SPY 조회 실패(무시): {e}", file=sys.stderr)

    reg = build_regime(spy_price, spy_ma150, prev=prev, log=print)
    print("regime:", reg.get("key"), "·", reg.get("label"))
    print("  summary:", reg.get("summary"))
    for r in reg.get("reasons", []):
        print("  -", r)
    if reg.get("fallback"):
        print("  fallback:", reg["fallback"])
    if dry:
        return
    doc["regime"] = reg
    if isinstance(doc.get("meta"), dict):
        doc["meta"]["regime_rule"] = RULE_TEXT
    tmp = DATA_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, DATA_PATH)
    print("wrote", DATA_PATH, os.path.getsize(DATA_PATH), "bytes")


if __name__ == "__main__":
    main()
