#!/usr/bin/env python3
"""🏝️ 보물섬 — v7 미니 캔들 백필: 기존 data/detail/<T>.json 에 최근 60봉 OHLCV(cb)만 채워 넣는다.

scan.py 를 다시 돌리지 않고도(가격·지표 시계열은 그대로 유지) 전체 종목 상세 JSON 에
`cb = {o,h,l,v}` (최근 60거래봉, `d`·`c` 의 끝 60개와 같은 봉)을 붙인다.
앞으로는 scan.py 가 매 스캔마다 cb 를 함께 만든다(이 스크립트는 일회성 백필용).

사용: python3 scripts/backfill_candles.py [--limit N] [--dry]
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import yfinance as yf

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DETAIL = os.path.join(ROOT, "data", "detail")
CANDLE_BARS = 60


def r2(x):
    try:
        v = float(x)
    except Exception:  # noqa: BLE001
        return None
    if not np.isfinite(v):
        return None
    return round(v + 0.0, 2)


def download_chunk(tickers, period="1y", tries=3):
    out, pending = {}, list(tickers)
    for attempt in range(tries):
        if not pending:
            break
        try:
            raw = yf.download(pending, period=period, interval="1d", auto_adjust=False,
                              progress=False, threads=True, group_by="ticker", timeout=25)
        except Exception as e:  # noqa: BLE001
            print(f"  download exception (try {attempt + 1}): {e}", file=sys.stderr)
            time.sleep(2 + attempt * 2)
            continue
        if raw is None or raw.empty:
            time.sleep(2 + attempt * 2)
            continue
        for t in pending:
            try:
                sub = raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw
                sub = sub.dropna(subset=["Close"])
                if len(sub):
                    out[t] = sub
            except Exception:  # noqa: BLE001
                pass
        pending = [t for t in pending if t not in out]
        if pending:
            time.sleep(1.5 + attempt * 2)
    return out, pending


def build_cb(det, sub):
    """detail 의 마지막 60봉 날짜(d)에 맞춰 OHLCV 추출. 날짜/종가가 어긋나면 None."""
    d = det.get("d") or []
    c = det.get("c") or []
    n = min(len(d), len(c))
    if n < 40:
        return None, "short"
    k = min(CANDLE_BARS, n)
    dts = d[-k:]
    cls = c[-k:]
    idx = pd.to_datetime(sub.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    by_day = {}
    for ts, (_, row) in zip(idx, sub.iterrows()):
        by_day[ts.strftime("%m-%d")] = row
    o, h, l, v = [], [], [], []
    for i, ds in enumerate(dts):
        row = by_day.get(ds)
        if row is None:
            # detail 이 1년 넘은 날짜면 월 wrap 문제 — 그 봉만 건너뛰지 말고 전체 실패 처리
            return None, f"missing {ds}"
        ov, hv, lv, cv, vv = row.get("Open"), row.get("High"), row.get("Low"), row.get("Close"), row.get("Volume")
        ro, rh, rl, rc = r2(ov), r2(hv), r2(lv), r2(cv)
        if None in (ro, rh, rl, rc):
            return None, f"nan {ds}"
        test_idx = i == k - 1
        if cls[i] is not None:
            if test_idx:
                # 마지막 봉은 장중에 받은 값이라 c[-1] 과 미세하게 다를 수 있다 → 상세의 종가에 맞춘다
                rc = cls[i]
                rh = max(rh, ro, rc)
                rl = min(rl, ro, rc)
            elif abs(rc - cls[i]) > 0.02 + abs(cls[i]) * 0.002:
                return None, f"close mismatch {ds} {rc} vs {cls[i]}"
        o.append(ro)
        h.append(rh)
        l.append(rl)
        v.append(int(round(float(vv))) if vv is not None and np.isfinite(vv) and float(vv) > 0 else 0)
    return {"o": o, "h": h, "l": l, "v": v}, "ok"


def main():
    args = sys.argv[1:]
    dry = "--dry" in args
    limit = None
    if "--limit" in args:
        limit = int(args[args.index("--limit") + 1])
    files = sorted(f for f in os.listdir(DETAIL) if f.endswith(".json"))
    tickers = [f[:-5] for f in files]
    if limit:
        tickers = tickers[:limit]
    print(f"detail files: {len(tickers)} · dry={dry}")
    ok = skip = 0
    skipped = []
    before = after = 0
    CH = 100
    for i in range(0, len(tickers), CH):
        chunk = tickers[i:i + CH]
        frames, miss = download_chunk(chunk)
        print(f"  chunk {i // CH + 1}/{(len(tickers) + CH - 1) // CH}: +{len(frames)} miss {len(miss)}")
        for t in chunk:
            path = os.path.join(DETAIL, f"{t}.json")
            with open(path, encoding="utf-8") as fh:
                det = json.load(fh)
            sub = frames.get(t)
            if sub is None:
                skip += 1
                skipped.append(f"{t}: nodata")
                continue
            cb, why = build_cb(det, sub)
            if cb is None:
                skip += 1
                skipped.append(f"{t}: {why}")
                continue
            before += os.path.getsize(path)
            det["cb"] = cb
            out = json.dumps(det, ensure_ascii=False, separators=(",", ":"))
            after += len(out.encode("utf-8"))
            if not dry:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(out)
            ok += 1
        time.sleep(0.5)
    print(f"candles filled: {ok} · skipped: {skip} · size {before / 1024:.0f}KB → {after / 1024:.0f}KB")
    if skipped:
        print("skipped:", ", ".join(skipped[:40]), ("… +%d" % (len(skipped) - 40)) if len(skipped) > 40 else "")


if __name__ == "__main__":
    main()
