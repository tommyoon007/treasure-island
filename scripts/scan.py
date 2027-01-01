#!/usr/bin/env python3
"""🏝️ 보물섬 — 미국 보물주 발굴 스캐너.

삼성증권(mPOP) 해외주식 차트의 지표 4종을 **화면 실측값으로 역검증**한 공식 그대로 계산한다
(2026-12-30 AAPL 스크린샷 대조: ADX 23.12 · MACD -1.34 · RSI 38.11 · Sto %K 73.11 전부 소수 둘째 자리까지 일치,
크로스 화살표 위치도 16/16·8/8 일치):

  1) ADX(14) / ADX_PDI(14) / ADX_MDI(14)
     - TR·+DM·-DM 각각 EMA(14, span) → PDI = 100·EMA(+DM)/EMA(TR), MDI = 100·EMA(-DM)/EMA(TR)
     - DX = 100·|PDI−MDI|/(PDI+MDI), ADX = EMA(DX, 14, span)   ← Wilder RMA(1/14)가 아니라 span=14 EMA
  2) Sto %K(10,5) / Sto %D(5)
     - raw %K(10) = (C−LL10)/(HH10−LL10)×100 , %K = EMA(raw, span=5), %D = EMA(%K, span=5)
  3) RSI(14) / Signal(6)
     - RSI(14) = 커틀러 방식(상승폭·하락폭 14일 단순평균) , Signal(6) = EMA(RSI, span=6)
  4) MACD(12,26) / Signal(9)
     - MACD = EMA(12)−EMA(26), Signal = EMA(MACD, span=9)

이동평균: 일봉 SMA 20·50·120·150·200·300, 주봉(W-FRI) SMA 150·300.

산출물
  data/data.json        전체 종목 요약(가벼운 키) — Pages/웹앱/미니앱 백엔드
  data/detail/<T>.json  종목별 최근 70봉 지표·이평선 시계열(상세 모달 미니차트)
                        + cb{o,h,l,v} 최근 60봉 캔들 OHLC·거래량 (v7 미니 캔들)
"""
import bisect
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yfinance as yf

from regime import RULE_TEXT as REGIME_RULE_TEXT, build_regime as build_regime_v9

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
DETAIL = os.path.join(DATA, "detail")
KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")
UA = "Mozilla/5.0 (compatible; treasure-island-scanner/1.0)"

STAGE_KO = {1: "바닥/횡보", 2: "상승", 3: "고점/둔화", 4: "하락"}
SECTOR_KO = {
    "Information Technology": "기술", "Health Care": "헬스케어", "Financials": "금융",
    "Consumer Discretionary": "임의소비", "Consumer Staples": "필수소비", "Industrials": "산업재",
    "Energy": "에너지", "Materials": "소재", "Utilities": "유틸리티", "Real Estate": "부동산",
    "Communication Services": "커뮤니케이션", "Nasdaq-100": "기술",
    # v7 ETF 팩 섹터 라벨
    "Index ETF": "지수 ETF", "Sector ETF": "섹터 ETF", "Macro ETF": "매크로 ETF",
}
# 상태 코드 (state code)
FALLING, IMMINENT, CROSSED, RISING = 0, 1, 2, 3
STATE_KO = {0: "관망", 1: "직전", 2: "돌파", 3: "상승"}
TH_STO = 8.0     # Sto gap <= 8
TH_RSI = 4.0     # RSI gap <= 4
TH_ADX = 6.0     # PDI·MDI gap <= 6
DETAIL_BARS = 70
CANDLE_BARS = 60   # v7 미니 캔들 — 최근 60거래봉 OHLCV (data/detail/<T>.json → cb)


# ───────────────────────────── 지표 ─────────────────────────────
def ema(s: pd.Series, span: int) -> pd.Series:
    return s.ewm(span=span, adjust=False).mean()


def calc_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """df: DatetimeIndex, columns Open/High/Low/Close. 삼성증권 공식 그대로."""
    c, h, l = df["Close"].astype(float), df["High"].astype(float), df["Low"].astype(float)
    out = pd.DataFrame(index=df.index)

    # 1) RSI(14) 커틀러(단순평균) + Signal EMA6
    d = c.diff()
    up = d.clip(lower=0)
    dn = (-d).clip(lower=0)
    ag = up.rolling(14).mean()
    al = dn.rolling(14).mean()
    rs = ag / al.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    rsi = rsi.where(al != 0, 100.0)
    out["rsi"] = rsi
    out["rsis"] = ema(rsi, 6)

    # 2) MACD(12,26) + Signal(9)
    macd = ema(c, 12) - ema(c, 26)
    out["macd"] = macd
    out["msig"] = ema(macd, 9)

    # 3) Sto %K(10,5) + %D(5)
    ll = l.rolling(10).min()
    hh = h.rolling(10).max()
    rng = (hh - ll).replace(0, np.nan)
    rk = ((c - ll) / rng * 100).fillna(50.0)
    k = ema(rk, 5)
    out["k"] = k
    out["kd"] = ema(k, 5)

    # 4) ADX(14)/PDI/MDI — EMA(span=14) 기반
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    upm = h.diff()
    dnm = -l.diff()
    pdm = pd.Series(np.where((upm > dnm) & (upm > 0), upm, 0.0), index=df.index)
    mdm = pd.Series(np.where((dnm > upm) & (dnm > 0), dnm, 0.0), index=df.index)
    atr = ema(tr, 14)
    pdi = 100 * ema(pdm, 14) / atr
    mdi = 100 * ema(mdm, 14) / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    out["pdi"] = pdi
    out["mdi"] = mdi
    out["adx"] = ema(dx.fillna(0), 14)
    out["atr"] = atr          # ATR(14) = EMA(TR, 14) — 손절·목표(R:R) 계산용
    return out


def state_of(line: pd.Series, sig: pd.Series, th: float) -> tuple:
    """(state, bars_since_last_cross(+1/-1 sign), gap, prev_gap)."""
    L = line.to_numpy(dtype=float)
    S = sig.to_numpy(dtype=float)
    n = len(L)
    if n < 5 or not np.isfinite(L[-1]) or not np.isfinite(S[-1]):
        return FALLING, 0, np.nan, np.nan
    gap = S[-1] - L[-1]          # + 면 라인이 시그널 아래
    prev_gap = S[-2] - L[-2]
    # 최근 3봉 안 골든크로스?
    crossed_recent = False
    for k in range(0, 3):
        i = n - 1 - k
        if i - 1 < 0:
            break
        if np.isfinite(L[i]) and np.isfinite(S[i]) and np.isfinite(L[i - 1]) and np.isfinite(S[i - 1]):
            if L[i] > S[i] and L[i - 1] <= S[i - 1]:
                crossed_recent = True
                break
    # 최근 3봉 안 크로스라도 현재 봉이 이미 되돌아갔으면(L <= S, gap >= 0) 돌파 상태로 보지 않는다
    if crossed_recent and gap < 0:
        st = CROSSED
    elif gap > 0 and np.isfinite(prev_gap) and gap < prev_gap and gap <= th:
        st = IMMINENT
    elif gap < 0 and np.isfinite(prev_gap) and abs(gap) > abs(prev_gap):
        st = RISING
    else:
        st = FALLING
    return st, gap, prev_gap


def state_series(L, S, th):
    """state_of()를 전 봉에 대해 벡터화한 배열 (0 관망, 1 직전, 2 돌파, 3 상승).

    state_of(L[:i+1], S[:i+1], th) 와 같은 규칙이다(백테스트가 같은 규칙을 쓰도록 공유).
    """
    L = np.asarray(L, dtype=float)
    S = np.asarray(S, dtype=float)
    n = len(L)
    out = np.zeros(n, dtype=np.int8)
    if n < 2:
        return out
    if np.ndim(th):
        th_arr = np.asarray(th, dtype=float)
    else:
        th_arr = np.full(n, float(th))
    valid = np.isfinite(L) & np.isfinite(S)
    gap = S - L
    prev = np.full(n, np.nan)
    prev[1:] = gap[:-1]
    cross_up = np.zeros(n, dtype=bool)
    cross_up[1:] = valid[1:] & valid[:-1] & (L[1:] > S[1:]) & (L[:-1] <= S[:-1])
    crossed = cross_up.copy()
    crossed[1:] |= cross_up[:-1]
    crossed[2:] |= cross_up[:-2]
    crossed &= valid & (gap < 0)   # 현재 봉도 골든 상태(L > S)일 때만 돌파 상태 유지
    imminent = valid & (gap > 0) & np.isfinite(prev) & (gap < prev) & (gap <= th_arr)
    rising = valid & (gap < 0) & np.isfinite(prev) & (np.abs(gap) > np.abs(prev))
    out[crossed] = CROSSED
    out[imminent & ~crossed] = IMMINENT
    out[rising & ~crossed & ~imminent] = RISING
    return out


