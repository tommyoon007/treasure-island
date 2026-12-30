#!/usr/bin/env python3
"""🎯 시황 자동 프리셋 — 거시 데이터(유동성 레이더 · 크래시 위험지수 · Shadow v2 · VIX · SPY 150일선)로
오늘 장세를 bull / pullback / crash 로 분류한다 (v9).

수집원 (모두 공개 JSON · 표준 라이브러리만 사용)
  · 💧 유동성 레이더  https://tommyoon007.github.io/liquidity-radar/data/liquidity.json
      overall.score · overall.label (매우 긴축 / 긴축 주의 / 중립 / 완화 우위 / 유동성 풍부)
  · 🛡️ market-crash-alert  https://tommyoon007.github.io/market-crash-alert/data.json
      data.* (21지표 → 위험지수 0~100, market-crash-alert app.js 계산식을 그대로 옮긴 순수 Python 포트)
      shadowV2.score · shadowV2.zone · data.VIXCLS 최신값
  · SPY / SPY 150일선 이격은 스캔 결과(SPY 행 p · m[0])에서 그대로 받는다.

분류 규칙 (v9 · 화면 ? 설명 모드에도 같은 문구를 적는다)
  🚨 crash    : crash_score ≥ 60 OR shadow_score ≥ 65 OR vix ≥ 28 OR spy_ma150_pct ≤ −5 OR liquidity_score < 30
  📈 bull     : NOT crash AND crash_score < 35 AND shadow_score < 50 AND vix < 18
                AND liquidity_score ≥ 45 AND spy_ma150_pct ≥ 0
  📉 pullback : 그 외 (기본값 — 입력이 비어 조건을 확인할 수 없을 때도 pullback)

외부 JSON 하나가 일시에 안 받아지면 직전 regime 값으로 그 필드만 이어 쓰고(fallback 목록에 기록),
그래도 계산이 안 되면 예외를 밖으로 던지지 않는다 — scan.py 가 절대 깨지지 않게.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import urllib.request

KST = dt.timezone(dt.timedelta(hours=9))
LIQUIDITY_URL = "https://tommyoon007.github.io/liquidity-radar/data/liquidity.json"
CRASH_URL = "https://tommyoon007.github.io/market-crash-alert/data.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
DEFAULT_TIMEOUT = 12

REGIME_META = {
    "bull": {"label": "📈 상승장", "short": "상승장"},
    "pullback": {"label": "📉 조정·눌림목", "short": "조정·눌림목"},
    "crash": {"label": "🚨 공포·급락", "short": "공포·급락"},
}

RULE_TEXT = (
    "🚨 공포·급락 = 크래시 위험지수 ≥ 60 또는 Shadow v2 ≥ 65 또는 VIX ≥ 28 또는 "
    "SPY 150일선 이격 ≤ −5% 또는 유동성 점수 < 30 · "
    "📈 상승장 = 급락 아님 + 크래시 < 35 + Shadow v2 < 50 + VIX < 18 + 유동성 ≥ 45 + SPY 150일선 위(≥ 0%) · "
    "📉 조정·눌림목 = 그 외"
)

# ─────────────────────────────────────────────────────────────────────────────
# 🛡️ market-crash-alert 위험지수 순수 Python 포트
#    (tommyoon007/market-crash-alert app.js INDICATORS · RISK_MODEL · GROUP_CONFIG 그대로)
# ─────────────────────────────────────────────────────────────────────────────
CRASH_INDICATORS = [
    dict(id="BAMLH0A0HYM2", group="credit", weight=20, inverse=False, no_momentum=False,
         bands=[(8, None, 5), (6, None, 4), (5, None, 3), (4, None, 2), (3, None, 1), (None, None, 0)]),
    dict(id="BAMLH0A3HYC", group="credit", weight=12, inverse=False, no_momentum=False,
         bands=[(12, None, 5), (10, None, 4), (8, None, 3), (6, None, 2), (5, None, 1), (None, None, 0)]),
    dict(id="HY_OAS_CHG20", group="credit", weight=22, inverse=False, no_momentum=True,
         bands=[(0.75, None, 5), (0.4, None, 4), (0.2, None, 3), (0.08, None, 2), (0, None, 1), (None, None, 0)]),
    dict(id="CCC_HY_GAP", group="credit", weight=18, inverse=False, no_momentum=False,
         bands=[(9, None, 5), (7.5, None, 4), (6.5, None, 3), (5.5, None, 2), (4.75, None, 1), (None, None, 0)]),
    dict(id="BAMLC0A0CM", group="credit", weight=16, inverse=False, no_momentum=False,
         bands=[(3.5, None, 5), (2.4, None, 4), (1.9, None, 3), (1.45, None, 2), (1.1, None, 1), (None, None, 0)]),
    dict(id="HYG_CHG20", group="credit", weight=12, inverse=True, no_momentum=True,
         bands=[(None, -8, 5), (None, -5, 4), (None, -3.5, 3), (None, -2, 2), (None, -0.5, 1), (None, None, 0)]),
    dict(id="VIXCLS", group="market", weight=15, inverse=False, no_momentum=False,
         bands=[(40, None, 5), (30, None, 4), (25, None, 3), (20, None, 2), (15, None, 1), (None, None, 0)]),
    dict(id="VIX_TERM", group="market", weight=15, inverse=True, no_momentum=False,
         bands=[(None, 0.85, 5), (None, 0.93, 4), (None, 1, 3), (None, 1.06, 2), (None, 1.18, 1), (None, None, 0)]),
    dict(id="MOVE", group="market", weight=13, inverse=False, no_momentum=False,
         bands=[(155, None, 5), (140, None, 4), (130, None, 3), (120, None, 2), (100, None, 1), (None, None, 0)]),
    dict(id="SP500_200MA_GAP", group="market", weight=9, inverse=True, no_momentum=False,
         bands=[(None, -20, 5), (None, -12, 4), (None, -7, 3), (None, -3, 2), (None, 2, 1), (None, None, 0)]),
    dict(id="KRE_CHG20", group="market", weight=9, inverse=True, no_momentum=True,
         bands=[(None, -25, 5), (None, -15, 4), (None, -9, 3), (None, -4, 2), (None, 2, 1), (None, None, 0)]),
    dict(id="VVIX", group="market", weight=23, inverse=False, no_momentum=False,
         bands=[(140, None, 5), (120, None, 4), (105, None, 3), (90, None, 2), (75, None, 1), (None, None, 0)]),
    dict(id="OPT_PCR", group="market", weight=8, inverse=False, no_momentum=False,
         bands=[(4.0, None, 5), (3.5, None, 4), (3.0, None, 3), (2.7, None, 2), (1.9, None, 1), (None, None, 0)]),
    dict(id="OPT_SKEW", group="market", weight=8, inverse=False, no_momentum=False,
         bands=[(9.5, None, 5), (7.5, None, 4), (6.0, None, 3), (4.8, None, 2), (3.5, None, 1), (None, None, 0)]),
    dict(id="NFCI", group="financial", weight=20, inverse=False, no_momentum=False,
         bands=[(1, None, 5), (0.5, None, 4), (0.25, None, 3), (0, None, 2), (-0.5, None, 1), (None, None, 0)]),
    dict(id="SOFR_IORB_MA5", group="financial", weight=25, inverse=False, no_momentum=False,
         bands=[(20, None, 5), (10, None, 4), (5, None, 3), (2, None, 2), (0, None, 1), (None, None, 0)]),
    dict(id="NET_LIQ_CHG13", group="financial", weight=35, inverse=True, no_momentum=False,
         bands=[(None, -7, 5), (None, -5, 4), (None, -3, 3), (None, -1.5, 2), (None, 0, 1), (None, None, 0)]),
    dict(id="DFII10_CHG20", group="financial", weight=20, inverse=False, no_momentum=True,
         bands=[(0.6, None, 5), (0.37, None, 4), (0.27, None, 3), (0.15, None, 2), (0, None, 1), (None, None, 0)]),
    dict(id="T10Y2Y", group="recession", weight=30, inverse=True, no_momentum=False,
         bands=[(None, -1, 5), (None, -0.5, 4), (None, 0, 3), (None, 0.25, 2), (None, 0.75, 1), (None, None, 0)]),
    dict(id="T10Y3M", group="recession", weight=30, inverse=True, no_momentum=False,
         bands=[(None, -1, 5), (None, -0.5, 4), (None, 0, 3), (None, 0.25, 2), (None, 1, 1), (None, None, 0)]),
    dict(id="SAHMREALTIME", group="recession", weight=40, inverse=False, no_momentum=False,
         bands=[(0.5, None, 5), (0.4, None, 4), (0.3, None, 3), (0.2, None, 2), (0.1, None, 1), (None, None, 0)]),
]
CRASH_GROUPS = {
    "credit": {"weight": 38},
    "market": {"weight": 37},
    "financial": {"weight": 15},
    "recession": {"weight": 10},
}
CRASH_MODEL = dict(level_weight=0.55, percentile_weight=0.45, percentile_low=0.60, percentile_high=0.95,
                   momentum_weight=0.18, momentum_cap=2.5, momentum_steps=((5, 0.50), (20, 0.35)))
OVERALL_RISK_BANDS = [(0, 9, "극안정"), (10, 19, "매우 낮음"), (20, 29, "낮음"), (30, 39, "관심"),
                      (40, 49, "주의"), (50, 59, "경계"), (60, 69, "고위험"), (70, 79, "심각"),
                      (80, 89, "위기"), (90, 100, "극단 공황")]


def _clean_obs(series):
    obs = (series or {}).get("observations") or []
    out = []
    for row in obs:
        if isinstance(row, list) and len(row) >= 2 and row[1] is not None:
            try:
                out.append([str(row[0]), float(row[1])])
            except (TypeError, ValueError):
                continue
    out.sort(key=lambda x: x[0], reverse=True)
    return out


def _get_risk_band(value, ind):
    for band in ind["bands"]:
        lo, hi, _score = band
        if ind["inverse"]:
            if hi is None or value <= hi:
                return band
        else:
            if lo is None or value >= lo:
                return band
    return ind["bands"][-1]


def _percentile_of(quantiles, value):
    if not quantiles or len(quantiles) < 2:
        return None
    if value <= quantiles[0][1]:
        return 0.005
    if value >= quantiles[-1][1]:
        return 0.995
    for i in range(1, len(quantiles)):
        if value <= quantiles[i][1]:
            low_p, low_v = quantiles[i - 1]
            high_p, high_v = quantiles[i]
            span = high_v - low_v
            ratio = 0.5 if span == 0 else (value - low_v) / span
            return low_p + (high_p - low_p) * ratio
    return 0.995


def _risk_percentile(ind, value, obs_series):
    cal = (obs_series or {}).get("calibration") or {}
    raw = _percentile_of(cal.get("quantiles"), value)
    if raw is None:
        return None
    return 1 - raw if ind["inverse"] else raw


def _normalize_percentile(p):
    span = CRASH_MODEL["percentile_high"] - CRASH_MODEL["percentile_low"]
    if not span:
        return 0.0
    return max(0.0, min(1.0, (p - CRASH_MODEL["percentile_low"]) / span))


def _momentum_z(ind, series, offset=0):
    if ind["no_momentum"]:
        return 0.0
    obs = _clean_obs(series)
    cal = (series or {}).get("calibration") or {}
    if offset >= len(obs):
        return 0.0
    latest_value = obs[offset][1]
    direction = -1 if ind["inverse"] else 1
    changes = cal.get("change") or {}
    weighted = 0.0
    weight_used = 0.0
    for step, weight in CRASH_MODEL["momentum_steps"]:
        if offset + step >= len(obs):
            continue
        prev_value = obs[offset + step][1]
        stats = changes.get(str(step)) or {}
        deviation = stats.get("std")
        try:
            deviation = float(deviation)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(deviation) or deviation <= 0:
            continue
        weighted += weight * ((direction * (latest_value - prev_value)) / deviation)
        weight_used += weight
    if not weight_used:
        return 0.0
    z = weighted / weight_used
    cap = CRASH_MODEL["momentum_cap"]
    return max(-cap, min(cap, z))


def _indicator_contribution(ind, series, offset=0):
    obs = _clean_obs(series)
    if offset >= len(obs):
        return None
    value = obs[offset][1]
    band = _get_risk_band(value, ind)
    level = band[2] / 5.0
    pct = _risk_percentile(ind, value, series)
    relative = None if pct is None else _normalize_percentile(pct)
    if relative is not None:
        contribution = CRASH_MODEL["level_weight"] * level + CRASH_MODEL["percentile_weight"] * relative
    else:
        contribution = level
    return dict(indicator=ind, contribution=max(0.0, min(1.0, contribution)),
                momentum=_momentum_z(ind, series, offset))


def _apply_momentum(base, momentum):
    value = 100 * base * (1 + CRASH_MODEL["momentum_weight"] * momentum)
    return int(round(max(0.0, min(100.0, value))))


def _blend(items):
    weight_sum = sum(it["indicator"]["weight"] for it in items)
    if not weight_sum:
        return 0.0, 0.0, 0
    contribution = sum(it["indicator"]["weight"] * it["contribution"] for it in items) / weight_sum
    momentum = sum(it["indicator"]["weight"] * it["momentum"] for it in items) / weight_sum
    return contribution, momentum, _apply_momentum(contribution, momentum)


def crash_risk_score(crash_doc):
    """market-crash-alert data.json → 위험지수 0~100 (없으면 None)."""
    data = (crash_doc or {}).get("data") or {}
    items = []
    for ind in CRASH_INDICATORS:
        series = data.get(ind["id"])
        if not series:
            continue
        item = _indicator_contribution(ind, series)
        if item:
            items.append(item)
    if not items:
        return None
    groups = {}
    for key, config in CRASH_GROUPS.items():
        gi = [it for it in items if it["indicator"]["group"] == key]
        if not gi:
            groups[key] = None
            continue
        _b, _m, score = _blend(gi)
        groups[key] = score
    wsum = 0.0
    base_sum = 0.0
    mom_sum = 0.0
    for key, config in CRASH_GROUPS.items():
        if groups[key] is None:
            continue
        gi = [it for it in items if it["indicator"]["group"] == key]
        base, mom, _s = _blend(gi)
        wsum += config["weight"]
        base_sum += config["weight"] * base
        mom_sum += config["weight"] * mom
    if not wsum:
        return None
    return _apply_momentum(base_sum / wsum, mom_sum / wsum)


def crash_band(score):
    if score is None:
        return None
    for lo, hi, label in OVERALL_RISK_BANDS:
        if lo <= score <= hi:
            return label
    return None


def _latest_value(series):
    obs = _clean_obs(series)
    return obs[0][1] if obs else None


# ─────────────────────────────────────────────────────────────────────────────
# 수집 · 분류
# ─────────────────────────────────────────────────────────────────────────────
def fetch_json(url, timeout=DEFAULT_TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/plain,*/*",
                                               "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _num(v, nd=2):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return round(f, nd)


def _fmt(v, nd=1):
    if v is None:
        return "—"
    s = ("%." + str(nd) + "f") % float(v)
    return s.replace("-", "−")


def classify(m):
    """m(dict) → (key, reasons[]). 규칙은 모듈 docstring 그대로."""
    cs = m.get("crash_score")
    sh = m.get("shadow_score")
    vix = m.get("vix")
    spy = m.get("spy_ma150_pct")
    liq = m.get("liquidity_score")

    crash_hits = []
    ok_crash = []
    if cs is not None:
        (crash_hits if cs >= 60 else ok_crash).append("크래시 %s%s60" % (_fmt(cs, 0), " ≥ " if cs >= 60 else " < "))
    if sh is not None:
        (crash_hits if sh >= 65 else ok_crash).append("Shadow v2 %s%s65" % (_fmt(sh, 1), " ≥ " if sh >= 65 else " < "))
    if vix is not None:
        (crash_hits if vix >= 28 else ok_crash).append("VIX %s%s28" % (_fmt(vix, 2), " ≥ " if vix >= 28 else " < "))
    if spy is not None:
        (crash_hits if spy <= -5 else ok_crash).append("SPY 150일선 %s%%%s−5%%" % (_fmt(spy, 2), " ≤ " if spy <= -5 else " > "))
    if liq is not None:
        (crash_hits if liq < 30 else ok_crash).append("유동성 %s%s30" % (_fmt(liq, 1), " < " if liq < 30 else " ≥ "))

    if crash_hits:
        reasons = ["🚨 급락 조건 성립: " + " · ".join(crash_hits),
                   "→ 🚨 공포·급락 프리셋 (보유 포함 · 지지 근접 · 과열 제외 · 전체 탭)"]
        return "crash", reasons

    bull_hits = []
    bull_miss = []
    checks = [
        ("크래시", cs, (cs is not None and cs < 35), "35 미만"),
        ("Shadow v2", sh, (sh is not None and sh < 50), "50 미만"),
        ("VIX", vix, (vix is not None and vix < 18), "18 미만"),
        ("유동성", liq, (liq is not None and liq >= 45), "45 이상"),
        ("SPY 150일선", spy, (spy is not None and spy >= 0), "0% 이상"),
    ]
    for name, val, ok, cond in checks:
        if val is None:
            bull_miss.append("%s 데이터 없음" % name)
        elif ok:
            bull_hits.append("%s %s" % (name, ("%s%%" % _fmt(val, 2)) if name == "SPY 150일선" else _fmt(val, 1 if name in ("유동성", "Shadow v2") else 2)))
        else:
            bull_miss.append("%s %s (%s 필요)" % (name, ("%s%%" % _fmt(val, 2)) if name == "SPY 150일선" else _fmt(val, 1 if name in ("유동성", "Shadow v2") else 2), cond))

    if not bull_miss:
        reasons = ["📈 상승장 조건 충족: " + " · ".join(bull_hits),
                   "→ 📈 상승장 프리셋 (보유 제외 · 거장 엄선 · 과열 제외 · 크로스 직전 탭)"]
        return "bull", reasons

    reasons = []
    if ok_crash:
        reasons.append("🚨 급락 조건 없음: " + " · ".join(ok_crash))
    reasons.append("📈 상승장 미충족: " + " · ".join(bull_miss))
    reasons.append("→ 📉 조정·눌림목 프리셋 (보유 제외 · 150/300 지지 근접 · 과열 제외 · 상승 다이버전스 · 크로스 직전 탭)")
    return "pullback", reasons


def build_regime(spy_price=None, spy_ma150_pct=None, prev=None, timeout=DEFAULT_TIMEOUT, log=None):
    """거시 JSON 2종 + SPY 150일선 이격 → regime dict. 실패해도 예외 없이 prev로 폴백."""
    prev = prev or {}
    fallback = []
    liq_doc = crash_doc = None
    try:
        liq_doc = fetch_json(LIQUIDITY_URL, timeout)
    except Exception as e:  # noqa: BLE001
        fallback.append("유동성 레이더 조회 실패(%s) — 직전 값 사용" % type(e).__name__)
        if log:
            log("  ! liquidity fetch fail: %s" % e)
    try:
        crash_doc = fetch_json(CRASH_URL, timeout)
    except Exception as e:  # noqa: BLE001
        fallback.append("크래시 레이더 조회 실패(%s) — 직전 값 사용" % type(e).__name__)
        if log:
            log("  ! crash fetch fail: %s" % e)

    liquidity_score = liquidity_regime = liquidity_label = None
    liq_as_of = None
    if isinstance(liq_doc, dict):
        ov = liq_doc.get("overall") or {}
        liquidity_score = _num(ov.get("score"), 1)
        liquidity_regime = ov.get("label")
        liquidity_label = liquidity_regime
        liq_as_of = (liq_doc.get("meta") or {}).get("data_as_of")
    if liquidity_score is None:
        liquidity_score = _num(prev.get("liquidity_score"), 1)
        liquidity_regime = prev.get("liquidity_regime")

    crash_score = vix = shadow_score = shadow_label = None
    crash_data_date = None
    if isinstance(crash_doc, dict):
        try:
            crash_score = crash_risk_score(crash_doc)
        except Exception as e:  # noqa: BLE001
            fallback.append("크래시 위험지수 계산 실패 — 직전 값 사용")
            if log:
                log("  ! crash score calc fail: %s" % e)
        sv = crash_doc.get("shadowV2") or {}
        shadow_score = _num(sv.get("score"), 1)
        shadow_label = sv.get("zone")
        vix = _num(_latest_value((crash_doc.get("data") or {}).get("VIXCLS")), 2)
        crash_data_date = crash_doc.get("latest_observation")
    if crash_score is None:
        crash_score = prev.get("crash_score")
    if shadow_score is None:
        shadow_score = _num(prev.get("shadow_score"), 1)
        shadow_label = prev.get("shadow_label")
    if vix is None:
        vix = _num(prev.get("vix"), 2)

    spy_price = _num(spy_price, 2) if spy_price is not None else _num(prev.get("spy_price"), 2)
    spy_ma150_pct = _num(spy_ma150_pct, 2) if spy_ma150_pct is not None else _num(prev.get("spy_ma150_pct"), 2)

    m = dict(crash_score=crash_score, shadow_score=shadow_score, vix=vix,
             spy_ma150_pct=spy_ma150_pct, liquidity_score=liquidity_score)
    key, reasons = classify(m)
    if fallback:
        reasons = reasons + fallback

    summary = "유동성 %s(%s) · 크래시 위험 %s/100%s · Shadow v2 %s(%s) · VIX %s · SPY 150일선 %s%%" % (
        liquidity_regime or "—", _fmt(liquidity_score, 1),
        _fmt(crash_score, 0), (" " + crash_band(crash_score)) if crash_band(crash_score) else "",
        shadow_label or "—", _fmt(shadow_score, 1),
        _fmt(vix, 2),
        _fmt(spy_ma150_pct, 2),
    )
    now_kst = dt.datetime.now(KST)
    return {
        "key": key,
        "label": REGIME_META[key]["label"],
        "short": REGIME_META[key]["short"],
        "summary": summary,
        "as_of": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        "data_date": crash_data_date or liq_as_of or prev.get("data_date"),
        "liquidity_score": liquidity_score,
        "liquidity_regime": liquidity_regime,
        "crash_score": crash_score,
        "crash_band": crash_band(crash_score),
        "shadow_score": shadow_score,
        "shadow_label": shadow_label,
        "vix": vix,
        "spy_price": spy_price,
        "spy_ma150_pct": spy_ma150_pct,
        "reasons": reasons,
        "rule": RULE_TEXT,
        "rule_version": 1,
        "fallback": fallback,
    }


if __name__ == "__main__":
    import sys
    prev = None
    try:
        with open(sys.argv[1] if len(sys.argv) > 1 else "data/data.json", encoding="utf-8") as f:
            d = json.load(f)
        prev = d.get("regime")
        spy = next((r for r in d.get("stocks", []) if r.get("t") == "SPY"), None)
        reg = build_regime(spy and spy.get("p"), (spy.get("m") or [None])[0], prev, log=print)
    except Exception as e:  # noqa: BLE001
        print("preview without local data:", e)
        reg = build_regime(None, None, prev, log=print)
    print(json.dumps(reg, ensure_ascii=False, indent=2))
