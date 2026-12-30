#!/usr/bin/env python3
"""🏝️ 보물섬 — 전문가 필터 5종 역사적 백테스트 → data/backtest.json

- 유니버스(scripts/universe.json) 전체 종목의 5년 일봉으로 최근 LOOKBACK(504거래일 ≈ 2년) 구간을
  5거래일 간격으로 표본 추출(신호 겹침 완화)해, '4박자 직전/돌파(im+cr ≥ 1)' 신호에 대해
  전문가 필터별 이후 5·10·20거래일 수익률·승률(ret > 0%)·평균 최대낙폭(MDD)을 측정한다.

  비교 그룹 (모두 '4박자 신호' 위에서 비교, benchmark 만 신호 무관)
    1) base_all (전체 Stage) vs stage2 (상승) vs stage4 (하락)
    2) rvol_hi (≥1.5x) vs rvol_lo (<1.0x)
    3) adx_hi (≥20) vs adx_lo (<15)
    4) wk_bull (주봉 3~4개 강세) vs wk_bear (주봉 0~1개)
    5) overheat (RSI≥70 또는 Sto %K≥80) vs cool (비과열)

- 결정론적(랜덤 없음), 미래 데이터 누출 없음:
  · 지표는 해당 봉까지의 데이터만 사용 (scan.py 와 같은 공식·같은 상태 함수 state_series 공유)
  · 주봉 일치는 금요일 종가로 '완료된 주봉'만 사용해 일봉에 매핑(진행 중인 주봉 미사용)
  · 진입 표본은 마지막 봉(장중일 수 있음)을 제외하고 20거래일 앞선 봉까지 결과가 있는 봉만
- 수수료·슬리피지·세금 미반영. 과거 성과가 미래 수익을 보장하지 않는다.

사용: python3 scripts/backtest.py   (cwd 무관 — 스크립트 위치 기준)
"""
import json
import os
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scan as ti  # noqa: E402  (지표·상태 규칙 공유)

ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = ZoneInfo("Asia/Seoul")

LOOKBACK = 504      # 거래일 (약 2년)
STEP = 5            # 거래일 간격 표본
HORIZONS = (5, 10, 20)
WARMUP = 230        # SMA200 + 20봉 전 비교 최소 봉 수
CH = 120
PERIOD = "5y"

# (id, 그룹 제목, 라벨) — rows 출력 순서
GROUPS = [
    ("benchmark", "기준선", "전체 종목 (신호 무관)"),
    ("base_all", "4박자 신호", "4박자 직전/돌파 전체"),
    ("stage2", "① 추세 · Weinstein Stage", "Stage 2 (상승 추세)"),
    ("stage4", "① 추세 · Weinstein Stage", "Stage 4 (하락 추세)"),
    ("rvol_hi", "② 거래량 · RVOL", "RVOL ≥ 1.5배"),
    ("rvol_lo", "② 거래량 · RVOL", "RVOL < 1.0배"),
    ("adx_hi", "③ 추세강도 · ADX", "ADX ≥ 20 (추세)"),
    ("adx_lo", "③ 추세강도 · ADX", "ADX < 15 (횡보)"),
    ("wk_bull", "④ 주봉 일치 · Elder Triple Screen", "주봉 3~4개 강세 (일치)"),
    ("wk_bear", "④ 주봉 일치 · Elder Triple Screen", "주봉 0~1개 (역행)"),
    ("cool", "⑤ 과열 추격 경고", "비과열 (RSI<70 · K<80)"),
    ("overheat", "⑤ 과열 추격 경고", "과열 (RSI≥70 · K≥80)"),
    # ── v6 거장 기법 4종 — 각 신호 vs 보완집합 (같은 4박자 표본 위) ──
    ("v6_bb_squeeze", "⑥ v6 · BB 스퀴즈 (John Carter)", "BB 스퀴즈 (폭 ≤ 120일 15분위)"),
    ("v6_bb_squeeze_no", "⑥ v6 · BB 스퀴즈 (John Carter)", "BB 스퀴즈 아님"),
    ("v6_bull_div", "⑦ v6 · 상승 다이버전스 (RSI·MACD)", "상승 다이버전스"),
    ("v6_bull_div_no", "⑦ v6 · 상승 다이버전스 (RSI·MACD)", "다이버전스 없음"),
    ("v6_obv_acc", "⑧ v6 · OBV 매집", "OBV 매집"),
    ("v6_obv_acc_no", "⑧ v6 · OBV 매집", "OBV 매집 아님"),
    ("v6_chart_pat", "⑨ v6 · W 바닥 / 컵앤핸들", "W 또는 컵 패턴"),
    ("v6_chart_pat_no", "⑨ v6 · W 바닥 / 컵앤핸들", "패턴 없음"),
    ("v6_chart_w", "⑨ v6 · W 바닥 / 컵앤핸들", "W 이중바닥"),
    ("v6_chart_cup", "⑨ v6 · W 바닥 / 컵앤핸들", "컵앤핸들"),
]