def weekly_bull_count(df: pd.DataFrame):
    """주봉(W-FRI) 4박자 중 강세 개수 0~4 (PDI>MDI, Sto K>D, RSI>Sig, MACD>Sig)."""
    try:
        w = df.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min",
                                      "Close": "last", "Volume": "sum"})
        w = w.dropna(subset=["Close"])
        if len(w) < 30:
            return None
        wi = calc_indicators(w)
        last = wi.iloc[-1]
        cnt = 0
        if np.isfinite(last["pdi"]) and np.isfinite(last["mdi"]) and last["pdi"] > last["mdi"]:
            cnt += 1
        if np.isfinite(last["k"]) and np.isfinite(last["kd"]) and last["k"] > last["kd"]:
            cnt += 1
        if np.isfinite(last["rsi"]) and np.isfinite(last["rsis"]) and last["rsi"] > last["rsis"]:
            cnt += 1
        if np.isfinite(last["macd"]) and np.isfinite(last["msig"]) and last["macd"] > last["msig"]:
            cnt += 1
        return cnt
    except Exception:  # noqa: BLE001
        return None


# ───────────────────────────── v6 거장 기법 4종 (공용 — backtest.py 와 공유) ─────────────────────────────
# 1) bb_squeeze  — John Carter Bollinger Band Squeeze
# 2) bull_div    — RSI(14) 커틀러 / MACD(12,26) 상승 다이버전스 (확정 피벗 저점만 — 미래 누출 없음)
# 3) obv_acc     — OBV 기관 매집 (20일 정규화 기울기 vs 주가)
# 4) chart_pat   — 피벗 기반 W(이중바닥) 또는 컵앤핸들 프록시
V6_BB_N = 20            # 볼린저 밴드 기간
V6_BB_K = 2.0           # ±2σ
V6_BB_WIN = 120         # 밴드 폭 백분위 창(직전 120거래일)
V6_BB_PCTILE = 15.0     # 폭 ≤ 15분위 → 스퀴즈
V6_DIV_K = 2            # 스윙 저점 좌우 확인 봉 수 — p 봉 피벗은 p+K 봉부터 확정(누출 없음)
V6_DIV_LOOK = 60        # 피벗 탐색 창: 최근 60거래봉
V6_DIV_MIN_AGE = 10     # 최근 10거래봉 안쪽 피벗은 아직 쓰지 않음(탐색 창 10~60거래봉)
V6_DIV_SEP_MIN = 5      # 두 피벗 저점 사이 최소 간격(봉)
V6_DIV_LOW_TOL = 0.005  # 이중바닥 허용 +0.5%
V6_DIV_TYPE_TXT = {0: "", 1: "RSI", 2: "MACD", 3: "BOTH"}
V6_OBV_N = 20
V6_OBV_SLOPE_MIN = 0.02   # OBV 20일 기울기 ≥ 0.02 × 평균거래량/일
V6_OBV_PRICE_MAX = 0.10   # 주가 20일 기울기 ≤ +0.10%/일 (횡보·약세)
V6_W_SEP_MIN, V6_W_SEP_MAX = 15, 60   # W 두 저점 간격(봉)
V6_W_LOW_TOL = 0.035                  # 두 저점 ±3.5%
V6_W_PEAK_MIN = 0.05                  # 중간 고점 ≥ 저점 × 1.05
V6_W_NECK_LO, V6_W_NECK_HI = -0.03, 0.04   # 현재가 ∈ 넥라인 −3%..+4%
V6_W_MAX_AGE = 45                     # 두 번째 저점 확정 후 45봉 이내
V6_CUP_W = (30, 45, 60, 80, 100, 120)  # 컵 바닥 창(봉)
V6_CUP_H = (5, 8, 12, 16, 20)          # 손잡이 창(봉)
V6_CUP_RIM_ZONE = 5                    # 왼·오른쪽 림 = 각 5봉 최고가
V6_CUP_RIM_TOL = 0.05                  # 좌우 림 ±5%
V6_CUP_DEPTH = (0.10, 0.38)            # 컵 깊이 10~38%
V6_CUP_HANDLE_MAX = 0.12               # 손잡이 되돌림 ≤ 12%
V6_CUP_LOW_POS = (0.30, 0.70)          # 컵 최저점이 바닥 창의 가운데(30~70%)에 — 둥근 바닥
V6_CUP_RIM_TOP = 0.97                  # 림 ≥ 바닥 창 최고가×0.97 (림이 컵의 꼭대기)
V6_CUP_NEAR_LO, V6_CUP_NEAR_HI = 0.95, 1.05   # 종가 ∈ 림 −5%..+5% (돌파 임박)
V6_CUP_HI_MAX = 1.03                   # 손잡이 최고가 ≤ 림×1.03 (아직 돌파 전)
V6_CUP_HANDLE_UPPER = 0.50             # 손잡이 최저가 ≥ 림 − 깊이×0.5 (손잡이는 컵 상단부)
V6_CUP_U_SHAPE = (0.55, 0.45)          # 바닥 앞·뒤 1/5 종가평균 ≥ 저점+깊이×0.55, 가운데 1/5 ≤ 저점+깊이×0.45
V6_BONUS_PTS = 2.0                     # 백테스트 승격 신호 1개당 종합 점수 가점
V6_SIGNALS = [
    ("bb_squeeze", "BB 스퀴즈"),
    ("bull_div", "상승 다이버전스"),
    ("obv_acc", "OBV 매집"),
    ("chart_pat", "W/컵 패턴"),
]
PROMOTION_RULE = {"min_edge_pp": 1.0, "min_n": 200}


def _v6_roll(a, w, fn):
    """끝-포함 rolling (i 기준 직전 w봉) — 앞부분은 NaN."""
    a = np.asarray(a, dtype=float)
    out = np.full(len(a), np.nan)
    if len(a) >= w:
        sw = np.lib.stride_tricks.sliding_window_view(a, w)
        out[w - 1:] = fn(sw, axis=-1)
    return out


def _v6_shift(a, k):
    """a[t-k] (k봉 지연) — 앞 k개는 NaN."""
    a = np.asarray(a, dtype=float)
    out = np.full(len(a), np.nan)
    if k <= 0:
        return a.copy()
    if len(a) > k:
        out[k:] = a[:-k]
    return out


def pivot_low_flags(low, k=V6_DIV_K):
    """스윙 저점: Low[i] < Low[i−1..i−k] 그리고 Low[i] ≤ Low[i+1..i+k].
    i 봉의 피벗은 i+k 봉이 끝나야 확정 — 함수는 전 봉에 대한 확정 가능 여부만 표시한다."""
    l = np.asarray(low, dtype=float)
    n = len(l)
    piv = np.zeros(n, dtype=bool)
    if n < 2 * k + 1:
        return piv
    left = np.ones(n, dtype=bool)
    right = np.ones(n, dtype=bool)
    for j in range(1, k + 1):
        left[j:] &= l[j:] < l[:-j]
        right[:-j] &= l[:-j] <= l[j:]
    piv = np.isfinite(l) & left & right
    piv[:k] = False
    piv[n - k:] = False
    return piv


def bb_series(df) -> dict:
    """John Carter Bollinger Band Squeeze — 20일 BB 폭 (upper−lower)/mid = 4σ/mid.
    직전 120거래일(당일 포함) 폭 백분위 ≤ 15 → squeeze."""
    c = df["Close"].astype(float).to_numpy(dtype=float)
    n = len(c)
    s = pd.Series(c)
    mid = s.rolling(V6_BB_N).mean().to_numpy(dtype=float)
    sd = s.rolling(V6_BB_N).std(ddof=0).to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        width = np.where(mid > 0, (2.0 * V6_BB_K * sd) / mid, np.nan)
    pctile = np.full(n, np.nan)
    if n >= V6_BB_WIN:
        sw = np.lib.stride_tricks.sliding_window_view(width, V6_BB_WIN)
        cur = sw[:, -1]
        ok = np.isfinite(sw).all(axis=1) & np.isfinite(cur)
        cnt = (sw <= cur[:, None]).sum(axis=1)
        pctile[V6_BB_WIN - 1:] = np.where(ok, cnt / float(V6_BB_WIN) * 100.0, np.nan)
    squeeze = np.isfinite(pctile) & (pctile <= V6_BB_PCTILE)
    return {"width": width, "pctile": pctile, "squeeze": squeeze}


def bull_div_series(df, ind=None) -> np.ndarray:
    """상승 다이버전스 코드(0 없음 · 1 RSI · 2 MACD · 3 BOTH).
    최근 10~60거래봉의 '확정된' 스윙 저점만 사용: p1(최근) Low ≤ p0 × 1.005 (동일 저점 +0.5% 이내 허용)이면서
    RSI[p1] > RSI[p0] 또는 MACD[p1] > MACD[p0]. 피벗은 p+K 봉에만 확정되므로 t 시점에 p ≤ t−10 인 것만 쓴다(누출 없음)."""
    if ind is None:
        ind = calc_indicators(df)
    low = df["Low"].astype(float).to_numpy(dtype=float)
    rsi = ind["rsi"].to_numpy(dtype=float)
    macd = ind["macd"].to_numpy(dtype=float)
    n = len(low)
    code = np.zeros(n, dtype=np.int8)
    if n < V6_DIV_LOOK + V6_DIV_K + 2:
        return code
    piv = np.flatnonzero(pivot_low_flags(low, V6_DIV_K))
    if len(piv) < 2:
        return code
    t = np.arange(n)
    hi = np.searchsorted(piv, t - V6_DIV_MIN_AGE, side="right")   # piv ≤ t−10 개수
    lo = np.searchsorted(piv, t - V6_DIV_LOOK, side="left")       # piv < t−60 개수
    has1 = (hi - lo) >= 1
    idx1 = np.clip(hi - 1, 0, len(piv) - 1)
    p1 = np.where(has1, piv[idx1], 0)
    j0 = np.searchsorted(piv, p1 - V6_DIV_SEP_MIN, side="right") - 1   # piv ≤ p1−5
    ok0 = has1 & (j0 >= 0)
    p0 = np.where(ok0, piv[np.clip(j0, 0, len(piv) - 1)], 0)
    ok = ok0 & (p0 >= t - V6_DIV_LOOK) & (p1 - p0 >= V6_DIV_SEP_MIN)
    if not ok.any():
        return code
    tt = np.flatnonzero(ok)
    a, b = p1[tt], p0[tt]
    with np.errstate(invalid="ignore"):
        low_ok = (np.isfinite(low[a]) & np.isfinite(low[b]) & (low[b] > 0)
                  & (low[a] <= low[b] * (1.0 + V6_DIV_LOW_TOL)))
        rsi_ok = np.isfinite(rsi[a]) & np.isfinite(rsi[b]) & (rsi[a] > rsi[b])
        macd_ok = np.isfinite(macd[a]) & np.isfinite(macd[b]) & (macd[a] > macd[b])
    code[tt] = (low_ok & rsi_ok).astype(np.int8) + 2 * (low_ok & macd_ok).astype(np.int8)
    return code