def prep(df: pd.DataFrame):
    """일봉 DataFrame → 시점별 특징 배열·전방 수익률/낙폭 (모두 미래 누출 없음)."""
    df = df.copy()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    n = len(df)
    c = df["Close"].astype(float)
    h = df["High"].astype(float)
    l = df["Low"].astype(float)
    v = df["Volume"].astype(float)
    cv = c.to_numpy(dtype=float)
    ind = ti.calc_indicators(df)

    # 4박자 상태 (라이브 스캐너와 같은 함수)
    st_adx = ti.state_series(ind["pdi"], ind["mdi"], ti.TH_ADX)
    st_sto = ti.state_series(ind["k"], ind["kd"], ti.TH_STO)
    st_rsi = ti.state_series(ind["rsi"], ind["rsis"], ti.TH_RSI)
    macd_std20 = ind["macd"].rolling(20).std()
    th_macd = np.maximum(cv * 0.004, 0.5 * macd_std20.fillna(0).to_numpy(dtype=float))
    st_macd = ti.state_series(ind["macd"], ind["msig"], th_macd)
    beats = np.zeros(n, dtype=np.int8)
    for arr in (st_adx, st_sto, st_rsi, st_macd):
        beats += ((arr == ti.IMMINENT) | (arr == ti.CROSSED)).astype(np.int8)

    # Weinstein Stage
    sma50 = c.rolling(50).mean().to_numpy(dtype=float)
    sma150 = c.rolling(150).mean().to_numpy(dtype=float)
    sma200 = c.rolling(200).mean().to_numpy(dtype=float)
    sma200_prev = np.full(n, np.nan)
    if n > 20:
        sma200_prev[20:] = sma200[:-20]
    above150 = cv > sma150
    above200 = cv > sma200
    stack_up = (sma50 > sma150) & (sma150 > sma200)
    stack_down = (sma50 < sma150) & (sma150 < sma200)
    ma200_rise = sma200 > sma200_prev
    ok = np.isfinite(sma50) & np.isfinite(sma150) & np.isfinite(sma200) & np.isfinite(sma200_prev)
    stage = np.zeros(n, dtype=np.int8)
    s2 = ok & above150 & above200 & stack_up & ma200_rise
    s4 = ok & (~above150) & (~above200) & (stack_down | (~ma200_rise))
    s3 = ok & (~s2) & (~s4) & above200
    s1 = ok & (~s2) & (~s4) & (~s3)
    stage[s2] = 2
    stage[s4] = 4
    stage[s3] = 3
    stage[s1] = 1

    # RVOL (직전 20거래일 평균 대비 당일 거래량)
    vprev = v.shift(1).rolling(20).mean().to_numpy(dtype=float)
    vv = v.to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        rvol = np.where((vprev > 0) & (vv > 0), vv / vprev, np.nan)

    adx = ind["adx"].to_numpy(dtype=float)
    overheat = (ind["k"].to_numpy(dtype=float) >= 80) | (ind["rsi"].to_numpy(dtype=float) >= 70)

    # 주봉 4박자 — 금요일 종가로 '완료된 주봉'만 일봉에 ffill (사전 누출 차단)
    weekly_bull = np.full(n, np.nan)
    try:
        w = df.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min",
                                      "Close": "last", "Volume": "sum"}).dropna(subset=["Close"])
        if len(w) >= 30:
            wi = ti.calc_indicators(w)
            wb = ((wi["pdi"] > wi["mdi"]).astype(float)
                  + (wi["k"] > wi["kd"]).astype(float)
                  + (wi["rsi"] > wi["rsis"]).astype(float)
                  + (wi["macd"] > wi["msig"]).astype(float))
            wb = wb.where(np.isfinite(wi["pdi"]) & np.isfinite(wi["macd"]))
            weekly_bull = wb.reindex(df.index, method="ffill").to_numpy(dtype=float)
    except Exception:  # noqa: BLE001
        pass

    # v6 거장 기법 4종 (scan.py 와 같은 함수 — 미래 누출 없음)
    v6 = ti.v6_series(df, ind)

    # 전방 수익률(종가→종가) · 전방 최대낙폭(진입 종가 대비 이후 h일 최저 Low)
    fwd, mdd = {}, {}
    for hz in HORIZONS:
        fr = np.full(n, np.nan)
        if n > hz:
            fr[:-hz] = cv[hz:] / cv[:-hz] - 1.0
        fwd[hz] = fr
        lmin = l.rolling(hz).min().shift(-hz).to_numpy(dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            mdd[hz] = np.where(cv > 0, np.minimum(0.0, lmin / cv - 1.0), np.nan)

    return {
        "dates": df.index, "n": n, "beats": beats, "stage": stage, "rvol": rvol,
        "adx": adx, "overheat": overheat, "wk": weekly_bull, "fwd": fwd, "mdd": mdd,
        "bb_squeeze": np.asarray(v6["bb_squeeze"], dtype=bool),
        "bull_div": np.asarray(v6["bull_div"], dtype=bool),
        "obv_acc": np.asarray(v6["obv_acc"], dtype=bool),
        "w": np.asarray(v6["w"], dtype=bool),
        "cup": np.asarray(v6["cup"], dtype=bool),
        "chart_pat": np.asarray(v6["chart_pat"], dtype=bool),
    }


def build_masks(f):
    """그룹별 진입 불리언 배열 (모두 '4박자 신호(beats≥1)' 위에서 비교)."""
    base = f["beats"] >= 1
    m = {
        "benchmark": np.ones(f["n"], dtype=bool),
        "base_all": base,
        "stage2": base & (f["stage"] == 2),
        "stage4": base & (f["stage"] == 4),
        "rvol_hi": base & np.isfinite(f["rvol"]) & (f["rvol"] >= 1.5),
        "rvol_lo": base & np.isfinite(f["rvol"]) & (f["rvol"] < 1.0),
        "adx_hi": base & np.isfinite(f["adx"]) & (f["adx"] >= 20),
        "adx_lo": base & np.isfinite(f["adx"]) & (f["adx"] < 15),
        "wk_bull": base & np.isfinite(f["wk"]) & (f["wk"] >= 3),
        "wk_bear": base & np.isfinite(f["wk"]) & (f["wk"] <= 1),
        "overheat": base & f["overheat"],
        "cool": base & (~f["overheat"]),
        # v6 거장 기법 4종 vs 보완집합
        "v6_bb_squeeze": base & f["bb_squeeze"],
        "v6_bb_squeeze_no": base & ~f["bb_squeeze"],
        "v6_bull_div": base & f["bull_div"],
        "v6_bull_div_no": base & ~f["bull_div"],
        "v6_obv_acc": base & f["obv_acc"],
        "v6_obv_acc_no": base & ~f["obv_acc"],
        "v6_chart_pat": base & f["chart_pat"],
        "v6_chart_pat_no": base & ~f["chart_pat"],
        "v6_chart_w": base & f["w"],
        "v6_chart_cup": base & f["cup"],
    }
    return m


def build_combo_masks(f, ids):
    """v6 조합 검증 — 비과열 + ADX≥20 (+ 승격 신호)."""
    base = f["beats"] >= 1
    cool = ~f["overheat"]
    adx_ok = np.isfinite(f["adx"]) & (f["adx"] >= 20)
    sig = np.ones(f["n"], dtype=bool)
    for sid in ids:
        sig = sig & f[sid].astype(bool)
    return {
        "v6_combo_cool_adx": base & cool & adx_ok,
        "v6_combo_plus_best": base & cool & adx_ok & sig,
    }


def build_insights(rows, lookback, n_tickers, base_n):
    g = {r["id"]: r for r in rows}
    pairs = [
        ("과열 추격 경고(비과열 vs 과열)", "cool", "overheat"),
        ("거래량 확인(RVOL ≥1.5배 vs <1.0배)", "rvol_hi", "rvol_lo"),
        ("추세강도(ADX ≥20 vs <15)", "adx_hi", "adx_lo"),
        ("추세(Stage 2 vs Stage 4)", "stage2", "stage4"),
        ("주봉 일치(3~4개 vs 0~1개)", "wk_bull", "wk_bear"),
    ]
    scored = []
    for nm, aid, bid in pairs:
        a, b = g.get(aid), g.get(bid)
        if not a or not b or a.get("h20_win") is None or b.get("h20_win") is None:
            continue
        if not a.get("n") or not b.get("n"):
            continue
        scored.append((a["h20_win"] - b["h20_win"], nm, a, b))
    scored.sort(key=lambda x: -x[0])
    out = []
    if scored:
        sp, nm, a, b = scored[0]
        out.append(
            f"가장 잘 통한 필터는 {nm}: 20거래일 승률 {a['h20_win']}% vs {b['h20_win']}% ({sp:+.1f}%p), "
            f"평균 수익 {a['h20_avg']:+.2f}% vs {b['h20_avg']:+.2f}%.")
        if len(scored) > 1:
            sp2, nm2, a2, b2 = scored[1]
            out.append(
                f"다음은 {nm2}: 20거래일 승률 {a2['h20_win']}% vs {b2['h20_win']}% ({sp2:+.1f}%p), "
                f"평균 {a2['h20_avg']:+.2f}% vs {b2['h20_avg']:+.2f}%.")
    base, bench = g.get("base_all"), g.get("benchmark")
    neg = [(nm, a, b) for sp, nm, a, b in scored if sp < 0]
    if neg:
        nm, a, b = neg[0]
        s3 = (f"반면 이 기간엔 {nm} 필터가 오히려 낮았습니다(승률 {a['h20_win']}% vs {b['h20_win']}%)")
        if len(neg) > 1:
            nm_b, a_b, b_b = neg[1]
            s3 += f"; {nm_b}도 {a_b['h20_win']}% vs {b_b['h20_win']}%로 낮았습니다"
        else:
            s3 += "습니다"
        if base and bench and base.get("h20_win") is not None and bench.get("h20_win") is not None:
            s3 += f". 4박자 신호 전체 20일 승률은 {base['h20_win']}% (기준선 {bench['h20_win']}%, 평균 {base['h20_avg']:+.2f}%)"
        out.append(s3 + ".")
    elif base and bench and base.get("h20_win") is not None and bench.get("h20_win") is not None:
        out.append(
            f"4박자 신호 전체의 20일 승률은 {base['h20_win']}% (평균 {base['h20_avg']:+.2f}%), "
            f"신호 무관 기준선 {bench['h20_win']}% ({bench['h20_avg']:+.2f}%) 대비 "
            f"{base['h20_win'] - bench['h20_win']:+.1f}%p.")
    return out[:3]


def evaluate_v6_promotion(rows):
    """v6 4종 실측 심사 — 20일 승률 우위(신호 − 보완집합) ≥ +1.0%p AND 표본 n ≥ 200 → 승격."""
    g = {r["id"]: r for r in rows}
    rule = ti.PROMOTION_RULE
    out = []
    for sid, label in ti.V6_SIGNALS:
        a, b = g.get("v6_" + sid), g.get("v6_" + sid + "_no")
        if not a or not b or a.get("h20_win") is None or b.get("h20_win") is None:
            continue
        edge = round(a["h20_win"] - b["h20_win"], 1)
        out.append({
            "id": sid, "label": label,
            "n": a["n"], "comp_n": b["n"],
            "win20": a["h20_win"], "comp_win": b["h20_win"], "edge20": edge,
            "win10": a["h10_win"], "comp_win10": b["h10_win"],
            "win5": a["h5_win"], "comp_win5": b["h5_win"],
            "avg20": a["h20_avg"], "comp_avg": b["h20_avg"],
            "dd20": a["h20_dd"], "comp_dd": b["h20_dd"],
            "promoted": bool(edge >= rule["min_edge_pp"] - 1e-9 and a["n"] >= rule["min_n"]),
        })
    return out


def build_v6_insights(promo, rows, winners):
    """v6 4종 — 이 기간에 실제로 통한 것 / 안 통한 것을 솔직하게."""
    g = {r["id"]: r for r in rows}
    out = []
    for p in promo:
        if p["promoted"]:
            verdict = f"승격 — 종합 점수 +{ti.V6_BONUS_PTS:.0f}점"
        elif p["edge20"] > 0:
            verdict = "표시만 (기준 미달)"
        else:
            verdict = "표시만 (우위 없음)"
        out.append(
            f"v6 {p['label']}: 20일 승률 {p['win20']}% vs {p['comp_win']}% ({p['edge20']:+.1f}%p), "
            f"평균 {p['avg20']:+.2f}% vs {p['comp_avg']:+.2f}%, 20일 MDD {p['dd20']}% vs {p['comp_dd']}%, "
            f"n {p['n']:,} → {verdict}."
        )
    if promo:
        w = [p["label"] for p in promo if p["promoted"]]
        info = [p["label"] for p in promo if not p["promoted"]]
        if w:
            out.append(
                f"v6 4종 중 승격 기준(20일 승률 우위 ≥ +{ti.PROMOTION_RULE['min_edge_pp']:.1f}%p & n ≥ {ti.PROMOTION_RULE['min_n']})을 "
                f"통과한 신호: {', '.join(w)} → 종합 점수 가점 +{ti.V6_BONUS_PTS:.0f}점. "
                f"나머지({', '.join(info)})는 표시만(정보용)."
            )
        else:
            out.append(
                f"v6 4종 모두 승격 기준(20일 승률 우위 ≥ +{ti.PROMOTION_RULE['min_edge_pp']:.1f}%p & n ≥ {ti.PROMOTION_RULE['min_n']}) "
                "미달 — 점수·엄선에 반영하지 않고 정보 표시만 합니다."
            )
    a, b = g.get("v6_combo_cool_adx"), g.get("v6_combo_plus_best")
    if a and b and a.get("h20_win") is not None and b.get("h20_win") is not None:
        out.append(
            f"조합 검증 — 4박자+비과열+ADX≥20: 20일 승률 {a['h20_win']}% (평균 {a['h20_avg']:+.2f}%, n {a['n']:,}) → "
            f"여기에 최고 신호를 더하면 {b['h20_win']}% (평균 {b['h20_avg']:+.2f}%, n {b['n']:,}, {b['h20_win'] - a['h20_win']:+.1f}%p)."
        )
    return out


def _acc_new(groups):
    return ({gid: {hz: [0, 0, 0.0, 0.0] for hz in HORIZONS} for gid, _, _ in groups},
            {gid: 0 for gid, _, _ in groups})


def _accumulate(prepped, groups, mask_fn, acc=None, acc_n=None):
    """그룹별 누적: acc[gid][hz] = [n, wins, sum_ret, sum_mdd]."""
    if acc is None or acc_n is None:
        acc, acc_n = _acc_new(groups)
    for f in prepped:
        idx = f.get("sample_idx")
        if idx is None or len(idx) == 0:
            continue
        masks = mask_fn(f)
        for gid, mask in masks.items():
            if gid not in acc:
                continue
            sel = idx[mask[idx]]
            if len(sel) == 0:
                continue
            acc_n[gid] += int(len(sel))
            for hz in HORIZONS:
                r = f["fwd"][hz][sel]
                d = f["mdd"][hz][sel]
                valid = np.isfinite(r) & np.isfinite(d)
                if not valid.any():
                    continue
                rv = r[valid]
                a = acc[gid][hz]
                a[0] += int(valid.sum())
                a[1] += int((rv > 0).sum())
                a[2] += float(rv.sum())
                a[3] += float(d[valid].sum())
    return acc, acc_n


def _rows_from(acc, acc_n, groups):
    rows = []
    for gid, grp, label in groups:
        row = {"id": gid, "grp": grp, "label": label, "n": int(acc_n[gid])}
        for hz in HORIZONS:
            n_, win, s, dds = acc[gid][hz]
            if n_ > 0:
                row[f"h{hz}_win"] = round(win / n_ * 100, 1)
                row[f"h{hz}_avg"] = round(s / n_ * 100, 2)
                row[f"h{hz}_dd"] = round(dds / n_ * 100, 2)
            else:
                row[f"h{hz}_win"] = None
                row[f"h{hz}_avg"] = None
                row[f"h{hz}_dd"] = None
        rows.append(row)
    return rows


def main():
    t0 = time.time()
    uni = json.load(open(os.path.join(HERE, "universe.json"), encoding="utf-8"))
    all_rows = uni["tickers"]
    etf_n = sum(1 for r in all_rows if r.get("asset") == "etf")
    # v7: 백테스트는 개별주 유니버스만 — 기존 51,637건 개별주 비교와 같은 기준(사과 대 사과)
    tickers = [r["t"] for r in all_rows if r.get("asset") != "etf"]
    print(f"backtest universe: {len(tickers)} stock tickers (ETF {etf_n} excluded) · lookback {LOOKBACK}d · step {STEP}d")

    frames, failed = {}, []
    for i in range(0, len(tickers), CH):
        chunk = tickers[i:i + CH]
        got, miss = ti.download_chunk(chunk, PERIOD)
        frames.update(got)
        failed.extend(miss)
        print(f"  chunk {i // CH + 1}/{(len(tickers) + CH - 1) // CH}: +{len(got)} fail {len(miss)}")

    prepped, dates_seen = [], []
    for t in tickers:
        df = frames.get(t)
        if df is None or len(df) < WARMUP + 25:
            continue
        try:
            f = prep(df)
        except Exception as e:  # noqa: BLE001
            print(f"  !! {t}: {e}", file=sys.stderr)
            continue
        n = f["n"]
        max_i = n - 1 - 20          # 마지막 봉(장중 가능)을 전방 20일 창에서 제외
        start_i = max(WARMUP, max_i - LOOKBACK + 1)
        if max_i <= start_i:
            continue
        idx = np.arange(max_i, start_i - 1, -STEP, dtype=int)
        f["sample_idx"] = idx
        prepped.append(f)
        dates_seen.extend(f["dates"][idx].strftime("%Y-%m-%d").tolist())
    frames = {}
    used_tickers = len(prepped)

    # 1차: 고정 그룹 (v5 전문가 필터 5종 + v6 거장 기법 4종 vs 보완집합)
    acc, acc_n = _acc_new(GROUPS)
    acc, acc_n = _accumulate(prepped, GROUPS, build_masks, acc, acc_n)
    rows = _rows_from(acc, acc_n, GROUPS)

    # v6 승격 심사(증거 기반) + 조합 검증
    promo = evaluate_v6_promotion(rows)
    winners = [p["id"] for p in promo if p["promoted"]]
    if winners:
        combo_ids = winners
        combo_note = "승격 신호(" + "·".join(p["label"] for p in promo if p["promoted"]) + ")"
    elif promo:
        cand = [p for p in promo if p["n"] >= ti.PROMOTION_RULE["min_n"]]
        best = max(cand or promo, key=lambda p: p["edge20"])
        combo_ids = [best["id"]]
        combo_note = "최고 신호(" + best["label"] + ")"
    else:
        combo_ids = []
        combo_note = "신호 없음"
    if combo_ids:
        combo_groups = [
            ("v6_combo_cool_adx", "⑩ v6 · 조합 검증", "4박자 + 비과열 + ADX≥20"),
            ("v6_combo_plus_best", "⑩ v6 · 조합 검증", "4박자 + 비과열 + ADX≥20 + " + combo_note),
        ]
        c_acc, c_n = _acc_new(combo_groups)
        c_acc, c_n = _accumulate(prepped, combo_groups, lambda f: build_combo_masks(f, combo_ids), c_acc, c_n)
        rows += _rows_from(c_acc, c_n, combo_groups)

    base_n = acc_n.get("base_all", 0)
    insights = build_insights(rows, LOOKBACK, used_tickers, base_n) + build_v6_insights(promo, rows, winners)
    now_kst = datetime.now(KST)
    groups_txt = {
        "benchmark": "신호 조건 없이 모든 종목·모든 표본일 (비교 기준선)",
        "base_all": "4박자 직전/돌파 신호 전체 (Stage 무관)",
        "stage2": "Stage 2: 종가>150·200일선, 50>150>200일선, 200일선 20봉 전 대비 상승",
        "stage4": "Stage 4: 종가<150·200일선 그리고 이평선 역배열 또는 200일선 하락",
        "rvol_hi": "당일 거래량 ≥ 직전 20거래일 평균 × 1.5",
        "rvol_lo": "당일 거래량 < 직전 20거래일 평균 × 1.0",
        "adx_hi": "ADX(14) ≥ 20",
        "adx_lo": "ADX(14) < 15",
        "wk_bull": "완료된 주봉(W-FRI) 4박자 중 강세 3~4개",
        "wk_bear": "완료된 주봉(W-FRI) 4박자 중 강세 0~1개",
        "overheat": "Sto %K ≥ 80 또는 RSI ≥ 70",
        "cool": "Sto %K < 80 그리고 RSI < 70",
        "v6_criteria": ti.v6_criteria_text(),
        "v6_combo": combo_note + " (신호: " + ", ".join(combo_ids) + ")",
    }
    payload = {
        "updated_at_kst": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        "sample_tickers": used_tickers,
        "lookback_days": LOOKBACK,
        "sample_step_days": STEP,
        "horizons": list(HORIZONS),
        "data_from": min(dates_seen) if dates_seen else None,
        "data_to": max(dates_seen) if dates_seen else None,
        "signal_def": "4박자(ADX·Sto·RSI·MACD) 중 1개 이상 직전(imminent) 또는 최근 3봉 내 돌파(crossed) — 라이브 스캐너와 같은 공식·상태 함수",
        "groups": groups_txt,
        "metrics": "h{5,10,20}_win = 전방 수익률 > 0% 비율(%), h*_avg = 평균 수익률(%), h*_dd = 평균 최대낙폭(진입 종가 대비 이후 h일 최저 Low, min(0, 최저/종가−1), %)",
        "sample_note": f"최근 {LOOKBACK}거래일을 {STEP}거래일 간격으로 표본 추출 · 사용 종목 {used_tickers} · 4박자 신호 표본 {base_n:,}건",
        "caveats": (
            "결정론적·사전 누출 없음(지표·주봉·피벗 모두 해당 시점까지 데이터만, 주봉은 완료된 주만, 피벗 저점은 확정된 뒤에만, 마지막 봉 제외). "
            "수수료·슬리피지·세금 미반영, 5거래일 간격 표본이라 일부 구간 겹침. 과거 성과가 미래 수익을 보장하지 않습니다."
        ),
        "v6": {
            "rule": (f"20거래일 승률 우위(신호 − 보완집합) ≥ +{ti.PROMOTION_RULE['min_edge_pp']:.1f}%p AND 표본 n ≥ {ti.PROMOTION_RULE['min_n']} → 승격(sc 가점)"),
            "signals": promo,
            "promoted": winners,
            "info_only": [p["id"] for p in promo if not p["promoted"]],
            "bonus_pts": ti.V6_BONUS_PTS,
            "combo": {"ids": combo_ids, "note": combo_note,
                      "rows": [r for r in rows if r["id"].startswith("v6_combo_")]},
            "criteria": ti.v6_criteria_text(),
        },
        "rows": rows,
        "insights": insights,
    }
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "backtest.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    size_kb = os.path.getsize(os.path.join(DATA, "backtest.json")) / 1024
    print(f"done in {time.time() - t0:.1f}s · tickers {used_tickers}/{len(tickers)} · failed {len(failed)} · "
          f"window {payload['data_from']}~{payload['data_to']} · backtest.json {size_kb:.1f}KB")
    for r in rows:
        print(f"  {r['id']:20s} n={r['n']:6d}  5d {r['h5_win']}%/{r['h5_avg']:+.2f}%  "
              f"10d {r['h10_win']}%/{r['h10_avg']:+.2f}%  20d {r['h20_win']}%/{r['h20_avg']:+.2f}%  dd20 {r['h20_dd']}%")
    print("  v6 promoted:", winners or "none")
    for s in insights:
        print("  ›", s)


if __name__ == "__main__":
    main()