def obv_series(df) -> dict:
    """OBV 기관 매집 — OBV = Σ sign(ΔClose)·Volume.
    obv_trend = 20봉 OLS 기울기 ÷ 20일 평균거래량 (평균거래량 배수/일)
    price_slope = 20봉 OLS 기울기 ÷ 20일 평균가 × 100 (%/일)
    obv_pos = (OBV − 20일 최소) ÷ (20일 최대 − 최소) × 100
    obv_acc = [obv_trend ≥ 0.02 이고 price_slope ≤ +0.10%/일]  또는  [obv_pos ≥ 90 이고 주가가 20일 저점 +5% 이내 또는 20일 레인지 하위 5%]."""
    c = df["Close"].astype(float).to_numpy(dtype=float)
    h = df["High"].astype(float).to_numpy(dtype=float)
    l = df["Low"].astype(float).to_numpy(dtype=float)
    v = df["Volume"].astype(float).to_numpy(dtype=float)
    n = len(c)
    obv = np.zeros(n, dtype=float)
    if n > 1:
        d = np.diff(c)
        sgn = np.sign(d)
        sgn[~np.isfinite(sgn)] = 0.0
        vol = np.where(np.isfinite(v[1:]), v[1:], 0.0)
        obv[1:] = np.cumsum(sgn * vol)
    trend = np.full(n, np.nan)
    pos = np.full(n, np.nan)
    pslope = np.full(n, np.nan)
    acc = np.zeros(n, dtype=bool)
    N = V6_OBV_N
    if n >= N:
        sw_o = np.lib.stride_tricks.sliding_window_view(obv, N)
        sw_c = np.lib.stride_tricks.sliding_window_view(c, N)
        sw_v = np.lib.stride_tricks.sliding_window_view(v, N)
        sw_l = np.lib.stride_tricks.sliding_window_view(l, N)
        sw_h = np.lib.stride_tricks.sliding_window_view(h, N)
        x = np.arange(N, dtype=float) - (N - 1) / 2.0
        den = float((x * x).sum())
        so = (sw_o @ x) / den
        sc = (sw_c @ x) / den
        av = sw_v.mean(axis=1)
        ac = sw_c.mean(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            trend[N - 1:] = np.where(av > 0, so / av, np.nan)
            pslope[N - 1:] = np.where(ac > 0, sc / np.where(ac > 0, ac, 1.0) * 100.0, np.nan)
        mn_o, mx_o = sw_o.min(axis=1), sw_o.max(axis=1)
        rng_o = mx_o - mn_o
        pos[N - 1:] = np.where(rng_o > 0, (sw_o[:, -1] - mn_o) / np.where(rng_o > 0, rng_o, 1.0) * 100.0, 50.0)
        lo20, hi20 = sw_l.min(axis=1), sw_h.max(axis=1)
        rng_p = hi20 - lo20
        ppos = np.where(rng_p > 0, (sw_c[:, -1] - lo20) / np.where(rng_p > 0, rng_p, 1.0) * 100.0, 50.0)
        tr, ps, po, cc, lp = trend[N - 1:], pslope[N - 1:], pos[N - 1:], sw_c[:, -1], lo20
        with np.errstate(invalid="ignore"):
            cond_a = np.isfinite(tr) & np.isfinite(ps) & (tr >= V6_OBV_SLOPE_MIN) & (ps <= V6_OBV_PRICE_MAX)
            cond_b = (po >= 90.0) & ((cc <= lp * 1.05) | (ppos <= 5.0))
        acc[N - 1:] = cond_a | cond_b
    return {"obv": obv, "trend": trend, "pos": pos, "price_slope": pslope, "acc": acc}


def chart_pat_series(df) -> dict:
    """객관적 피벗 기반 W(이중바닥) / CUP(컵앤핸들 프록시) 불리언 배열.
    W  : 확정 피벗 저점 2개(간격 15~60봉, 저점 차 ±3.5%), 사이 고점(넥라인) ≥ 두 저점 중 높은 쪽 × 1.05,
         현재 종가가 넥라인 −3%..+4%, 두 번째 저점은 최근 45봉 이내 확정.
    CUP: 손잡이 5~20봉(최고가 대비 되돌림 ≤12%, 컵 상단부), 바닥 창 30~120봉, 좌·우 림(각 5봉 최고가) 차 ±5% 및 림이 바닥 최고가의 97% 이상,
         깊이 10~38%, 바닥 최저점이 창의 가운데 30~70%, U자(앞·뒤 1/5 종가평균 ≥ 저점+깊이×0.55 · 가운데 1/5 ≤ 저점+깊이×0.45),
         종가가 림의 95~105%."""
    hi = df["High"].astype(float).to_numpy(dtype=float)
    lo = df["Low"].astype(float).to_numpy(dtype=float)
    c = df["Close"].astype(float).to_numpy(dtype=float)
    n = len(c)
    w_pat = np.zeros(n, dtype=bool)
    cup = np.zeros(n, dtype=bool)
    if n < 40:
        return {"w": w_pat, "cup": cup}

    # ── W 이중바닥 ──
    piv = np.flatnonzero(pivot_low_flags(lo, V6_DIV_K))
    if len(piv) >= 2:
        m = len(piv)
        pair_ok = np.zeros(m, dtype=bool)
        neck = np.full(m, np.nan)
        for j in range(1, m):
            p1 = int(piv[j])
            k2 = np.searchsorted(piv, p1 - V6_W_SEP_MIN, side="right") - 1
            if k2 < 0:
                continue
            p2 = int(piv[k2])
            if p1 - p2 > V6_W_SEP_MAX:
                continue
            l1, l2 = lo[p1], lo[p2]
            if not (np.isfinite(l1) and np.isfinite(l2) and l2 > 0):
                continue
            if abs(l1 / l2 - 1.0) > V6_W_LOW_TOL:
                continue
            seg = hi[p2 + 1:p1]
            if len(seg) == 0:
                continue
            pk = float(np.nanmax(seg))
            if not np.isfinite(pk) or pk < max(l1, l2) * (1.0 + V6_W_PEAK_MIN):
                continue
            pair_ok[j] = True
            neck[j] = pk
        if pair_ok.any():
            t = np.arange(n)
            j = np.searchsorted(piv, t - V6_DIV_K, side="right") - 1   # t 시점에 확정된 최근 피벗
            jj = np.clip(j, 0, m - 1)
            with np.errstate(invalid="ignore", divide="ignore"):
                rel = c / neck[jj] - 1.0
            valid = (j >= 1) & pair_ok[jj] & (piv[jj] >= t - V6_W_MAX_AGE)
            w_pat = valid & np.isfinite(rel) & (rel >= V6_W_NECK_LO) & (rel <= V6_W_NECK_HI)

    # ── CUP 컵앤핸들 프록시 ──
    rmax5 = _v6_roll(hi, V6_CUP_RIM_ZONE, np.max)
    for wlen in V6_CUP_W:
        if n < wlen + V6_CUP_RIM_ZONE + min(V6_CUP_H):
            continue
        rmin_w = _v6_roll(lo, wlen, np.min)
        rmax_w = _v6_roll(hi, wlen, np.max)
        sw_l = np.lib.stride_tricks.sliding_window_view(lo, wlen)
        sw_c = np.lib.stride_tricks.sliding_window_view(c, wlen)
        amin = np.full(n, np.nan)
        amin[wlen - 1:] = sw_l.argmin(axis=1).astype(float) / float(max(wlen - 1, 1))
        q = max(4, wlen // 5)                       # 바닥 창의 앞·가운데·뒤 1/5
        sw_slice = wlen // 2 - q // 2
        fmean = np.full(n, np.nan)
        mmean = np.full(n, np.nan)
        lmean = np.full(n, np.nan)
        fmean[wlen - 1:] = sw_c[:, :q].mean(axis=1)
        lmean[wlen - 1:] = sw_c[:, -q:].mean(axis=1)
        mmean[wlen - 1:] = sw_c[:, sw_slice:sw_slice + q].mean(axis=1)
        for hlen in V6_CUP_H:
            if n < hlen + wlen + 1:
                continue
            hmax = _v6_roll(hi, hlen, np.max)
            hmin = _v6_roll(lo, hlen, np.min)
            with np.errstate(invalid="ignore", divide="ignore"):
                hpull = np.where(hmax > 0, (hmax - hmin) / hmax, np.nan)
            rim_r = _v6_shift(rmax5, hlen)                        # t−hlen 시점 최근 5봉 최고가
            rim_l = _v6_shift(rmax5, hlen + wlen - V6_CUP_RIM_ZONE)  # 바닥 첫 5봉 최고가
            base_low = _v6_shift(rmin_w, hlen)                    # 바닥 창 최저가
            base_hi = _v6_shift(rmax_w, hlen)                     # 바닥 창 최고가
            low_pos = _v6_shift(amin, hlen)                       # 바닥 최저점 상대 위치 0~1
            fm = _v6_shift(fmean, hlen)
            mm = _v6_shift(mmean, hlen)
            lm = _v6_shift(lmean, hlen)
            with np.errstate(invalid="ignore", divide="ignore"):
                ok = (np.isfinite(hpull) & (hpull <= V6_CUP_HANDLE_MAX)
                      & np.isfinite(rim_r) & (rim_r > 0) & np.isfinite(rim_l) & np.isfinite(base_low))
                rim_ok = np.abs(rim_l / rim_r - 1.0) <= V6_CUP_RIM_TOL
                rim = np.maximum(rim_l, rim_r)
                depth = (rim - base_low) / rim
                depth_ok = (depth >= V6_CUP_DEPTH[0]) & (depth <= V6_CUP_DEPTH[1])
                pos_ok = (low_pos >= V6_CUP_LOW_POS[0]) & (low_pos <= V6_CUP_LOW_POS[1])
                rim_top = rim >= V6_CUP_RIM_TOP * base_hi
                dep = depth * rim               # 깊이(USD)
                u_ok = ((fm >= base_low + V6_CUP_U_SHAPE[0] * dep)
                        & (lm >= base_low + V6_CUP_U_SHAPE[0] * dep)
                        & (mm <= base_low + V6_CUP_U_SHAPE[1] * dep))
                handle_ok = ((hmin >= rim - V6_CUP_HANDLE_UPPER * dep) & (hmax <= rim * V6_CUP_HI_MAX))
                near_ok = (c >= rim * V6_CUP_NEAR_LO) & (c <= rim * V6_CUP_NEAR_HI)
            cup |= ok & rim_ok & depth_ok & pos_ok & rim_top & u_ok & handle_ok & near_ok
    return {"w": w_pat, "cup": cup}


def v6_series(df, ind=None) -> dict:
    """v6 거장 기법 4종 전 봉 시계열 (scan.py · backtest.py 공용)."""
    if ind is None:
        ind = calc_indicators(df)
    bb = bb_series(df)
    div = bull_div_series(df, ind)
    obv = obv_series(df)
    pat = chart_pat_series(df)
    return {
        "bb_squeeze": bb["squeeze"], "bb_pctile": bb["pctile"],
        "div_code": div, "bull_div": div > 0,
        "obv_acc": obv["acc"], "obv_trend": obv["trend"], "obv_pos": obv["pos"],
        "w": pat["w"], "cup": pat["cup"], "chart_pat": pat["w"] | pat["cup"],
    }


def v6_criteria_text() -> dict:
    """meta.v6_criteria — 화면·문서에 그대로 쓰는 엄격한 규칙 설명."""
    return {
        "bb_squeeze": (
            "John Carter Bollinger Band Squeeze — BB(20, 2σ, 모표준편차) · 밴드 폭=(상단−하단)÷중심=4σ÷중심. "
            f"오늘 폭이 직전 {V6_BB_WIN}거래일(당일 포함) 폭 표본 중 백분위 ≤ {V6_BB_PCTILE:.0f}이면 bb_squeeze=1. "
            "bb_pctile 0~100(폭 이하 표본 비율, 낮을수록 수축)."
        ),
        "bull_div": (
            f"상승 다이버전스 — 스윙 저점: Low[i]가 좌 {V6_DIV_K}봉보다 낮고 우 {V6_DIV_K}봉 이하(확정은 i+{V6_DIV_K}봉부터). "
            f"최근 {V6_DIV_LOOK}~{V6_DIV_MIN_AGE}거래봉 사이 확정 피벗 두 개(p0 이전 → p1 최근, 간격 ≥ {V6_DIV_SEP_MIN}봉)에서 "
            f"Low[p1] ≤ Low[p0]×1.005 (더 낮은 저점 또는 +0.5% 이내 동일 저점)이면서 "
            "RSI(14) 커틀러가 p1>p0 이면 RSI, MACD(12,26) 선이 p1>p0 이면 MACD, 둘 다면 BOTH (div_type)."
        ),
        "obv_acc": (
            f"OBV 기관 매집 — OBV=Σ sign(ΔClose)×Volume. obv_trend = 20봉 OLS 기울기 ÷ 20일 평균거래량(배/일), "
            f"주가 20봉 기울기 = %/일, obv_pos = (OBV−20일 최소)÷(20일 최대−최소)×100. "
            f"(obv_trend ≥ {V6_OBV_SLOPE_MIN} 그리고 주가 기울기 ≤ {V6_OBV_PRICE_MAX:+.2f}%/일) 또는 "
            "(obv_pos ≥ 90 그리고 종가가 20일 최저가×1.05 이하 또는 20일 레인지 하위 5%)이면 obv_acc=1."
        ),
        "chart_pat": (
            f"W 이중바닥 — 확정 피벗 저점 2개(간격 {V6_W_SEP_MIN}~{V6_W_SEP_MAX}봉, 저점 차 ±{V6_W_LOW_TOL*100:.1f}%), "
            f"사이 고점(넥라인) ≥ 두 저점 중 높은 쪽×{1+V6_W_PEAK_MIN:.2f}, 종가가 넥라인 대비 {V6_W_NECK_LO*100:+.0f}%..+{V6_W_NECK_HI*100:.0f}%, "
            f"두 번째 저점은 최근 {V6_W_MAX_AGE}봉 이내 확정 → chart_pat='W'. "
            f"CUP 컵앤핸들 프록시 — 손잡이 {V6_CUP_H[0]}~{V6_CUP_H[-1]}봉(최고가 대비 되돌림 ≤ {V6_CUP_HANDLE_MAX*100:.0f}%, "
            f"손잡이 최저 ≥ 림 − 깊이×{V6_CUP_HANDLE_UPPER:.1f}, 최고 ≤ 림×{V6_CUP_HI_MAX:.2f}), "
            f"바닥 창 {V6_CUP_W[0]}~{V6_CUP_W[-1]}봉, 좌·우 림(각 {V6_CUP_RIM_ZONE}봉 최고가) 차 ±{V6_CUP_RIM_TOL*100:.0f}% 및 림 ≥ 바닥 최고가×{V6_CUP_RIM_TOP:.2f}, "
            f"깊이 {V6_CUP_DEPTH[0]*100:.0f}~{V6_CUP_DEPTH[1]*100:.0f}%, 바닥 최저점이 창의 가운데 {V6_CUP_LOW_POS[0]*100:.0f}~{V6_CUP_LOW_POS[1]*100:.0f}%, "
            f"U자(앞·뒤 1/5 종가평균 ≥ 저점+깊이×{V6_CUP_U_SHAPE[0]:.2f}, 가운데 1/5 ≤ 저점+깊이×{V6_CUP_U_SHAPE[1]:.2f}), "
            f"종가가 림의 {V6_CUP_NEAR_LO*100:.0f}~{V6_CUP_NEAR_HI*100:.0f}% → chart_pat='CUP'. "
            "W가 CUP보다 우선."
        ),
        "promotion": (
            f"백테스트 승격 규칙: 4박자 신호 표본에서 20거래일 승률이 보완집합(신호 아님)보다 "
            f"+{PROMOTION_RULE['min_edge_pp']:.1f}%p 이상 높고 표본 n ≥ {PROMOTION_RULE['min_n']} 인 신호만 "
            f"종합 점수 가점 +{V6_BONUS_PTS:.0f}점으로 승격. 승격 못 한 신호는 표시만(정보용)."
        ),
    }


def load_v6_promotion() -> list:
    """data/backtest.json 의 v6 검증 결과에서 승격된 신호 id 목록을 읽는다 (없거나 실패 시 승격 없음)."""
    try:
        p = os.path.join(DATA, "backtest.json")
        with open(p, "r", encoding="utf-8") as f:
            bt = json.load(f)
        v6 = bt.get("v6") or {}
        valid = {k for k, _ in V6_SIGNALS}
        return [str(x) for x in (v6.get("promoted") or []) if str(x) in valid]
    except Exception:  # noqa: BLE001
        return []


def _av_earn_map():
    """Alpha Vantage EARNINGS_CALENDAR(3개월) 폴백 → {ticker: 'YYYY-MM-DD'} (첫=가장 빠른 날짜)."""
    import csv
    import io
    try:
        import requests
        r = requests.get("https://www.alphavantage.co/query", params={
            "function": "EARNINGS_CALENDAR", "horizon": "3month", "apikey": "demo"},
            timeout=20, headers={"User-Agent": UA})
        r.raise_for_status()
        txt = r.text or ""
        if "symbol" not in txt[:120]:
            return {}
        out = {}
        for row in csv.DictReader(io.StringIO(txt)):
            sym = (row.get("symbol") or "").strip().upper()
            d = (row.get("reportDate") or "").strip()
            if sym and d and sym not in out:
                out[sym] = d
        return out
    except Exception as e:  # noqa: BLE001
        print(f"  alphavantage earnings fallback failed: {e}", file=sys.stderr)
        return {}


def fetch_earn_days(tickers, workers=8, timeout_s=60):
    """다음 실적까지 남은 일수(ET 기준 0~30일, 그 밖/실패는 None) — best-effort.

    1) Yahoo Ticker.calendar (스레드) → 2) 크럼 차단(401/429) 등으로 못 받으면 Alpha Vantage
       EARNINGS_CALENDAR 폴백. 둘 다 실패해도 스캔은 계속된다(earn_days 생략).
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def one(t):
        try:
            cal = yf.Ticker(t).calendar or {}
            ed = cal.get("Earnings Date")
            if isinstance(ed, (list, tuple)):
                return t, [str(x) for x in ed]
            return t, ([str(ed)] if ed else [])
        except Exception:  # noqa: BLE001
            return t, []

    t0 = time.time()
    raw = {}
    # 1) 크럼 상태 확인(대표 3종목 ) — 전부 빈값이면 Yahoo 달력이 막힌 것 → 바로 폴백
    yahoo_ok = False
    for pt in ("AAPL", "MSFT", "JPM"):
        if pt not in tickers:
            continue
        try:
            c = yf.Ticker(pt).calendar or {}
            if c.get("Earnings Date"):
                yahoo_ok = True
                break
        except Exception:  # noqa: BLE001
            pass
    if yahoo_ok:
        ex = ThreadPoolExecutor(max_workers=workers)
        futs = [ex.submit(one, t) for t in tickers]
        try:
            for f in as_completed(futs, timeout=timeout_s):
                try:
                    t, ds = f.result()
                    raw[t] = ds
                except Exception:  # noqa: BLE001
                    pass
        except Exception as e:  # noqa: BLE001
            print(f"  earnings calendar timeout/err: {e}", file=sys.stderr)
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    have_yahoo = sum(1 for v in raw.values() if v)
    src = "yahoo"
    if have_yahoo < len(tickers) * 0.2:
        av = _av_earn_map()
        if av:
            src = "alphavantage" if have_yahoo == 0 else "yahoo+alphavantage"
            for t in tickers:
                if not raw.get(t) and t in av:
                    raw[t] = [av[t]]

    today = datetime.now(ET).date()
    res = {}
    for t in tickers:
        days = None
        for s in raw.get(t) or []:
            try:
                d = datetime.strptime(s[:10], "%Y-%m-%d").date()
            except Exception:  # noqa: BLE001
                continue
            delta = (d - today).days
            if 0 <= delta <= 30 and (days is None or delta < days):
                days = delta
        res[t] = days
    print(f"  earnings calendar({src}): {sum(1 for v in res.values() if v is not None)}/{len(tickers)} within 30d "
          f"({time.time() - t0:.1f}s)")
    return res


def r2(x, nd=2):
    try:
        v = float(x)
    except Exception:  # noqa: BLE001
        return None
    if not np.isfinite(v):
        return None
    return round(v, nd)


def atr_rr(close, atr_raw, h60, h52):
    """손절·목표·R:R — 반올림 전 원시값으로 계산한다.

    표시용 2자리 반올림을 먼저 해 버리면 신고가 fallback(목표=종가+3ATR, 손절=종가−1.5ATR)의
    R:R 이 1.99/2.01 로 갈려 rr>=2 가점(+1)이 반올림 오차로 붙었다 말았다 한다.
    반환: (stop, target, rr) — stop·target 은 표시용 2자리, rr 은 원시값 비율의 2자리.
    """
    cands = [x for x in (h60, h52) if x is not None and np.isfinite(x) and x > close * 1.005]
    atr = float(atr_raw) if (atr_raw is not None and np.isfinite(atr_raw)) else None
    stop_raw = max(close - 1.5 * atr, 0.01) if atr is not None else None
    target_raw = min(cands) if cands else (close + 3.0 * atr if atr is not None else None)
    stop = round(stop_raw, 2) if stop_raw is not None else None
    target = round(target_raw, 2) if target_raw is not None else None
    rr = (round((target_raw - close) / max(close - stop_raw, 0.01), 2)
          if (target_raw is not None and stop_raw is not None) else None)
    return stop, target, rr


def iround(x):
    """반올림(0.5는 0에서 먼 쪽) — 단계 게이지용."""
    if x is None or not np.isfinite(x):
        return 0
    return int(math.floor(x + 0.5)) if x >= 0 else int(math.ceil(x - 0.5))


def clamp10(v):
    return max(-10, min(10, int(v)))


def dir_code(cur_abs, prev_abs, eps):
    """a=→0 접근, f=이격, s=유지."""
    if cur_abs is None or prev_abs is None or not np.isfinite(cur_abs) or not np.isfinite(prev_abs):
        return "s"
    if cur_abs < prev_abs - eps:
        return "a"
    if cur_abs > prev_abs + eps:
        return "f"
    return "s"


def sma_last(s: pd.Series, n: int):
    if len(s) < n:
        return None
    v = s.iloc[-n:].mean()
    return r2(v, 2) if np.isfinite(v) else None


def dist_pct(price: float, ma):
    if ma is None or ma == 0:
        return None
    return round((price / ma - 1) * 100, 2)


# ───────────────────────────── 스캔 ─────────────────────────────
def download_chunk(tickers, period, tries=3):
    """청크 단위 yfinance 다운로드. 실패한 티커는 다음 시도에서 재요청."""
    out = {}
    pending = list(tickers)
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
                if len(sub) >= 40:
                    out[t] = sub[["Open", "High", "Low", "Close", "Volume"]]
            except Exception:  # noqa: BLE001
                pass
        pending = [t for t in pending if t not in out]
        if pending:
            time.sleep(1.5 + attempt * 2)
    return out, pending


def main():
    t_start = time.time()
    os.makedirs(DETAIL, exist_ok=True)
    uni = json.load(open(os.path.join(HERE, "universe.json"), encoding="utf-8"))
    held = set(uni.get("held") or [])
    tickers = [r["t"] for r in uni["tickers"]]
    info = {r["t"]: r for r in uni["tickers"]}
    etf_set = {r["t"] for r in uni["tickers"] if r.get("asset") == "etf"}
    stock_tickers = [t for t in tickers if t not in etf_set]
    # v6 승격 신호 — data/backtest.json 의 실측 검증 결과에서 읽는다 (없으면 표시만)
    promoted = load_v6_promotion()
    print(f"universe: {len(tickers)} (stock {len(stock_tickers)} · etf {len(etf_set)} · held {len(held)}) · v6 promoted: {promoted or 'none'}")
    # 다음 실적 D-Day (best-effort — 실패해도 스캔은 계속, ETF 는 실적 없음 → 개별주만)
    try:
        earn_days = fetch_earn_days(stock_tickers)
    except Exception as e:  # noqa: BLE001
        print(f"  earnings fetch failed: {e}", file=sys.stderr)
        earn_days = {}

    frames, failed = {}, []
    CH = 120
    for i in range(0, len(tickers), CH):
        chunk = tickers[i:i + CH]
        got, miss = download_chunk(chunk, "8y")
        frames.update(got)
        failed.extend(miss)
        print(f"  chunk {i // CH + 1}/{(len(tickers) + CH - 1) // CH}: +{len(got)} fail {len(miss)}")

    stocks = []
    latest_dates = []
    n_near = 0
    rs_raw, tt_raw = {}, {}
    for t in tickers:
        df = frames.get(t)
        if df is None or len(df) < 40:
            continue
        try:
            df = df.copy()
            df.index = pd.to_datetime(df.index).tz_localize(None)
            df = df[~df.index.duplicated(keep="last")].sort_index()
            ind = calc_indicators(df)
            close = float(df["Close"].iloc[-1])
            prev_close = float(df["Close"].iloc[-2]) if len(df) > 1 else close
            chg = round((close / prev_close - 1) * 100, 2) if prev_close else 0.0
            data_date = df.index[-1].strftime("%Y-%m-%d")
            latest_dates.append(data_date)

            # 4박자 상태
            st_adx, _, _ = state_of(ind["pdi"], ind["mdi"], TH_ADX)
            st_sto, _, _ = state_of(ind["k"], ind["kd"], TH_STO)
            st_rsi, _, _ = state_of(ind["rsi"], ind["rsis"], TH_RSI)
            macd_std = float(ind["macd"].iloc[-20:].std()) if len(ind) >= 20 else 0.0
            th_macd = max(close * 0.004, 0.5 * macd_std if np.isfinite(macd_std) else 0.0)
            st_macd, _, _ = state_of(ind["macd"], ind["msig"], th_macd)

            states = [st_adx, st_sto, st_rsi, st_macd]
            im = sum(1 for s in states if s == IMMINENT)
            cr = sum(1 for s in states if s == CROSSED)
            hits = im + cr
            rise = sum(1 for s in states if s == RISING)

            # 이동평균
            cs = df["Close"].astype(float)
            wclose = cs.resample("W-FRI").last().dropna()
            ma = {
                "d20": sma_last(cs, 20), "d50": sma_last(cs, 50), "d120": sma_last(cs, 120),
                "d150": sma_last(cs, 150), "d200": sma_last(cs, 200), "d300": sma_last(cs, 300),
                "w150": sma_last(wclose, 150), "w300": sma_last(wclose, 300),
            }
            d150 = dist_pct(close, ma["d150"])
            d300 = dist_pct(close, ma["d300"])
            w150 = dist_pct(close, ma["w150"])
            w300 = dist_pct(close, ma["w300"])

            # ── 이평선 직전 봉 대비 거리(→0 접근 / 이격 방향) ──
            prev_pct = [None, None, None, None]
            try:
                pc = float(cs.iloc[-2])
                for i, n_d in enumerate((150, 300)):
                    if len(cs) >= n_d + 1:
                        pm = float(cs.iloc[-(n_d + 1):-1].mean())
                        if pm > 0:
                            prev_pct[i] = (pc / pm - 1) * 100
                # 주봉: 직전 주 종가/직전 주 이평
                if len(wclose) >= 152:
                    prev_pct[2] = (float(wclose.iloc[-2]) / float(wclose.iloc[-151:-1].mean()) - 1) * 100
                if len(wclose) >= 302:
                    prev_pct[3] = (float(wclose.iloc[-2]) / float(wclose.iloc[-301:-1].mean()) - 1) * 100
            except Exception:  # noqa: BLE001
                pass
            cur_pct = [d150, d300, w150, w300]
            md = "".join(dir_code(abs(cp), abs(pp), 0.05) if (cp is not None and pp is not None) else "s"
                          for cp, pp in zip(cur_pct, prev_pct))

            # ── 지표 게이지: -10..0..+10 (0 = 크로스 지점) ──
            adx_diff = float(ind["pdi"].iloc[-1] - ind["mdi"].iloc[-1])
            adx_diff_p = float(ind["pdi"].iloc[-2] - ind["mdi"].iloc[-2]) if len(ind) >= 2 else np.nan
            sto_diff = float(ind["k"].iloc[-1] - ind["kd"].iloc[-1])
            sto_diff_p = float(ind["k"].iloc[-2] - ind["kd"].iloc[-2]) if len(ind) >= 2 else np.nan
            rsi_diff = float(ind["rsi"].iloc[-1] - ind["rsis"].iloc[-1])
            rsi_diff_p = float(ind["rsi"].iloc[-2] - ind["rsis"].iloc[-2]) if len(ind) >= 2 else np.nan
            macd_diff = float(ind["macd"].iloc[-1] - ind["msig"].iloc[-1])
            macd_diff_p = float(ind["macd"].iloc[-2] - ind["msig"].iloc[-2]) if len(ind) >= 2 else np.nan
            macd_hist_std = float(ind["macd"].iloc[-20:].std()) if len(ind) >= 20 else 0.0
            macd_norm = max(close * 0.004, 0.5 * macd_hist_std if np.isfinite(macd_hist_std) else 0.0, 1e-9)
            ig = [
                clamp10(iround(adx_diff / 2.0)),
                clamp10(iround(sto_diff / 1.5)),
                clamp10(iround(rsi_diff / 1.0)),
                clamp10(iround(10.0 * macd_diff / macd_norm)),
            ]
            idr = (
                dir_code(abs(adx_diff), abs(adx_diff_p), 0.05)
                + dir_code(abs(sto_diff), abs(sto_diff_p), 0.05)
                + dir_code(abs(rsi_diff), abs(rsi_diff_p), 0.05)
                + dir_code(abs(macd_diff), abs(macd_diff_p), 0.02 * macd_norm)
            )

            # 점수: 4박자(75) + 150·300 근접(25)
            w_states = {IMMINENT: 1.0, CROSSED: 1.0, RISING: 0.45, FALLING: 0.0}
            beat_pts = sum(w_states[s] for s in states) / 4.0
            prox = []
            for dv in (d150, d300, w150, w300):
                if dv is None:
                    prox.append(0.0)
                else:
                    prox.append(max(0.0, 1.0 - abs(dv) / 8.0))
            prox_pts = sum(prox) / 4.0
            score = round(75.0 * beat_pts + 25.0 * prox_pts, 1)

            # 근접 개수(±5% 이내) 및 지지/저항
            near = sum(1 for dv in (d150, d300, w150, w300) if dv is not None and abs(dv) <= 5.0)
            above = sum(1 for dv in (d150, d300, w150, w300) if dv is not None and dv >= 0)
            below = sum(1 for dv in (d150, d300, w150, w300) if dv is not None and dv < 0)
            if near > 0:
                n_near += 1

            # ── 전문가 지표 5종 ─────────────────────────────────────────────
            # (1) Weinstein Stage · (2) RVOL/VCP · (3) ATR 손절·목표·R:R·과열
            # (4) 주봉 4박자 일치 · ADX 추세강도 · (5) 실적 D-Day (RS·TT 는 2차 패스)
            hs = df["High"].astype(float)
            ls = df["Low"].astype(float)
            vs = df["Volume"].astype(float)
            h52 = float(hs.iloc[-252:].max()) if len(hs) else None
            l52 = float(ls.iloc[-252:].min()) if len(ls) else None
            if h52 is not None and (not np.isfinite(h52) or h52 <= 0):
                h52 = None
            if l52 is not None and (not np.isfinite(l52) or l52 <= 0):
                l52 = None
            pct_52h = round((close / h52 - 1) * 100, 1) if h52 else None
            d50, d150v, d200v = ma["d50"], ma["d150"], ma["d200"]
            sma200_prev = float(cs.iloc[-220:-20].mean()) if len(cs) >= 220 else None
            stage = None
            if d50 is not None and d150v is not None and d200v is not None and sma200_prev is not None:
                above150 = close > d150v
                above200 = close > d200v
                stack_up = d50 > d150v > d200v
                stack_down = d50 < d150v < d200v
                ma200_rise = d200v > sma200_prev
                if above150 and above200 and stack_up and ma200_rise:
                    stage = 2   # 상승 추세
                elif (not above150) and (not above200) and (stack_down or not ma200_rise):
                    stage = 4   # 하락 추세
                elif above200:
                    stage = 3   # 고점/둔화
                else:
                    stage = 1   # 바닥/횡보
            if len(cs) >= 252:
                ret12 = float(cs.iloc[-1] / cs.iloc[-252] - 1)
            elif len(cs) >= 126:
                ret12 = float(cs.iloc[-1] / cs.iloc[-126] - 1)
            else:
                ret12 = None
            atr14 = r2(ind["atr"].iloc[-1], 2)
            h60 = float(hs.iloc[-60:].max()) if len(hs) else None
            atr_raw = ind["atr"].iloc[-1] if atr14 is not None else None
            stop, target, rr = atr_rr(close, atr_raw, h60, h52)
            overheat = 1 if ((ind["k"].iloc[-1] >= 80) or (ind["rsi"].iloc[-1] >= 70)) else 0
            vprev20 = float(vs.iloc[-21:-1].mean()) if len(vs) >= 21 else 0.0
            vlast = float(vs.iloc[-1]) if len(vs) else 0.0
            rvol = round(vlast / vprev20, 2) if (vprev20 > 0 and np.isfinite(vlast) and vlast > 0) else None
            vcp = 0
            if len(df) >= 41:
                r10 = (float(hs.iloc[-10:].max()) - float(ls.iloc[-10:].min())) / close
                r30 = (float(hs.iloc[-40:-10].max()) - float(ls.iloc[-40:-10].min())) / close
                v10 = float(vs.iloc[-10:].mean())
                v30 = float(vs.iloc[-40:-10].mean())
                if (np.isfinite(r10) and np.isfinite(r30) and r30 > 0 and v30 > 0
                        and r10 < 0.50 * r30 and r10 < 0.08 and v10 < 0.85 * v30):
                    vcp = 1
            adx_ok = 1 if (np.isfinite(ind["adx"].iloc[-1]) and float(ind["adx"].iloc[-1]) >= 20) else 0
            wkb = weekly_bull_count(df)
            ed = earn_days.get(t)
            # ── v6 거장 기법 4종 (backtest.py 와 같은 함수 — 미래 누출 없음) ──
            v6 = v6_series(df, ind)
            bb_squeeze = 1 if bool(v6["bb_squeeze"][-1]) else 0
            bb_pctile = r2(v6["bb_pctile"][-1], 1)
            div_code = int(v6["div_code"][-1]) if len(v6["div_code"]) else 0
            bull_div = 1 if div_code > 0 else 0
            div_type = V6_DIV_TYPE_TXT.get(div_code, "")
            obv_acc = 1 if bool(v6["obv_acc"][-1]) else 0
            obv_trend = r2(v6["obv_trend"][-1], 2)
            obv_pos = r2(v6["obv_pos"][-1], 1)
            if bool(v6["w"][-1]):
                chart_pat = "W"
            elif bool(v6["cup"][-1]):
                chart_pat = "CUP"
            else:
                chart_pat = ""
            v6_hit = {
                "bb_squeeze": bb_squeeze, "bull_div": bull_div,
                "obv_acc": obv_acc, "chart_pat": 1 if chart_pat else 0,
            }
            v6_pts = round(V6_BONUS_PTS * sum(1 for k in promoted if v6_hit.get(k)), 1)
            # 품질 보너스(작게, 최대 +6) — 거장 엄선 안에서 종합 순위용 (100 상한)
            qbonus = 0.0
            if rvol is not None and rvol >= 1.5:
                qbonus += 2.0
            # v14: VCP 품질 가점 제거(1.5 → 0) — 2026년 승20 46.9%·평균 −0.13% (표시 배지·필터만 유지)
            # v14: 0단계 자리(150·300 일·주선 중 가장 가까운 선이 +0% ~ +5% ▲지지) 품질 가점 +1.5
            z_vals = [dv for dv in (d150, d300, w150, w300) if dv is not None]
            if z_vals:
                z_near = min(z_vals, key=abs)
                if z_near >= 0 and abs(z_near) <= 5.0:
                    qbonus += 1.5
            if wkb is not None and wkb >= 3:
                qbonus += 1.5
            if rr is not None and rr >= 2.0:
                qbonus += 1.0
            score = round(min(100.0, score + qbonus + v6_pts), 1)

            meta = info.get(t, {})
            nm = str(meta.get("n", t)).strip()
            if len(nm) > 34:
                nm = nm[:33].rstrip() + "…"
            rec = {
                "t": t,
                "n": nm,
                "s": SECTOR_KO.get(meta.get("g", ""), meta.get("g", "기타") or "기타"),
                "asset": "etf" if t in etf_set else "stock",
                "p": round(close, 2),
                "ch": chg,
                "ad": [r2(ind["adx"].iloc[-1]), r2(ind["pdi"].iloc[-1]), r2(ind["mdi"].iloc[-1]), st_adx],
                "st": [r2(ind["k"].iloc[-1]), r2(ind["kd"].iloc[-1]), st_sto],
                "rs": [r2(ind["rsi"].iloc[-1]), r2(ind["rsis"].iloc[-1]), st_rsi],
                "mc": [r2(ind["macd"].iloc[-1]), r2(ind["msig"].iloc[-1]), st_macd],
                "im": im, "cr": cr,
                "sc": score,
                "m": [d150, d300, w150, w300],
                "md": md,
                "ig": ig,
                "id": idr,
                "stage": stage,
                "pct_52h": pct_52h,
                "rvol": rvol,
                "vcp": vcp,
                "atr14": atr14,
                "stop": stop,
                "target": target,
                "rr": rr,
                "overheat": overheat,
                "adx_ok": adx_ok,
                "wk_bull": wkb,
                "bb_squeeze": bb_squeeze,
                "bb_pctile": bb_pctile,
                "bull_div": bull_div,
                "div_type": div_type,
                "obv_acc": obv_acc,
                "obv_trend": obv_trend,
                "obv_pos": obv_pos,
                "chart_pat": chart_pat,
                "v6_pts": v6_pts,
            }
            if ed is not None:
                rec["earn_days"] = ed
            if t in held:
                rec["h"] = 1
            if t in etf_set and meta.get("etf_grp"):
                rec["etf_grp"] = meta.get("etf_grp")
            stocks.append(rec)
            rs_raw[t] = ret12
            tt_raw[t] = (close, d50, d150v, d200v, sma200_prev, h52, l52)

            # ── 상세 시계열(최근 70봉) ──
            n = len(ind)
            s0 = max(0, n - DETAIL_BARS)
            sl = slice(s0, n)
            idx = [d.strftime("%m-%d") for d in df.index[s0:n]]

            def arr(series, nd=2):
                return [r2(v, nd) for v in series.iloc[sl].to_numpy()]

            def cross_marks(L, S):
                marks = []
                Lv, Sv = L.to_numpy()[s0:n], S.to_numpy()[s0:n]
                for i in range(1, len(Lv)):
                    if not (np.isfinite(Lv[i]) and np.isfinite(Sv[i]) and np.isfinite(Lv[i - 1]) and np.isfinite(Sv[i - 1])):
                        continue
                    if Lv[i] > Sv[i] and Lv[i - 1] <= Sv[i - 1]:
                        marks.append([i, 1])
                    elif Lv[i] < Sv[i] and Lv[i - 1] >= Sv[i - 1]:
                        marks.append([i, -1])
                return marks

            # ── v7: 최근 60거래봉 캔들(OHLC + 거래량) — d·c·ma150·ma300 끝 60개와 같은 봉 ──
            k0 = max(0, n - CANDLE_BARS)
            ksl = slice(k0, n)

            def carr(series, nd=2):
                out = []
                for v in series.iloc[ksl].to_numpy():
                    rv = r2(v, nd)
                    out.append(rv)
                return out

            def vol_arr():
                out = []
                for v in df["Volume"].astype(float).iloc[ksl].to_numpy():
                    out.append(int(round(float(v))) if np.isfinite(v) and v > 0 else 0)
                return out

            candle = {
                "o": carr(df["Open"]), "h": carr(df["High"]), "l": carr(df["Low"]),
                "v": vol_arr(),
            }

            detail = {
                "t": t, "n": rec["n"], "s": rec["s"], "dt": data_date,
                "d": idx,
                "c": arr(df["Close"]),
                "cb": candle,
                "ma150": arr(cs.rolling(150).mean()) if n >= 150 else [],
                "ma300": arr(cs.rolling(300).mean()) if n >= 300 else [],
                "ma20": arr(cs.rolling(20).mean()) if n >= 20 else [],
                "ma50": arr(cs.rolling(50).mean()) if n >= 50 else [],
                "adx": arr(ind["adx"]), "pdi": arr(ind["pdi"]), "mdi": arr(ind["mdi"]),
                "macd": arr(ind["macd"], 3), "msig": arr(ind["msig"], 3),
                "rsi": arr(ind["rsi"]), "rsis": arr(ind["rsis"]),
                "k": arr(ind["k"]), "kd": arr(ind["kd"]),
                "x": {
                    "adx": cross_marks(ind["pdi"], ind["mdi"]),
                    "sto": cross_marks(ind["k"], ind["kd"]),
                    "rsi": cross_marks(ind["rsi"], ind["rsis"]),
                    "macd": cross_marks(ind["macd"], ind["msig"]),
                },
                "ma": ma,
                "st": {"adx": st_adx, "sto": st_sto, "rsi": st_rsi, "macd": st_macd},
                "last": {
                    "adx": [r2(ind["adx"].iloc[-1]), r2(ind["pdi"].iloc[-1]), r2(ind["mdi"].iloc[-1])],
                    "sto": [r2(ind["k"].iloc[-1]), r2(ind["kd"].iloc[-1])],
                    "rsi": [r2(ind["rsi"].iloc[-1]), r2(ind["rsis"].iloc[-1])],
                    "macd": [r2(ind["macd"].iloc[-1]), r2(ind["msig"].iloc[-1])],
                },
            }
            with open(os.path.join(DETAIL, f"{t}.json"), "w", encoding="utf-8") as f:
                json.dump(detail, f, ensure_ascii=False, separators=(",", ":"))
        except Exception as e:  # noqa: BLE001
            print(f"  !! {t}: {e}", file=sys.stderr)
            failed.append(t)

    # ── 2차 패스: RS 백분위(1~99) + Minervini Trend Template(0~8) ──
    #    RS 백분위는 같은 자산군끼리(개별주 ↔ 개별주, ETF ↔ ETF) — 개별주 747종목 순위가 ETF 때문에 흔들리지 않게
    vals_by = {}
    for _t, _v in rs_raw.items():
        if _v is None or not np.isfinite(_v):
            continue
        vals_by.setdefault("etf" if _t in etf_set else "stock", []).append(_v)
    for _k in vals_by:
        vals_by[_k].sort()
    for rec in stocks:
        t = rec["t"]
        v = rs_raw.get(t)
        rs_pct = None
        vals = vals_by.get("etf" if rec.get("asset") == "etf" else "stock", [])
        nv = len(vals)
        if v is not None and np.isfinite(v) and nv >= 5:
            lo = bisect.bisect_left(vals, v)
            hi = bisect.bisect_right(vals, v)
            rs_pct = int(round((lo + hi) / 2.0 / nv * 100.0))
            rs_pct = max(1, min(99, rs_pct))
        rec["rs_pct"] = rs_pct
        close, d50, d150v, d200v, sma200_prev, h52, l52 = tt_raw[t]
        if None in (close, d50, d150v, d200v, sma200_prev, h52, l52):
            tt = None
        else:
            rules = [
                close > d150v and close > d200v,         # 1. 현재가 > 150·200일선
                d150v > d200v,                           # 2. 150일선 > 200일선
                d200v > sma200_prev,                     # 3. 200일선 1개월 상승
                d50 > d150v and d50 > d200v,             # 4. 50일선 > 150·200일선
                close > d50,                             # 5. 현재가 > 50일선
                close >= 1.30 * l52,                     # 6. 52주 저점 대비 +30% 이상
                close >= 0.75 * h52,                     # 7. 52주 고점 -25% 이내
                rs_pct is not None and rs_pct >= 70,     # 8. RS 백분위 >= 70
            ]
            tt = int(sum(1 for x in rules if x))
        rec["tt_score"] = tt

    # 기존에 남아 있던 상세 파일 중 이번 유니버스에 없는 것은 정리
    keep = {f"{s['t']}.json" for s in stocks}
    for fn in os.listdir(DETAIL):
        if fn.endswith(".json") and fn not in keep:
            try:
                os.remove(os.path.join(DETAIL, fn))
            except OSError:
                pass

    now_kst = datetime.now(KST)
    now_et = datetime.now(ET)
    data_date = max(latest_dates) if latest_dates else ""
    # 미국장 진행 중 여부: 데이터 최신 봉 날짜 == 미국 오늘 날짜이고 ET 09:30~16:00 사이
    intraday = False
    try:
        dd = datetime.strptime(data_date, "%Y-%m-%d").date()
        if dd == now_et.date() and (9, 30) <= (now_et.hour, now_et.minute) < (16, 0) and now_et.weekday() < 5:
            intraday = True
    except Exception:  # noqa: BLE001
        pass

    stocks.sort(key=lambda r: (-r["sc"], -(r["im"] + r["cr"]), r["t"]))
    counts = {
        "imminent": sum(1 for r in stocks if r["im"] > 0),
        "crossed": sum(1 for r in stocks if r["cr"] > 0),
        "perfect4": sum(1 for r in stocks if r["im"] + r["cr"] == 4),
        "near": n_near,
        "bb_squeeze": sum(1 for r in stocks if r.get("bb_squeeze") == 1),
        "bull_div": sum(1 for r in stocks if r.get("bull_div") == 1),
        "obv_acc": sum(1 for r in stocks if r.get("obv_acc") == 1),
        "chart_pat": sum(1 for r in stocks if r.get("chart_pat")),
    }
    # 🎯 v9 시황 자동 프리셋 — 유동성 레이더 · 크래시 위험지수 · Shadow v2 · VIX · SPY 150일선 이격
    #    외부 JSON 이 하나라도 안 받아지면 직전 regime 값으로 폴백하고, 실패해도 스캔은 그대로 저장한다.
    prev_regime = None
    try:
        with open(os.path.join(DATA, "data.json"), encoding="utf-8") as f:
            prev_regime = (json.load(f) or {}).get("regime")
    except Exception:  # noqa: BLE001
        prev_regime = None
    spy_row = next((r for r in stocks if r.get("t") == "SPY"), None)
    try:
        regime = build_regime_v9(spy_row.get("p") if spy_row else None,
                                 (spy_row.get("m") or [None])[0] if spy_row else None,
                                 prev=prev_regime, log=print)
    except Exception as e:  # noqa: BLE001
        print(f"  ! regime build failed (ignored, prev kept): {e}", file=sys.stderr)
        regime = prev_regime
    if regime:
        print("regime:", regime.get("key"), "·", regime.get("summary"))

    payload = {
        "meta": {
            "app": "🏝️ 보물섬",
            "updated_at_kst": now_kst.strftime("%Y-%m-%d %H:%M KST"),
            "data_date": data_date,
            "intraday": intraday,
            "universe": len(tickers),
            "scanned": len(stocks),
            "errors": len(failed),
            "error_list": sorted(set(failed))[:60],
            "held": sorted(held),
            "held_count": len(held),
            "asset_counts": {
                "stock": sum(1 for r in stocks if r.get("asset") != "etf"),
                "etf": sum(1 for r in stocks if r.get("asset") == "etf"),
            },
            "etf_pack": {
                "groups": ["index", "sector", "macro"],
                "pinned": ["SPY", "QQQ", "IWM", "DIA", "SMH", "TLT", "GLD"],
                "note": "ETF 는 asset=etf · etf_grp(index|sector|macro) · ETF 모드에서는 거장 엄선·보유 제외를 적용하지 않는다 · 백테스트(data/backtest.json)는 개별주 유니버스만",
            },
            "counts": counts,
            "regime_rule": REGIME_RULE_TEXT,
            "source": "Yahoo Finance 일봉 (yfinance, 8년)",
            "formula": "삼성증권 MPOP 공식 역검증 — ADX/PDI/MDI EMA14 · Sto %K(10,5) EMA5/%D EMA5 · RSI(14) 커틀러+Signal EMA6 · MACD(12,26)+Signal EMA9",
            "criteria": {
                "sto_gap": TH_STO, "rsi_gap": TH_RSI, "adx_gap": TH_ADX,
                "macd_gap": "max(주가×0.4%, 최근 20봉 MACD 표준편차×0.5)",
                "crossed_window": "최근 3봉 내 골든크로스(현재 봉도 L>S 유지)",
                "near_pct": 5,
                "gauge_scale": {"ma": "1칸=1%", "adx": "1칸=2pt", "sto": "1칸=1.5pt", "rsi": "1칸=1pt",
                                "macd": "(MACD−Signal)÷max(주가×0.4%, 최근20봉 MACD 표준편차×0.5)×10칸"},
                "rvol_strong": 1.5,
                "vcp_ratio": 0.50,
                "vcp_max_range": 0.08,
                "vcp_vol_dry": 0.85,
                "stop_atr": 1.5,
                "target_atr_fallback": 3.0,
                "overheat": {"sto_k": 80, "rsi": 70},
                "adx_trend": 20, "adx_chop": 15,
                "rs_window": "12개월(252거래봉), 부족 시 6개월(126봉)",
                "earn_window_days": 30,
                "quality_bonus": {"rvol_ge_1.5": 2.0, "vcp": 0.0, "zero_support_ge_0_le_5": 1.5, "wk_bull_ge_3": 1.5, "rr_ge_2.0": 1.0, "cap": 100},
                "master_filter": "거장 엄선 = 비과열(overheat=0) + ADX>=15 (v14: Stage 2 요건 제거)",
                "v6_bonus_pts": V6_BONUS_PTS,
            },
            "v6_criteria": v6_criteria_text(),
            "v6_promotion": {
                "rule": (f"20거래일 승률 우위 ≥ +{PROMOTION_RULE['min_edge_pp']:.1f}%p AND 표본 n ≥ {PROMOTION_RULE['min_n']}"),
                "promoted": promoted,
                "info_only": [k for k, _ in V6_SIGNALS if k not in promoted],
                "bonus_pts": V6_BONUS_PTS,
                "source": "data/backtest.json v6 (scripts/backtest.py)",
            },
            "expert": {
                "stage": "Weinstein Stage 1~4 (2 상승 · 3 고점/둔화 · 4 하락 · 1 바닥/횡보): 종가·50/150/200일선 배열, 200일선 20봉 전 대비 방향",
                "tt_score": "Minervini Trend Template 8규칙 통과 수 0~8",
                "pct_52h": "52주 고점 대비 현재가 거리 % (0 이하)",
                "rs_pct": "12개월 수익률 유니버스 백분위 1~99 (높을수록 강함)",
                "rvol": "최근 거래량 ÷ 직전 20거래일 평균 거래량 (장중이면 부분 거래량)",
                "vcp": "VCP 압축: 최근 10일 변동폭 < 직전 30일 변동폭×0.50 이고 10일 변동폭 < 8% 이며 10일 평균거래량 < 직전 30일×0.85 이면 1",
                "zero_support": "v14 품질 가점 +1.5 · 0단계 자리 ▲지지 — 150·300 일·주선 이격 4개 중 |이격| 이 가장 작은 선의 이격이 0% 이상 5% 이하 (앱 0 자리 ▲지지와 같은 값)",
                "atr14": "ATR(14)=EMA(TR,14) USD",
                "stop": "권장 손절 = 종가 − 1.5×ATR14",
                "target": "현재가 위 최근접 저항(60일·52주 고점 중) — 신고가면 종가 + 3×ATR14",
                "rr": "손익비 = (목표−현재) ÷ (현재−손절)",
                "overheat": "Sto %K ≥ 80 또는 RSI ≥ 70 이면 1 (추격 주의)",
                "adx_ok": "ADX ≥ 20 이면 1 (15 미만은 횡보 경고)",
                "wk_bull": "주봉(W-FRI) 4박자(PDI>MDI·Sto K>D·RSI>Sig·MACD>Sig) 중 강세 개수 0~4",
                "earn_days": "다음 실적까지 남은 일수 0~30 (Yahoo 캘린더 → 차단 시 Alpha Vantage 캘린더 폴백, 그 밖은 생략)",
                "bb_squeeze": "v6 · BB(20,2σ) 폭 4σ÷중심이 직전 120거래일 15분위 이하 = 스퀴즈 (bb_pctile 0~100)",
                "bull_div": "v6 · 기간 10~60거래봉 확정 피벗 저점 비교 — 가격 더 낮은(또는 +0.5% 이내) 저점에서 RSI 또는 MACD 더 높은 저점 (div_type RSI/MACD/BOTH)",
                "obv_acc": "v6 · OBV 20일 정규화 기울기 obv_trend · 20일 레인지 내 위치 obv_pos — 상승 기울기 + 주가 횡보/약세 또는 고점권 OBV + 저점권 주가 = 매집",
                "chart_pat": "v6 · 피벗 기반 W 이중바닥 / CUP 컵앤핸들 프록시 (chart_pat 'W'/'CUP')",
            },
        },
        "regime": regime,
        "stocks": stocks,
    }
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    size_kb = os.path.getsize(os.path.join(DATA, "data.json")) / 1024
    detail_files = len(keep)
    detail_mb = sum(os.path.getsize(os.path.join(DETAIL, fn)) for fn in os.listdir(DETAIL)) / 1024 / 1024
    print(f"done in {time.time() - t_start:.1f}s · scanned {len(stocks)}/{len(tickers)} · errors {len(failed)} · "
          f"data.json {size_kb:.0f}KB · detail {detail_files} files {detail_mb:.1f}MB")
    print("counts:", counts, "· data_date:", data_date, "· intraday:", intraday)
    print("top5:", [(r["t"], r["sc"], r["im"] + r["cr"], r["im"], r["cr"], r["m"], r["ig"]) for r in stocks[:5]])
    if failed:
        print("failed:", sorted(set(failed))[:30], file=sys.stderr)


if __name__ == "__main__":
    main()
