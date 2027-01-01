/* 🏝️ 보물섬 — 미국 보물주 발굴 (web PWA + Pickle mini-app 공용 프론트엔드) */
(function () {
  "use strict";
  var MINI = window.__TI_MODE__ === "mini";
  var API_BASE = MINI ? "api/" : "data/";
  var FILES = { data: MINI ? "api/all" : "data/data.json", detail: MINI ? "api/detail?t=" : "data/detail/", bt: MINI ? "api/backtest" : "data/backtest.json" };

  var STATE_TXT = { 0: "관망", 1: "직전", 2: "돌파", 3: "상승" };
  var STATE_ICO = { 0: "·", 1: "⚡", 2: "▲", 3: "↗" };
  var IND = [
    { k: "ad", nm: "ADX", name: "ADX · PDI/MDI (14)", scale: "1칸=2pt", sub: "PDI−MDI ÷ 2pt" },
    { k: "st", nm: "Sto", name: "Sto %K(10,5) · %D(5)", scale: "1칸=1.5pt", sub: "(K−D) ÷ 1.5pt" },
    { k: "rs", nm: "RSI", name: "RSI(14) · Signal(6)", scale: "1칸=1pt", sub: "RSI−Signal ÷ 1pt" },
    { k: "mc", nm: "MACD", name: "MACD(12,26) · Signal(9)", scale: "Δ 정규화", sub: "(MACD−Signal) 정규화 ×10칸" }
  ];
  var MAS = [
    { i: 0, lb: "150일", nm: "150일선" }, { i: 1, lb: "300일", nm: "300일선" },
    { i: 2, lb: "150주", nm: "150주선" }, { i: 3, lb: "300주", nm: "300주선" }
  ];
  var TABS = [
    { id: "imminent", lb: "⚡ 크로스 직전" }, { id: "crossed", lb: "▲ 방금 돌파" },
    { id: "perfect", lb: "🔥 4박자 만점" }, { id: "all", lb: "전체" }
  ];
  var STAGES = {
    1: { lb: "바닥/횡보", desc: "바닥/횡보 — 긴 하락 뒤 기초를 다지는 구간. 150·200일선 돌파 확인 전엔 소액·관망" },
    2: { lb: "상승 추세", desc: "상승 추세 — 종가가 150·200일선 위, 50·150·200일선 정배열, 200일선 상승 중" },
    3: { lb: "고점/둔화", desc: "고점/둔화 — 200일선 위지만 50일선 힘이 약해지거나 200일선이 평탄" },
    4: { lb: "하락 추세", desc: "하락 추세 — 150·200일선 아래 + 이평선 역배열. 신규 매수 금지" }
  };
  var EX_FILTERS = [
    { k: "s2", lb: "Stage 2 상승" },
    { k: "rvol", lb: "RVOL 1.5배↑" },
    { k: "vcp", lb: "VCP 압축" },
    { k: "cool", lb: "과열 제외" },
    { k: "wk", lb: "주봉 일치(3~4)" },
    { k: "bb", lb: "BB 스퀴즈", v6: true },
    { k: "div", lb: "상승 다이버전스", v6: true },
    { k: "obv", lb: "OBV 매집", v6: true },
    { k: "pat", lb: "W/컵 패턴", v6: true }
  ];
  var V6_DEFS = [
    { k: "bb_squeeze", lb: "BB 스퀴즈", sub: "John Carter · BB(20,2σ) 폭 4σ÷중심이 직전 120거래일 15분위 이하" },
    { k: "bull_div", lb: "상승 다이버전스", sub: "확정 피벗 저점 2개(10~60거래봉) — 가격 더 낮은 저점에서 RSI(14) 또는 MACD(12,26) 더 높은 저점" },
    { k: "obv_acc", lb: "OBV 매집", sub: "OBV 20일 정규화 기울기 ≥ 0.02·평균거래량/일 + 주가 횡보/약세(≤ +0.10%/일), 또는 OBV 20일 고점권 + 주가 20일 저점권" },
    { k: "chart_pat", lb: "W / 컵 패턴", sub: "피벗 기반 W 이중바닥(넥라인 −3%..+4%) · 컵앤핸들 프록시(깊이 10~38%, 손잡이 ≤12%)" }
  ];

  /* ───────── 📘 v8 화면 설명 모드 — 초보자용 쉬운 말 풀이 ─────────
     상단 ? 버튼을 누르면 data-guide="on" 이 되고, data-help-title 이 붙은 요소를 태치하면 아래 카드에 제목·설명·팁이 뜬다. */
  var HELP = {
    pinBar: { t: "📌 지수·대표 ETF 바", d: "SPY·QQQ·IWM·DIA·SMH·TLT·GLD 같은 대표 ETF의 오늘 등락률을 한눈에 보여 줘요. 종목 옆 점 색은 4박자 중 몇 개가 켜졌는지 알려 줘요.", p: "설명 모드를 끄고 ETF를 누르면 그 ETF의 60일 차트와 게이지가 바로 열려요." },
    held: { t: "보유 종목 제외", d: "내가 이미 가진 종목은 목록에서 빼 주는 스위치예요. 켜면 새로 살 후보만 보여요.", p: "기본값은 꺼짐(보유 종목 포함)이에요. 켜고 끄기를 바꿔도 시황 프리셋 금색 표시는 그대로 유지돼요." },
    master: { t: "🛡️ 거장 엄선", d: "과열이 아니고, 추세의 힘(ADX 15 이상)이 남아 있는 종목만 골라요. v14부터는 Stage 2 상승 추세 요건 없이 골라요.", p: "기본값은 켜짐이에요. 결과가 너무 적으면 끄고 전체 후보를 보세요." },
    refresh: { t: "↻ 새로고침", d: "최신 스캔 데이터를 다시 불러와요.", p: "잠시 기다렸다가 다시 눌러 보세요." },
    search: { t: "🔍 종목 검색", d: "티커(LW 등)나 회사 이름으로 원하는 종목을 찾아요. 평소엔 숨어 있다가 누르면 헤더 바로 아래에 펼쳐져요.", p: "다시 누르거나 ✕를 누르면 검색창이 다시 숨겨져요." },
    drawer: { t: "⚙️ 세부 필터", d: "150·300 근접, Stage 2, RVOL, VCP, 과열 제외, 주봉 일치, BB 스퀴즈 같은 추가 필터를 여기 접어 두었어요.", p: "누르면 펼쳐지고 다시 누르면 접혀요. 설명 모드에서는 자동으로 펼쳐져요." },
    asset: { t: "자산 구분 (전체 / 주식만 / ETF)", d: "전체는 ETF와 주식(개별주)을 함께, 주식만은 회사 주식만, ETF는 지수·섹터·매크로 ETF 30개만 보여 줘요.", p: "ETF를 누르면 거장 엄선·보유 제외가 잠시 풀려서 SPY·QQQ까지 모두 보여요. 다른 자산으로 돌아오면 보던 탭으로 복귀하고, 마지막 선택은 기억해 새로고침해도 유지돼요." },
    spectrum: { t: "색상환 스펙트럼 게이지", d: "왼쪽 회색(−10)은 시그널·이평선에서 한참 아래, 가운데 주황(0)은 만나는 지점, 오른쪽 보라(+10)는 위로 강하게 벗어난 상태예요.", p: "0에 가까울수록 크로스(만남)가 코앞이에요. 막대 1칸 = 1단계예요." },
    cardBeats: { t: "0 자리 + 4박자 상태 · 보물 점수", d: "0 자리(150·300선·실적 D-Day) → 1 ADX → 2 Sto → 3 RSI → 4 MACD(히스토그램 ↗반전 포함) 순서예요. 네 박자의 상태(관망·직전·돌파·상승)와 종합 점수 '보물 N점'을 보여 줘요.", p: "보물 점수는 4박자 크로스(75점) + 이평선 근접(25점) + 품질 가점(최대 +6: RVOL≥1.5 +2 · 주봉 3~4 +1.5 · R:R≥2 +1 · 0 자리 ▲지지 ±5% +1.5, VCP 가점은 v14부터 0)으로 계산해요." },
    zeroStep: { t: "0단계 자리 확인 (v12)", d: "4박자를 보기 전에 먼저 자리를 봐요 — 150·300 일·주선 4개 중 주가와 가장 가까운 선의 이격(%)과 방향(▲지지 / ▼저항), 그리고 실적 D-Day(30일 안)를 한 줄로 보여 줘요.", p: "실전 순서는 0 자리 확인(150·300선·실적 D-Day) → 1 ADX → 2 Sto → 3 RSI → 4 MACD(히스토그램 ↗반전 포함). 이평선이 받쳐 주는 자리(▲지지)이고 실적이 코앞이 아니면 더 편해요." },
    macdRev: { t: "↗반전 · MACD 히스토그램 반전", d: "골든크로스를 끝까지 기다리지 않고, MACD 히스토그램(막대 = MACD − Signal)이 음수에서 줄어들다 위로 고개를 드는 순간에 붙는 짧은 힌트예요. 카드는 요약값(음수 & 전일 대비 0 쪽 접근), 상세 창은 data/detail 시계열로 전일 히스토그램과 비교해 정확히 계산해요.", p: "4박자 마지막 단계의 '미리 반등 자리' 힌트예요. 0단계 자리와 1~3박자가 좋을 때만 참고하세요." },
    cardBadges: { t: "카드 배지 (S2 · RS · R:R 등)", d: "S2=Stage 2 상승 추세, RS=상대 강도(1~99), RVOL=거래량 배수, VCP=압축, 주봉=주봉 4박자, R:R=손익비예요.", p: "배지는 조건을 통과했을 때만 켜져요. 각 배지의 정확한 조건은 상세 창에서 볼 수 있어요." },
    beatGauges: { t: "4박자 크로스 게이지", d: "가운데 주황 선이 0(시그널과 만나는 지점)이에요. 오른쪽으로 차면 시그널 위, 왼쪽으로 차면 아래예요.", p: "오른쪽 배지(▲ +3, ▼ −2)가 지금 위치를 숫자로 보여 줘요." },
    maGauges: { t: "150·300 이평선 게이지", d: "주가가 150일선·300일선에서 얼마나 떨어져 있는지 보여 줘요. 1칸 = 1%이고 가운데가 0(터치)이에요.", p: "오른쪽(▲)이면 이평선이 받쳐 주는 지지, 왼쪽(▼)이면 위에서 막는 저항이에요." },
    cta: { t: "💎 모아 최종 의견 →", d: "이 종목의 상세 창을 열고, 재무·차트·손익비를 종합한 최종 의견(매수/관망/말림)을 모아에게 요청해요.", p: "설명 모드를 끄고 카드 아무 곳이나 누르면 같은 상세 창이 열려요." },
    ctaModal: { t: "💎 모아 최종 의견 요청", d: "지금 고른 종목을 모아에게 보내 '최종 의견(매수/관망/말림)'과 근거를 물어보는 버튼이에요.", p: "상세 창을 열면 화면 맨 아래에 항상 고정돼 있어요." },
    "tab:imminent": { t: "⚡ 크로스 직전", d: "4박자 지표가 시그널 선을 막 넘어서려는(크로스 직전) 종목만 보여 줘요.", p: "처음 화면의 기본 탭이에요. 4박자 중 하나라도 '직전'이면 여기에 나와요." },
    "tab:crossed": { t: "▲ 방금 돌파", d: "4박자 지표가 시그널 선을 막 넘어선(골든크로스) 종목만 보여 줘요.", p: "점수가 높은 순서로 나와요." },
    "tab:perfect": { t: "🔥 4박자 만점", d: "ADX·Sto·RSI·MACD 네 가지가 모두 좋은 신호인 종목만 모았어요.", p: "가장 엄격한 탭이라 종목이 몇 개 없을 때도 있어요." },
    "tab:all": { t: "전체", d: "탭과 상관없이 현재 필터를 통과한 모든 종목을 보여 줘요.", p: "찾는 종목이 없거나 후보를 넓게 볼 때 누르세요." },
    "f:near": { t: "150·300 근접(±5%)", d: "현재 주가가 150일선이나 300일선에서 5% 안쪽으로 가까운 종목만 골라요.", p: "이평선에 딱 붙어 눌림목을 노릴 때 쓰는 필터예요." },
    "f:up": { t: "▲ 지지", d: "주가가 150·300 이평선 위에 있어서 이평선이 바닥을 받쳐 주는(지지) 종목만 보여 줘요.", p: "상승 추세에서 눌렸을 때 받쳐 줄 자리가 있는 종목이에요." },
    "f:dn": { t: "▼ 저항", d: "주가가 150·300 이평선 아래에 있어서 이평선이 위에서 막고 있는(저항) 종목만 보여 줘요.", p: "위의 이평선을 뚫는지 지켜보면 좋아요." },
    "ex:s2": { t: "Stage 2 상승", d: "주가가 150·200일선 위에 있고 이평선이 위로 정렬된 '상승 추세' 종목만 보여 줘요.", p: "가장 중요하게 보는 추세 조건이에요." },
    "ex:rvol": { t: "RVOL 1.5배↑", d: "최근 거래량이 평소(20일 평균)보다 1.5배 이상 터진 종목만 골라요.", p: "거래량이 실리면 돌파가 더 잘 돼요." },
    "ex:vcp": { t: "VCP 압축", d: "가격 변동폭과 거래량이 점점 줄며 조용히 힘을 모으는 종목이에요.", p: "조용히 압축된 뒤 크게 터지는 자리를 노려요." },
    "ex:cool": { t: "과열 제외", d: "RSI 70 이상이나 Sto 80 이상으로 너무 뜨거워진 종목을 빼요.", p: "추격 매수를 피하고 싶을 때 켜세요." },
    "ex:wk": { t: "주봉 일치(3~4)", d: "주봉 차트에서도 4박자 중 3개 이상이 좋은 신호인 종목만 보여 줘요.", p: "큰 파도(주봉)가 위로 향할 때 신뢰도가 높아요." },
    "ex:bb": { t: "BB 스퀴즈", d: "볼린저 밴드 폭이 최근 120일 중 가장 좁은 수준으로 오므라든 종목이에요.", p: "변동성이 줄었다가 크게 터지기 직전 자리예요." },
    "ex:div": { t: "상승 다이버전스", d: "주가는 전보다 낮은 저점인데 RSI·MACD는 오히려 높아진 종목이에요.", p: "하락이 힘을 잃고 반등할 준비를 하는 신호예요." },
    "ex:obv": { t: "OBV 매집", d: "주가는 조용한데 거래량 흐름(OBV)이 꾸준히 올라가는 종목이에요.", p: "큰손이 조용히 모으는 신호로 봐요." },
    "ex:pat": { t: "W/컵 패턴", d: "W 이중바닥이나 컵앤핸들 모양이 보이는 종목을 골라요.", p: "바닥을 다지고 막 올라가려는 모양새예요." },
    regimeBar: { t: "🎯 시황 프리셋 (v9)", d: "지금 시장 상황에 맞는 필터 조합을 버튼 하나로 켜 주는 기능이에요. 버튼을 누르면 🛡️ 거장 엄선 스위치, 탭, 자산 구분, 세부 필터가 한꺼번에 바뀌어요. 보유 종목 포함/제외는 바꾸지 않고 지금 그대로 둬요.", p: "금색으로 켜진 버튼이 지금 적용 중인 프리셋이에요. 보유 종목 제외 스위치를 켜고 꺼도 금색 표시는 그대로 유지되고, 다른 필터를 손으로 바꾸면 금색 표시가 사라져요." },
    presetAuto: { t: "🤖 지금 장세 자동", d: "유동성 레이더 점수 · 크래시 위험지수 · Shadow v2 · VIX · SPY 150일선 이격을 읽어 오늘 장세를 상승장 / 조정·눌림목 / 공포·급락 중 하나로 판단하고, 그에 맞는 프리셋을 바로 적용해요.", p: "버튼 옆 배지에 오늘의 추천(예: 추천 📉 조정·눌림목)이 보이고, 누르면 그 프리셋이 켜져요. 보유 종목 포함/제외는 지금 설정 그대로 유지돼요." },
    presetBull: { t: "📈 상승장 프리셋", d: "🛡️ 거장 엄선 ON + 과열 제외 + ⚡ 크로스 직전 탭을 켜요. 상승 추세가 건강할 때 힘 있는 후보만 골라요. 보유 종목 포함/제외는 지금 설정 그대로 유지돼요.", p: "자동 판단 조건: 크래시 위험 < 35 · Shadow v2 < 50 · VIX < 18 · 유동성 ≥ 45 · SPY 150일선 위(≥ 0%)." },
    presetPullback: { t: "📉 조정·눌림목 프리셋", d: "150·300 이평선 근접(±5%) + ▲ 지지 + 과열 제외 + ⚡ 크로스 직전 탭을 켜요. v14부터 상승 다이버전스는 필수 조건에서 빠지고 카드 표시용 태그로만 남아요. 지수가 눌렸을 때 이평선이 받쳐 주는 자리만 골라요. 보유 종목 포함/제외는 지금 설정 그대로 유지돼요.", p: "급락은 아니지만 상승장 조건(유동성 ≥ 45 · SPY 150일선 위)이 아직 안 된 장세의 기본 추천이에요." },
    presetCrash: { t: "🚨 공포·급락 프리셋", d: "전체 탭에서 150·300 이평선 근접 + ▲ 지지 + 과열 제외만 남겨요. 급락장에서 지지선과 바닥 후보를 넓게 봐요. 보유 종목 포함/제외는 지금 설정 그대로 유지돼요.", p: "자동 판단 조건: 크래시 위험 ≥ 60 · Shadow v2 ≥ 65 · VIX ≥ 28 · SPY 150일선 −5% 이하 · 유동성 < 30 중 하나라도 해당할 때." },
    regimeStatus: { t: "오늘 시황 줄 (실시간 거시 요약)", d: "유동성 레이더 점수·등급, 크래시 위험지수(0~100), Shadow v2 점수·등급, VIX, SPY의 150일선 이격(%), 그리고 추천 프리셋을 한 줄로 보여 줘요.", p: "판단 규칙 — 🚨 공포·급락: 크래시 ≥ 60 또는 Shadow v2 ≥ 65 또는 VIX ≥ 28 또는 SPY 150일선 ≤ −5% 또는 유동성 < 30 · 📈 상승장: 급락 아님 + 크래시 < 35 + Shadow v2 < 50 + VIX < 18 + 유동성 ≥ 45 + SPY 150일선 ≥ 0% · 📉 조정·눌림목: 그 외." },
    /* 🏆 v10: TOP 5만 · 정렬 · 손익비(R:R) 초보자 설명 */
    top5: { t: "🏆 TOP 5만", d: "지금 필터와 정렬을 적용한 목록에서 맨 위 5종목만 보여 줘요. 후보가 많이 잡힐 때 앞 5개만 빠르게 훑어볼 때 써요.", p: "다시 누르면 전체 목록으로 돌아와요. 시황 프리셋·필터·검색을 바꿔도 이 설정은 그대로 유지돼요." },
    sort: { t: "정렬 (점수·손익비·근접도)", d: "목록 순서를 바꿔요. 점수순 = 보물 점수가 높은 순 · 손익비순 = 1원 위험으로 버는 돈(R:R)이 큰 순 · 근접도순 = 150·300 이평선에 가장 가까운 순이에요.", p: "금색으로 켜진 버튼이 지금 적용 중인 정렬이에요. 🏆 TOP 5만과 함께 쓰면 그 정렬의 상위 5종목만 보여요." },
    rr: { t: "손익비 (R:R)", d: "1원 잃을 각오로 들어갔을 때 몇 원 벌 수 있는지 보여 줘요 (손절까지 −1 vs 전고점 목표까지 +N).", p: "보통 1:2 이상 괜찮고 1:3 이상이면 알짜 자리예요. 1:10 이상처럼 너무 큰 건 목표까지 오래 걸릴 수 있어요." },
    /* 🏅 v13: 카드 순위 번호 배지 */
    rankNo: { t: "순위 번호 (#1·#2·#3)", d: "현재 정렬(점수순·손익비순·근접도순) 기준 순위 번호예요. 1~3위는 금색으로 강조해요.", p: "정렬 버튼이나 🏆 TOP 5만·필터·검색을 바꾸면 지금 목록에서 #1부터 다시 매겨져요." }
  };
  function helpAttr(key) {
    var h = HELP[key]; if (!h) return "";
    return ' data-help-title="' + esc(h.t) + '" data-help-desc="' + esc(h.d) + '" data-help-tip="' + esc(h.p) + '"';
  }
  function setHelpAttrs(el, key) {
    var h = HELP[key]; if (!el || !h) return;
    el.setAttribute("data-help-title", h.t);
    el.setAttribute("data-help-desc", h.d);
    el.setAttribute("data-help-tip", h.p);
  }

  // 🧭 v15 자산 필터 [전체 / 주식만 / ETF] — 마지막 선택을 기기에 기억(localStorage, 기본 all)
  var ASSET_KEY = "ti_asset_mode_v1";
  function loadAssetMode() {
    try { var v = localStorage.getItem(ASSET_KEY); if (v === "stock" || v === "etf" || v === "all") return v; } catch (e) { /* ignore */ }
    return "all";
  }
  function saveAssetMode() { try { localStorage.setItem(ASSET_KEY, S.assetMode); } catch (e) { /* ignore */ } }
  var S = {
    meta: null, stocks: [], held: {}, partial: false, total: null,
    tab: "imminent", exclHeld: false, master: true, near: false, side: null, q: "", assetMode: loadAssetMode(),
    ex: { s2: false, rvol: false, vcp: false, cool: false, wk: false, bb: false, div: false, obv: false, pat: false },
    bt: null, btLoading: false,
    cur: null, detail: null, detailT: null,
    /* 📘 v8: 설명 모드 · 세부 필터 서랍(기본 접힘) */
    guide: false, drawer: false, drawerSaved: false, helpSel: null,
    /* 🎯 v9: 시황 자동 프리셋 — regime(data.json) · 실시간 보정값 · 적용 중인 프리셋(auto|bull|pullback|crash|null) */
    regime: null, regimeLive: null, preset: null,
    /* 🏆 v10: TOP 5만 토글(기본 OFF) · 정렬(score|rr|near, 기본 score) */
    top5: false, sort: "score",
    /* 🧭 v15: ETF 자산 필터가 탭을 전체로 자동 전환할 때 원래 탭 기억 → 다른 자산으로 돌아오면 복귀 */
    prevTab: null, etfAutoTab: false
  };
  var SORTS = [
    { k: "score", lb: "점수순" },
    { k: "rr", lb: "손익비순" },
    { k: "near", lb: "근접도순" }
  ];
  var PRESET_EX_KEYS = ["s2", "rvol", "vcp", "cool", "wk", "bb", "div", "obv", "pat"];
  var PRESET_DEFS = {
    /* v11: exclHeld(보유 종목 포함/제외)는 프리셋이 건드리지 않는 사용자 토글 — 프리셋은 S.top5·S.sort 처럼 그대로 유지 */
    bull: { lb: "📈 상승장", master: true, tab: "imminent", assetMode: "all", near: false, side: null, ex: { cool: true } },
    /* v14: 상승 다이버전스(div) 필수 해제 — 승률 차이 없이 후보만 4.9배 줄이던 조건. div 는 카드 표시 배지·세부 필터 칩으로만 유지 */
    pullback: { lb: "📉 조정·눌림목", master: false, tab: "imminent", assetMode: "all", near: true, side: "up", ex: { cool: true } },
    crash: { lb: "🚨 공포·급락", master: false, tab: "all", assetMode: "all", near: true, side: "up", ex: { cool: true } }
  };
  var REGIME_LABEL = { bull: "📈 상승장", pullback: "📉 조정·눌림목", crash: "🚨 공포·급락" };
  var REGIME_HELP = { auto: "presetAuto", bull: "presetBull", pullback: "presetPullback", crash: "presetCrash" };
  var LIQ_URL = "https://tommyoon007.github.io/liquidity-radar/data/liquidity.json";
  var CRASH_URL = "https://tommyoon007.github.io/market-crash-alert/data.json";
  // 📌 v7 상단 고정 ETF 바로가기 (지수·대표 ETF)
  var PIN_ETFS = ["SPY", "QQQ", "IWM", "DIA", "SMH", "TLT", "GLD"];
  // 🛡️ 거장 엄선(기본 ON): 비과열 + ADX ≥ 15 (횡보 제외)
  // v14: Stage 2(상승 추세) 요건 제거 — 2025·2026 37만 건 백테스트에서 Stage 4 4박자 반등이 Stage 2보다 20일 승률 +4.5pp·평균 +0.86%p
  function masterOK(r) {
    return r.overheat === 0 && r.ad != null && r.ad[0] != null && r.ad[0] >= 15;
  }

  var $ = function (id) { return document.getElementById(id); };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function clamp10(v) { return Math.max(-10, Math.min(10, v)); }
  function jint(x) { return Math.round(x); }
  function fmtPrice(p) { return "$" + Number(p).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function fmtChg(c) { return (c > 0 ? "+" : "") + Number(c).toFixed(2) + "%"; }
  function kstNow() {
    try {
      var p = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date());
      return p + " KST";
    } catch (e) { return new Date().toISOString().slice(0, 16).replace("T", " ") + " UTC"; }
  }

  /* ───────── 게이지 색: 색상환 스펙트럼 (채도 상향 — 단계 구분이 또렷하게, HSL S 76~90%) ─────────
     +1 빨강 → +4 장밋빛 → +7 자주 → +10 보라 · 0 주황(최근접) ·
     -1 주황 → -2 올리브 → -3~-6 에메랄드 그린 → -7~-10 회색 */
  var SPEC_POS = [
    { n: 1, h: 0, s: 78, l: 58 }, { n: 4, h: 338, s: 77, l: 60 },
    { n: 7, h: 302, s: 76, l: 61 }, { n: 10, h: 272, s: 76, l: 62 }
  ];
  var SPEC_NEG = [
    { n: -10, h: 212, s: 8, l: 42 }, { n: -7, h: 165, s: 32, l: 48 },
    { n: -6, h: 148, s: 56, l: 50 }, { n: -3, h: 132, s: 70, l: 53 },
    { n: -2, h: 76, s: 72, l: 54 }, { n: -1, h: 36, s: 80, l: 56 }
  ];
  function specAt(step) {
    step = clamp10(step);
    if (step === 0) return { h: 28, s: 90, l: 58 }; // 0 주황(최근접)
    var arr = step > 0 ? SPEC_POS : SPEC_NEG;
    var a = arr[0], b = arr[arr.length - 1], i;
    if (step <= a.n) return a;
    if (step >= b.n) return b;
    for (i = 0; i < arr.length - 1; i++) {
      if (step >= arr[i].n && step <= arr[i + 1].n) { a = arr[i]; b = arr[i + 1]; break; }
    }
    var t = (step - a.n) / (b.n - a.n);
    var ha = a.h === 0 ? 360 : a.h;
    var h = ha + (b.h - ha) * t; if (h >= 360) h -= 360;
    return { h: h, s: a.s + (b.s - a.s) * t, l: a.l + (b.l - a.l) * t };
  }
  function hslCss(c, a) {
    var h = Math.round(c.h * 10) / 10, s = Math.round(c.s * 10) / 10, l = Math.round(c.l * 10) / 10;
    return a == null ? "hsl(" + h + ", " + s + "%, " + l + "%)" : "hsla(" + h + ", " + s + "%, " + l + "%, " + a + ")";
  }
  function spectrumColor(step) { return hslCss(specAt(step), null); }
  function spectrumTint(step, a) { return hslCss(specAt(step), a); }
  function spectrumText(step) { var c = specAt(step); return hslCss({ h: c.h, s: c.s, l: 84 }, null); }
  function spectrumGradient() {
    var stops = [];
    for (var i = -10; i <= 10; i++) stops.push(spectrumColor(i) + " " + (Math.round((i + 10) / 20 * 1000) / 10) + "%");
    return "linear-gradient(to right, " + stops.join(", ") + ")";
  }
  function gaugeHTML(step, extraCls) {
    var abs = Math.min(10, Math.abs(step));
    var L = "", R = "", i;
    for (i = 10; i >= 1; i--) L += '<i' + (step < 0 && i <= abs ? ' class="on" style="background:' + spectrumColor(-i) + '"' : '') + '></i>';
    for (i = 1; i <= 10; i++) R += '<i' + (step > 0 && i <= abs ? ' class="on" style="background:' + spectrumColor(i) + '"' : '') + '></i>';
    return '<div class="g20 ' + (extraCls || "") + '"><span class="gs l">' + L + '</span><span class="c0"></span><span class="gs r">' + R + '</span></div>';
  }
  function badgeHTML(step, nullish) {
    if (nullish) return '<span class="gb z-na">—</span>';
    var st = ' style="color:' + spectrumText(step) + ';background:' + spectrumTint(step, 0.26) + ';border-color:' + spectrumTint(step, 0.58) + '"';
    if (step > 0) return '<span class="gb"' + st + '>▲ +' + step + '</span>';
    if (step < 0) return '<span class="gb"' + st + '>▼ ' + step + '</span>';
    return '<span class="gb"' + st + '>● 0</span>';
  }
  function cmapLegend() {
    return '<span class="cmap-legend"' + helpAttr("spectrum") + ' aria-label="색상환 스펙트럼: 회색(-10)에서 녹색을 거쳐 0 주황(최근접), 빨강을 거쳐 보라(+10)">' +
      '<i class="sgrad" style="background:' + spectrumGradient() + '"></i>' +
      '<span class="sg-txt">회색(-10) ← 녹색 ← 0 주황(최근접) → 빨강 → 보라(+10)</span></span>';
  }
  function dirHTML(code, longTxt) {
    if (code === "a") return '<span class="gd a">→0' + (longTxt ? " 접근" : "") + '</span>';
    if (code === "f") return '<span class="gd f">↔' + (longTxt ? " 이격" : "") + '</span>';
    return '<span class="gd s">' + (longTxt ? "· 유지" : "·") + '</span>';
  }

  function maGauge(r, i) {
    var pct = r.m ? r.m[i] : null;
    if (pct == null) return { step: 0, nullish: true, dir: "s", pct: null };
    return { step: clamp10(jint(pct)), nullish: false, dir: (r.md || "ssss")[i] || "s", pct: pct };
  }
  function stOf(r, k) { return k === "ad" ? r.ad[3] : r[k][2]; }
  function indGauge(r, i) {
    return { step: clamp10(r.ig ? r.ig[i] : 0), state: stOf(r, IND[i].k), dir: (r.id || "ssss")[i] || "s" };
  }

  /* ───────── 📌 상단 고정 ETF 바로가기 바 ─────────
     탭하면 필터와 상관없이 그 ETF 상세 모달(60일 미니 캔들 + 150·300선 + 💎 모아 최종 의견 요청)을 연다. */
  function renderPinBar() {
    var el = $("pinBar"); if (!el) return;
    var byT = {};
    (S.stocks || []).forEach(function (r) { if (r.asset === "etf") byT[r.t] = r; });
    var html = '<span class="pin-lb">📌 지수·대표 ETF</span>';
    PIN_ETFS.forEach(function (t) {
      var r = byT[t];
      if (!r) {
        html += '<button class="pin-etf na" type="button" data-pin="' + t + '" disabled><b>' + t + '</b><span class="pe-ch fl">…</span></button>';
        return;
      }
      var chCls = r.ch > 0 ? "up" : r.ch < 0 ? "dn" : "fl";
      var b = beatCount(r);
      var tip = r.n + " · " + r.s + " — 4박자 " + b + "/4 (직전 " + r.im + " · 돌파 " + r.cr + ") · 탭하면 상세(미니 캔들·게이지·💎 모아 의견)";
      html += '<button class="pin-etf" type="button" data-pin="' + esc(t) + '" title="' + esc(tip) + '">' +
        '<i class="pe-dot b' + b + '" aria-hidden="true"></i><b>' + esc(t) + '</b>' +
        '<span class="pe-ch ' + chCls + '">' + fmtChg(r.ch) + '</span></button>';
    });
    el.innerHTML = html;
  }

  /* ───────── 상단 ───────── */
  function renderMeta() {
    var m = S.meta || {};
    var c = m.counts || {};
    var pills = [];
    pills.push('<span class="pill" title="기준일 ' + esc(m.data_date || "—") + ' · ' + (m.intraday ? "미국장 장중 최신 일봉 포함" : "미국장 종가") + '">기준 <b>' + esc((m.data_date || "—").slice(2)) + '</b> ' + (m.intraday ? '장중' : '종가') + '</span>');
    pills.push('<span class="pill" title="갱신 ' + esc(m.updated_at_kst || "—") + '">갱신 <b>' + esc((m.updated_at_kst || "—").slice(11)) + '</b></span>');
    pills.push('<span class="pill">스캔 <b>' + (m.scanned || 0) + '</b>/' + (m.universe || 0) + (m.errors ? ' · 오류 <b class="err-n">' + m.errors + '</b>' : ' · 오류 0') + '</span>');
    pills.push('<span class="pill gold">⚡직전 <b>' + (c.imminent || 0) + '</b></span>');
    pills.push('<span class="pill">▲돌파 <b>' + (c.crossed || 0) + '</b></span>');
    pills.push('<span class="pill">🔥만점 <b>' + (c.perfect4 || 0) + '</b></span>');
    pills.push('<span class="pill">근접 <b>' + (c.near || 0) + '</b></span>');
    if (S.stocks && S.stocks.length) {
      var mn = 0;
      for (var mi = 0; mi < S.stocks.length; mi++) {
        var mr = S.stocks[mi];
        if (masterOK(mr) && !(S.exclHeld && (mr.h === 1 || S.held[mr.t]))) mn++;
      }
      pills.push('<span class="pill' + (S.master ? ' gold' : '') + '" title="🛡️ 거장 엄선 = 비과열(RSI<70·Sto %K<80) + ADX≥15 (v14: Stage 2 요건 제외)">🛡️ 거장 엄선 <b>' + mn + '</b></span>');
    }
    $("metaPills").innerHTML = pills.join("");
  }

  function activeInnerCount() {
    var n = 0, k;
    if (S.near) n++;
    if (S.side) n++;
    for (k in S.ex) { if (S.ex[k]) n++; }
    return n;
  }
  function exChipHTML(k) {
    var x = EX_FILTERS.filter(function (f) { return f.k === k; })[0];
    if (!x) return "";
    return '<button class="chip ex' + (S.ex[k] ? " on" : "") + (x.v6 ? " v6" : "") + '" data-ex="' + k + '"' + helpAttr("ex:" + k) + '>' + x.lb + '</button>';
  }
  function renderTabs() {
    $("tabs").innerHTML = TABS.map(function (t) {
      return '<button class="chip tab' + (S.tab === t.id ? " on" : "") + '" data-tab="' + t.id + '"' + helpAttr("tab:" + t.id) + '>' + t.lb + '</button>';
    }).join("");

    /* 자산 구분 세그먼트 + ⚙️ 세부 필터 토글 (한 줄, flex-wrap) */
    var inn = activeInnerCount();
    var fb = '<span class="asset-wrap" role="group" aria-label="자산 구분"' + helpAttr("asset") + '>' +
      '<span class="seg-lb">자산</span>' +
      '<span class="chip-seg">' +
      '<button class="chip seg' + (S.assetMode === "all" ? " on" : "") + '" data-f="asset:all" aria-pressed="' + (S.assetMode === "all" ? "true" : "false") + '">전체</button>' +
      '<button class="chip seg' + (S.assetMode === "stock" ? " on" : "") + '" data-f="asset:stock" aria-pressed="' + (S.assetMode === "stock" ? "true" : "false") + '">주식만</button>' +
      '<button class="chip seg' + (S.assetMode === "etf" ? " on" : "") + '" data-f="asset:etf" aria-pressed="' + (S.assetMode === "etf" ? "true" : "false") + '">ETF</button>' +
      '</span></span>';
    fb += '<button class="chip drawer-toggle' + (S.drawer ? " open" : "") + (inn ? " has-on" : "") + '" id="drawerToggle" type="button" aria-expanded="' + (S.drawer ? "true" : "false") + '"' + helpAttr("drawer") + '>' +
      '⚙️ 세부 필터' + (inn ? ' <b class="dt-n">(' + inn + ')</b>' : '') + ' <span class="dt-arrow">' + (S.drawer ? "▾" : "▸") + '</span></button>';
    $("filterBar").innerHTML = fb;

    /* ⚙️ 세부 필터 서랍 — 작은 한국어 묶음 라벨로 정리 (기본 접힘) */
    var dr = '';
    dr += '<div class="fd-grp"><div class="fd-lb">이평선 근접</div><div class="chips fd-chips">' +
      '<button class="chip' + (S.near ? " on" : "") + '" data-f="near"' + helpAttr("f:near") + '>150·300 근접(±5%)</button>' +
      '<button class="chip up' + (S.side === "up" ? " on" : "") + '" data-f="up"' + helpAttr("f:up") + '>▲ 지지</button>' +
      '<button class="chip dn' + (S.side === "dn" ? " on" : "") + '" data-f="dn"' + helpAttr("f:dn") + '>▼ 저항</button>' +
      '</div></div>';
    dr += '<div class="fd-grp"><div class="fd-lb">차티스트 5종</div><div class="chips fd-chips">' +
      ["s2", "rvol", "vcp", "cool", "wk"].map(exChipHTML).join("") +
      '</div></div>';
    dr += '<div class="fd-grp"><div class="fd-lb">추가 기법 4종 <i>표시만</i></div><div class="chips fd-chips">' +
      ["bb", "div", "obv", "pat"].map(exChipHTML).join("") +
      '</div></div>';
    $("filterDrawer").innerHTML = dr;
    $("filterDrawer").hidden = !S.drawer;
  }

  /* ───────── 🎯 v9 시황 자동 프리셋 ─────────
     규칙(서버 scripts/regime.py 와 동일):
       crash    = crash_score ≥ 60 OR shadow_score ≥ 65 OR vix ≥ 28 OR spy_ma150_pct ≤ −5 OR liquidity_score < 30
       bull     = NOT crash AND crash < 35 AND shadow < 50 AND vix < 18 AND liquidity ≥ 45 AND spy_ma150_pct ≥ 0
       pullback = 그 외 */
  function classifyRegime(m) {
    if (!m) return null;
    function fin(v) { return typeof v === "number" && isFinite(v); }
    var cs = m.crash_score, sh = m.shadow_score, vx = m.vix, spy = m.spy_ma150_pct, liq = m.liquidity_score;
    if ((fin(cs) && cs >= 60) || (fin(sh) && sh >= 65) || (fin(vx) && vx >= 28) || (fin(spy) && spy <= -5) || (fin(liq) && liq < 30)) return "crash";
    if (fin(cs) && cs < 35 && fin(sh) && sh < 50 && fin(vx) && vx < 18 && fin(liq) && liq >= 45 && fin(spy) && spy >= 0) return "bull";
    return "pullback";
  }
  function macroNow() {
    var base = S.regime || {}, live = S.regimeLive || {}, m = {}, k;
    for (k in base) m[k] = base[k];
    for (k in live) { if (live[k] != null) m[k] = live[k]; }
    return m;
  }
  function currentRegimeKey() {
    var m = macroNow();
    if (m.crash_score == null && m.liquidity_score == null && m.vix == null && m.shadow_score == null) return null;
    return classifyRegime(m);
  }
  function rfmt(v, nd) {
    if (v == null || !isFinite(Number(v))) return "—";
    return Number(v).toFixed(nd).replace("-", "−");
  }
  function regimeStatusHTML() {
    var m = macroNow();
    var key = currentRegimeKey();
    if (!key) {
      return '<div class="rg-status na"' + helpAttr("regimeStatus") + '>오늘 시황: 거시 데이터를 불러오는 중…</div>';
    }
    var parts = [];
    parts.push("유동성 " + esc(m.liquidity_regime || "—") + "(" + rfmt(m.liquidity_score, 1) + ")");
    parts.push("크래시 " + rfmt(m.crash_score, 0));
    parts.push("Shadow v2 " + esc(m.shadow_label || "—") + "(" + rfmt(m.shadow_score, 1) + ")");
    parts.push("VIX " + rfmt(m.vix, 2));
    parts.push("SPY150 " + rfmt(m.spy_ma150_pct, 2) + "%");
    var h = '<div class="rg-status"' + helpAttr("regimeStatus") + ' title="' + esc(((S.regime && S.regime.as_of) || "") + (S.regimeLive && S.regimeLive.live_at ? " · 유동성 실시간 " + S.regimeLive.live_at : "")) + '"><span class="rg-st-t">오늘 시황:</span> ' + parts.join(" · ") +
      ' <span class="rg-rec">→ 추천: <b>' + REGIME_LABEL[key] + '</b></span></div>';
    return h;
  }
  function renderRegimeBar() {
    var el = $("regimeBar"); if (!el) return;
    var key = currentRegimeKey();
    var recLb = key ? REGIME_LABEL[key] : null;
    var autoOn = S.preset === "auto";
    var h = '<div class="rg-top">' +
      '<span class="rg-title"' + helpAttr("regimeBar") + '>🎯 시황 프리셋</span>' +
      '<button type="button" class="rg-btn auto' + (autoOn ? " on" : "") + '" data-preset="auto"' + helpAttr(REGIME_HELP.auto) + '>' +
        '<span class="rg-at">🤖 지금 장세 자동</span>' +
        (recLb ? '<span class="rg-badge">' + (autoOn ? '적용 중 · ' : '추천 ') + recLb + '</span>'
               : '<span class="rg-badge na">불러오는 중</span>') +
      '</button>' +
      '</div>' +
      '<div class="rg-pills">' +
        ['bull', 'pullback', 'crash'].map(function (k) {
          return '<button type="button" class="rg-btn' + (S.preset === k ? " on" : "") + '" data-preset="' + k + '"' + helpAttr(REGIME_HELP[k]) + '>' + PRESET_DEFS[k].lb + '</button>';
        }).join("") +
      '</div>' +
      regimeStatusHTML();
    el.innerHTML = h;
  }
  function syncSwitchDom() {
    var th = $("toggleHeld");
    if (th) { th.checked = S.exclHeld; var sw = th.closest(".switch"); if (sw) sw.classList.toggle("on", S.exclHeld); }
    var tm = $("toggleMaster");
    if (tm) { tm.checked = S.master; var sw2 = tm.closest(".switch"); if (sw2) sw2.classList.toggle("on", S.master); }
  }
  function applyPreset(id) {
    var key = id === "auto" ? currentRegimeKey() : id;
    if (!key || !PRESET_DEFS[key]) { toast("시황 데이터를 아직 불러오지 못했습니다"); return; }
    var p = PRESET_DEFS[key], i;
    /* v11: S.exclHeld 는 프리셋이 덮어쓰지 않는다(사용자 토글 유지) */
    S.master = p.master; S.tab = p.tab; S.assetMode = p.assetMode; saveAssetMode();
    S.prevTab = null; S.etfAutoTab = false;
    S.near = p.near; S.side = p.side;
    for (i = 0; i < PRESET_EX_KEYS.length; i++) { var k = PRESET_EX_KEYS[i]; S.ex[k] = !!p.ex[k]; }
    S.preset = id;
    syncSwitchDom();
    renderTabs(); render();
    var nm = key === "bull" ? "📈 상승장" : key === "pullback" ? "📉 조정·눌림목" : "🚨 공포·급락";
    toast((id === "auto" ? "🤖 지금 장세 자동 → " : "") + nm + " 프리셋 적용");
  }
  function refreshRegimeLive() {
    if (MINI || typeof fetch !== "function") return;
    if (refreshRegimeLive._busy) return;
    refreshRegimeLive._busy = true;
    function getJ(u, ms) {
      return new Promise(function (res, rej) {
        var done = false;
        var t = setTimeout(function () { if (!done) { done = true; rej(new Error("timeout")); } }, ms);
        fetch(u, { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error("http"); return r.json(); })
          .then(function (j) { if (!done) { done = true; clearTimeout(t); res(j); } })
          .catch(function (e) { if (!done) { done = true; clearTimeout(t); rej(e); } });
      });
    }
    // 가벼운 유동성 JSON(약 27KB gz)은 매번 새로 읽고, 무거운 크래시 JSON(약 222KB gz)은
    // data.json 의 regime 이 6시간 넘게 묵었을 때만 읽는다(모바일 데이터 절약).
    getJ(LIQ_URL, 6000).then(function (liq) {
      var ov = (liq && liq.overall) || {};
      if (ov.score != null) {
        S.regimeLive = S.regimeLive || {};
        S.regimeLive.liquidity_score = Number(ov.score);
        if (ov.label) S.regimeLive.liquidity_regime = ov.label;
        S.regimeLive.live_at = kstNow();
        renderRegimeBar();
      }
    }).catch(function () {}).then(function () {
      var ts = Date.parse(String((S.regime && S.regime.as_of) || "").replace(" ", "T").replace(" KST", "+09:00"));
      if (!isFinite(ts) || (Date.now() - ts) <= 6 * 3600 * 1000) return null;
      return getJ(CRASH_URL, 9000).then(function (cd) {
        var sv = (cd && cd.shadowV2) || {};
        S.regimeLive = S.regimeLive || {};
        if (sv.score != null) { S.regimeLive.shadow_score = Number(sv.score); if (sv.zone) S.regimeLive.shadow_label = sv.zone; }
        try {
          var obs = (cd.data && cd.data.VIXCLS && cd.data.VIXCLS.observations) || [], best = null;
          for (var i = 0; i < obs.length; i++) { if (obs[i] && obs[i][1] != null && (!best || String(obs[i][0]) > String(best[0]))) best = obs[i]; }
          if (best) S.regimeLive.vix = Number(best[1]);
        } catch (e) { /* ignore */ }
        renderRegimeBar();
      }).catch(function () {});
    }).then(function () { refreshRegimeLive._busy = false; });
  }

  /* ───────── 필터/정렬 ───────── */
  function beatCount(r) { return (r.im || 0) + (r.cr || 0); }
  function nearCount(r) { var n = 0, i; for (i = 0; i < 4; i++) { if (r.m && r.m[i] != null && Math.abs(r.m[i]) <= 5) n++; } return n; }
  function sideCounts(r) { var up = 0, dn = 0, i; for (i = 0; i < 4; i++) { if (r.m && r.m[i] != null) { if (r.m[i] >= 0) up++; else dn++; } } return [up, dn]; }

  function filtered() {
    var q = S.q.trim().toUpperCase();
    var out = S.stocks.filter(function (r) {
      var isEtf = r.asset === "etf";
      if (S.assetMode === "etf") { if (!isEtf) return false; }
      else if (S.assetMode === "stock") { if (isEtf) return false; }
      if (S.assetMode !== "etf") {
        // ETF만 모드에서는 거장 엄선·보유 제외를 풀어 지수 ETF(SPY·QQQ 등)까지 그대로 보여 준다
        if (S.exclHeld && (r.h === 1 || S.held[r.t])) return false;
        if (S.master && !masterOK(r)) return false;
      }
      if (S.tab === "imminent" && beatCount(r) === 0) return false;
      if (S.tab === "crossed" && !(r.cr > 0)) return false;
      if (S.tab === "perfect" && beatCount(r) !== 4) return false;
      if (S.near && nearCount(r) === 0) return false;
      if (S.side) { var sc = sideCounts(r); if (S.side === "up" && !sc[0]) return false; if (S.side === "dn" && !sc[1]) return false; }
      if (S.ex.s2 && r.stage !== 2) return false;
      if (S.ex.rvol && !(r.rvol != null && r.rvol >= 1.5)) return false;
      if (S.ex.vcp && r.vcp !== 1) return false;
      if (S.ex.cool && r.overheat === 1) return false;
      if (S.ex.wk && !(r.wk_bull != null && r.wk_bull >= 3)) return false;
      if (S.ex.bb && r.bb_squeeze !== 1) return false;
      if (S.ex.div && r.bull_div !== 1) return false;
      if (S.ex.obv && r.obv_acc !== 1) return false;
      if (S.ex.pat && !r.chart_pat) return false;
      if (q && r.t.indexOf(q) !== 0 && r.n.toUpperCase().indexOf(q) === -1) return false;
      return true;
    });
    return sortList(out);
  }
  function minAbsM(r) {
    var best = null;
    if (r.m) { for (var i = 0; i < 4; i++) { var v = r.m[i]; if (v != null && isFinite(v)) { var a = Math.abs(v); if (best == null || a < best) best = a; } } }
    return best;
  }
  function rrNum(r) { return (r.rr != null && isFinite(r.rr) && Number(r.rr) > 0) ? Number(r.rr) : -1; }
  /* 🏆 v10 정렬 — score: sc↓·beatCount↓·ticker↑(기존 동작 그대로) · rr: R:R↓(누락·0 이하 맨 뒤) · near: 150·300 근접도 |pct| 최소↑(값 없으면 맨 뒤) */
  function sortList(out) {
    var mode = S.sort || "score";
    var arr = out.slice();
    if (mode === "rr") {
      return arr.sort(function (a, b) {
        return (rrNum(b) - rrNum(a)) || (b.sc - a.sc) || a.t.localeCompare(b.t);
      });
    }
    if (mode === "near") {
      return arr.sort(function (a, b) {
        var am = minAbsM(a), bm = minAbsM(b);
        var av = am == null ? Infinity : am, bv = bm == null ? Infinity : bm;
        return (av - bv) || (b.sc - a.sc) || a.t.localeCompare(b.t);
      });
    }
    return arr.sort(function (a, b) { return (b.sc - a.sc) || (beatCount(b) - beatCount(a)) || a.t.localeCompare(b.t); });
  }

  /* ───────── 카드 ───────── */
  function indCell(r, i) {
    var g = indGauge(r, i), d = IND[i];
    var nul = false;
    return '<div class="gcell">' +
      '<div class="g-top"><span class="g-lb">' + d.nm + ' <b class="stc s' + g.state + '">' + STATE_ICO[g.state] + STATE_TXT[g.state] + '</b></span>' +
      badgeHTML(g.step, nul) + dirHTML(g.dir) + '</div>' + gaugeHTML(g.step) + '</div>';
  }
  function maCell(r, i) {
    var g = maGauge(r, i), d = MAS[i];
    var tip = g.nullish ? "이평선 데이터 부족" : (g.pct >= 0 ? "+" : "") + g.pct.toFixed(2) + "% (" + (g.pct >= 0 ? "지지 ▲" : "저항 ▼") + ") · 1칸=1%";
    return '<div class="gcell" title="' + esc(tip) + '">' +
      '<div class="g-top"><span class="g-lb">' + d.lb + '</span>' + badgeHTML(g.step, g.nullish) + dirHTML(g.dir) + '</div>' + gaugeHTML(g.step, g.nullish ? "na" : "") + '</div>';
  }
  /* ───────── 전문가 배지 5종 (Stage · RS · RVOL · VCP · 주봉 · R:R · 경고) ───────── */
  function fmtRR(rr) {
    if (rr == null || !isFinite(rr)) return "—";
    var v = Number(rr);
    return "1:" + (v >= 10 ? v.toFixed(0) : v.toFixed(1));
  }
  /* ───────── 🧪 v6 거장 기법 4종 (BB 스퀴즈 · 상승 다이버전스 · OBV 매집 · W/컵 패턴) ───────── */
  function divLabel(dt) {
    if (dt === "BOTH") return "RSI(14)+MACD(12,26)";
    if (dt === "RSI") return "RSI(14)";
    if (dt === "MACD") return "MACD(12,26)";
    return "RSI·MACD";
  }
  function divShort(dt) {
    if (dt === "BOTH") return "다이버 RSI+MACD";
    if (dt === "MACD") return "다이버 MACD";
    return "다이버 RSI";
  }
  function v6Promoted() { return (S.meta && S.meta.v6_promotion && S.meta.v6_promotion.promoted) || []; }
  function v6On(r, k) {
    if (k === "bb_squeeze") return r.bb_squeeze === 1;
    if (k === "bull_div") return r.bull_div === 1;
    if (k === "obv_acc") return r.obv_acc === 1;
    return !!r.chart_pat;
  }
  function v6Val(r, k) {
    if (k === "bb_squeeze") return r.bb_pctile != null ? ("폭 백분위 " + r.bb_pctile + "% (15 이하 = 스퀴즈)") : "폭 백분위 —";
    if (k === "bull_div") return r.bull_div === 1 ? ("감지 · " + divLabel(r.div_type)) : "없음";
    if (k === "obv_acc") return (r.obv_trend != null ? ("기울기 " + (r.obv_trend >= 0 ? "+" : "") + r.obv_trend + " 배/일") : "기울기 —") + (r.obv_pos != null ? (" · 20일 위치 " + Math.round(r.obv_pos) + "%") : "");
    if (r.chart_pat === "W") return "W 이중바닥";
    if (r.chart_pat === "CUP") return "컵앤핸들";
    return "없음";
  }
  function v6BoxHTML(r) {
    var prom = v6Promoted();
    var h = '<div class="v6-box"><div class="v6-grid">';
    V6_DEFS.forEach(function (d) {
      var on = v6On(r, d.k), isProm = prom.indexOf(d.k) !== -1;
      h += '<div class="v6i' + (on ? ' on' : '') + '">' +
        '<div class="v6-top"><span class="v6-nm">' + d.lb + '</span>' +
        '<span class="v6-st' + (on ? ' on' : '') + '">' + (on ? '감지' : '없음') + '</span>' +
        (isProm ? '<span class="v6-pr" title="백테스트 승격 — 종합 점수 가점">승격</span>' : '<span class="v6-info">표시만</span>') +
        '</div>' +
        '<div class="v6-val">' + esc(v6Val(r, d.k)) + '</div>' +
        '<div class="v6-sub">' + esc(d.sub) + '</div>' +
        '</div>';
    });
    h += '</div>';
    var pr = (S.meta && S.meta.v6_promotion) || {};
    h += '<div class="v6-note">백테스트 승격 규칙: ' + esc(pr.rule || '20일 승률 우위 ≥ +1.0%p & n ≥ 200') + ' → ' +
      (prom.length ? ('승격 ' + prom.map(function (x) { var d = V6_DEFS.filter(function (y) { return y.k === x; })[0]; return d ? d.lb : x; }).join(' · ') + ' (감지 시 종합 점수 +' + (pr.bonus_pts || 2) + '점)') : '승격 신호 없음 — 4종 모두 정보 표시만') + '</div>';
    h += '</div>';
    return h;
  }
  function expertBadges(r) {
    var out = [];
    if (r.asset === "etf") out.push('<span class="xb etf" title="ETF — ' + esc(r.s) + ' · ' + esc(r.etf_grp === "index" ? "지수" : r.etf_grp === "sector" ? "섹터" : "매크로/테마") + ' · 4박자 크로스·150·300선·캔들 동일 계산">ETF</span>');
    if (r.stage) out.push('<span class="xb stg' + r.stage + '" title="Weinstein Stage ' + r.stage + ' · ' + esc(STAGES[r.stage].lb) + '">S' + r.stage + '</span>');
    if (r.rs_pct != null) out.push('<span class="xb' + (r.rs_pct >= 70 ? " hot" : " dim") + '" title="상대강도 RS 백분위 (12개월 수익률, 1~99)">RS ' + r.rs_pct + '</span>');
    if (r.rvol != null) out.push('<span class="xb' + (r.rvol >= 1.5 ? " vol" : (r.rvol < 1 ? " dim" : "")) + '" title="RVOL = 거래량 ÷ 직전 20거래일 평균' + (S.meta && S.meta.intraday ? " (장중 부분 거래량)" : "") + '">RVOL ' + Number(r.rvol).toFixed(1) + 'x</span>');
    if (r.vcp === 1) out.push('<span class="xb vcp" title="VCP 압축 — 최근 10일 변동폭 < 직전 30일×0.50 · 10일 폭 < 8% · 거래량 15% 이상 감소">VCP</span>');
    if (r.wk_bull != null) out.push('<span class="xb' + (r.wk_bull >= 3 ? " wk" : (r.wk_bull <= 1 ? " dim" : "")) + '" title="주봉(W-FRI) 4박자 중 강세 개수 (3~4 = 큰 파도 상승)">주봉 ' + r.wk_bull + '/4</span>');
    if (r.rr != null) out.push('<span class="xb' + (r.rr >= 2 ? " rr" : "") + '"' + helpAttr("rr") + ' title="손익비 R:R = (목표−현재) ÷ (현재−손절)">R:R ' + fmtRR(r.rr) + '</span>');
    if (r.bb_squeeze === 1) out.push('<span class="xb v6bb" title="v6 BB 스퀴즈 (John Carter) — 20일 볼린저 밴드 폭이 직전 120거래일의 ' + (r.bb_pctile != null ? r.bb_pctile + '%분위' : '15분위 이하') + ' — 변동성 수축, 확대 준비">BB 스퀴즈' + (r.bb_pctile != null ? ' ' + Math.round(r.bb_pctile) + '%' : '') + '</span>');
    if (r.bull_div === 1) out.push('<span class="xb v6div" title="v6 상승 다이버전스 — 확정 피벗 저점 비교: 가격은 더 낮은(또는 +0.5% 이내) 저점인데 ' + esc(divLabel(r.div_type)) + '는 더 높은 저점">' + esc(divShort(r.div_type)) + '</span>');
    if (r.obv_acc === 1) out.push('<span class="xb v6obv" title="v6 OBV 매집 — OBV 20일 기울기 ' + (r.obv_trend != null ? (r.obv_trend >= 0 ? '+' : '') + r.obv_trend : '—') + ' 배/일 · 20일 위치 ' + (r.obv_pos != null ? Math.round(r.obv_pos) + '%' : '—') + ' — 기관 매집 신호">OBV 매집</span>');
    if (r.chart_pat) out.push('<span class="xb v6pat" title="v6 ' + (r.chart_pat === 'W' ? 'W 이중바닥 — 확정 피벗 저점 2개(간격 15~60봉, ±3.5%) · 넥라인 고점 ≥ 저점×1.05 · 종가 넥라인 −3%..+4%' : '컵앤핸들 프록시 — 원형 바닥 30~120봉 · 좌우 림 ±5% · 깊이 10~38% · 손잡이 5~20봉 되돌림 ≤12%') + '">' + (r.chart_pat === 'W' ? 'W 바닥' : '컵앤핸들') + '</span>');
    if (r.v6_pts != null && r.v6_pts > 0) out.push('<span class="xb v6pt" title="백테스트 검증 승격 신호 통과 — 종합 점수 가산">🧪 v6 +' + r.v6_pts + '</span>');
    if (r.overheat === 1) out.push('<span class="xb warn" title="Sto %K ≥ 80 또는 RSI ≥ 70 — 추격 매수 주의">⚠️ 과열</span>');
    if (r.ad && r.ad[0] != null && r.ad[0] < 15) out.push('<span class="xb warn" title="ADX ' + r.ad[0] + ' < 15 — 추세 없는 횡보">⚠️ 횡보(ADX<15)</span>');
    if (r.earn_days != null && r.earn_days <= 7) out.push('<span class="xb warn" title="다음 실적까지 ' + r.earn_days + '일 — 실적 발표 전 변동성 주의">⚠️ 실적 D-' + r.earn_days + '</span>');
    return out.join("");
  }
  function expertStripHTML(r) {
    return '<div class="x-row"' + helpAttr("cardBadges") + '>' + expertBadges(r) + '<span class="xb cta"' + helpAttr("cta") + ' title="탭하면 상세와 💎 모아 최종 의견 요청 버튼이 열립니다">💎 모아 최종 의견 →</span></div>';
  }

  /* ───────── 🏝️ v12: 0단계 자리 확인 + MACD 히스토그램 반전(↗반전) 힌트 ───────── */
  function zeroSpot(r) {
    if (!r || !r.m) return null;
    var best = null;
    for (var i = 0; i < 4; i++) {
      var v = r.m[i];
      if (v == null || !isFinite(v)) continue;
      if (best == null || Math.abs(v) < Math.abs(best.v)) best = { i: i, v: Number(v) };
    }
    if (!best) return null;
    best.lb = MAS[best.i].lb;
    best.up = best.v >= 0;
    return best;
  }
  /* 0 자리 줄 — 150·300 일·주선 중 가장 가까운 이격 + ▲지지/▼저항 + 실적 D-Day(있으면) */
  function zeroRowHTML(r, modal) {
    var z = zeroSpot(r);
    if (!z) return "";
    var pctTxt = (z.v >= 0 ? "+" : "") + z.v.toFixed(2) + "%";
    var tip = "0단계 자리 확인 — 150·300 일·주선 중 가장 가까운 " + z.lb + " " + pctTxt + " (" + (z.up ? "지지 ▲" : "저항 ▼") + ")";
    var h = '<div class="zero-row' + (modal ? " zero-modal" : "") + '"' + helpAttr("zeroStep") + ' title="' + esc(tip) + '">' +
      '<span class="z-tag">0 자리</span>' +
      '<span class="z-item z-ma ' + (z.up ? "sup" : "res") + '">' + z.lb + ' <b>' + pctTxt + '</b> ' + (z.up ? "▲지지" : "▼저항") + '</span>';
    if (r.earn_days != null && isFinite(r.earn_days)) {
      h += '<span class="z-item z-earn' + (r.earn_days <= 7 ? " warn" : "") + '" title="다음 실적까지 ' + r.earn_days + '일 — 실적 발표 전 변동성 주의">실적 D-' + r.earn_days + '</span>';
    }
    h += '</div>';
    return h;
  }
  /* MACD 히스토그램 = MACD − Signal.
     - 카드: data.json 의 mc(반올림)·id(전봉 대비 방향 코드)로 "음수 & 0 쪽 접근(상승)" 판정.
     - 모달: data/detail/<T>.json 의 macd·msig 시계열로 hist[-2] → hist[-1] 을 정확히 계산·비교. */
  function macdRevSummary(r) {
    if (!r || !r.mc) return null;
    var h = Number(r.mc[0]) - Number(r.mc[1]);
    var dir = String(r.id || "ssss").charAt(3);
    if (!isFinite(h)) return null;
    if (h < 0 && dir === "a") return { hist: h, prev: null, approx: true };
    return null;
  }
  function macdRevDetail(det) {
    if (!det || !det.macd || !det.msig) return null;
    var n = Math.min(det.macd.length, det.msig.length);
    var cur = null, prev = null;
    for (var i = n - 1; i >= 0; i--) {
      var a = det.macd[i], b = det.msig[i];
      if (a == null || b == null || !isFinite(a) || !isFinite(b)) continue;
      if (cur == null) cur = a - b;
      else { prev = a - b; break; }
    }
    if (cur == null || prev == null) return null;
    if (cur < 0 && cur > prev) return { hist: cur, prev: prev, approx: false };
    return null;
  }
  function macdRevTip(rev) {
    if (!rev) return "";
    if (rev.approx) return "MACD 히스토그램 반전 힌트 — 음수(" + rev.hist.toFixed(2) + ")에서 0 쪽으로 줄어들며 위로 고개를 듦 (요약값 기준 · 상세 창에서 전일값 확인)";
    return "MACD 히스토그램 반전 힌트 — 음수에서 줄어들며 위로 고개를 듦 (" + rev.prev.toFixed(3) + " → " + rev.hist.toFixed(3) + ")";
  }
  function revCueHTML(rev, big) {
    if (!rev) return "";
    var h = '<span class="rev-cue' + (big ? " big" : "") + '"' + helpAttr("macdRev") + ' title="' + esc(macdRevTip(rev)) + '">↗반전</span>';
    if (big) {
      h += '<span class="rev-hist">' + (rev.approx ? ("히스토그램 " + rev.hist.toFixed(3) + " · 0 쪽 접근") : ("히스토그램 " + rev.prev.toFixed(3) + " → " + rev.hist.toFixed(3))) + '</span>';
    }
    return h;
  }
  function applyModalMacdRev(rev) {
    var slots = document.querySelectorAll("#sheet [data-rev-slot]");
    for (var i = 0; i < slots.length; i++) {
      var el = slots[i];
      var big = el.getAttribute("data-rev-slot") === "big";
      el.innerHTML = revCueHTML(rev, big);
      el.hidden = !rev;
    }
  }

  function cardHTML(r, rank) {
    var chCls = r.ch > 0 ? "up" : r.ch < 0 ? "dn" : "fl";
    var rankNo = (rank != null && rank > 0) ? Math.round(rank) : null;
    var rankHtml = rankNo ? '<span class="rank-no' + (rankNo <= 3 ? " top3" : "") + '"' + helpAttr("rankNo") + ' aria-label="순위 ' + rankNo + '위">#' + rankNo + '</span>' : "";
    var beats = "";
    var rev = macdRevSummary(r);
    for (var i = 0; i < 4; i++) {
      var st = stOf(r, IND[i].k);
      beats += '<span class="beat s' + st + '"><span class="k">' + (i + 1) + '</span>' + IND[i].nm + ' ' + (st === 1 ? "⚡직전" : st === 2 ? "▲돌파" : st === 3 ? "↗상승" : "관망") + (i === 3 && rev ? revCueHTML(rev, false) : "") + '</span>';
    }
    var indHtml = "", maHtml = "";
    for (i = 0; i < 4; i++) { indHtml += indCell(r, i); maHtml += maCell(r, i); }
    return '<button class="card" data-t="' + esc(r.t) + '" data-rank="' + (rankNo || "") + '" aria-label="' + esc((rankNo ? "#" + rankNo + " " : "") + r.t + " " + r.n) + ' 상세 보기 · 💎 모아 최종 의견 요청">' +
      '<div class="c-row1"><div class="c-id">' + rankHtml + '<span class="tk">' + esc(r.t) + '</span><span class="nm">' + esc(r.n) + '</span><span class="sec">' + esc(r.s) + '</span></div>' +
      '<div class="c-px"><span class="price">' + fmtPrice(r.p) + '</span><span class="chg ' + chCls + '">' + fmtChg(r.ch) + '</span></div></div>' +
      zeroRowHTML(r, false) +
      '<div class="c-row2"' + helpAttr("cardBeats") + '>' + beats + '<span class="score">보물 ' + Math.round(r.sc) + '점</span></div>' +
      expertStripHTML(r) +
      '<div class="glabel">4박자 크로스 게이지 <span>0 = 크로스 지점 · − = 시그널 아래</span></div>' +
      '<div class="g-grid"' + helpAttr("beatGauges") + '>' + indHtml + '</div>' +
      '<div class="glabel">150·300 이평선 게이지 <span>0 = 터치 · 1칸=1% · +위 지지 ▲ / −아래 저항 ▼</span></div>' +
      '<div class="g-grid"' + helpAttr("maGauges") + '>' + maHtml + '</div>' +
      '</button>';
  }

  function render() {
    var all = filtered();
    var totalN = all.length;
    var list = S.top5 ? all.slice(0, 5) : all;
    renderMeta();
    renderPinBar();
    renderRegimeBar();
    var heldN = 0;
    if (S.exclHeld) heldN = S.stocks.filter(function (r) { return r.h === 1 || S.held[r.t]; }).length;
    var exN = 0; for (var ek in S.ex) { if (S.ex[ek]) exN++; }
    var notes = [];
    if (S.top5) notes.push("TOP 5");
    if (S.assetMode === "etf") notes.push("ETF · 거장·보유 필터 해제");
    else if (S.assetMode === "stock") notes.push("주식만");
    if (S.exclHeld && S.assetMode !== "etf") notes.push("보유 " + heldN + "종목 제외");
    if (S.master && S.assetMode !== "etf") notes.push("🛡️ 거장 엄선 ON");
    var innN = activeInnerCount();
    if (innN) notes.push("세부 필터 " + innN + "개");
    var sum = S.top5
      ? "표시 <b>" + list.length + "</b> / " + totalN + " 종목"
      : "표시 <b>" + list.length + "</b>종목";
    sum += (notes.length ? " <span class=\"sm-cond\">(" + notes.join(" · ") + ")</span>" : "");
    if (S.partial) sum += " · <span class='loading-inline'>전체 목록 불러오는 중…</span>";
    /* 🏆 v10: 표시 줄 바로 아래 컴팩트 한 줄 — TOP 5만 토글 + 3방향 정렬 */
    var tools = '<div class="list-tools" role="group" aria-label="목록 표시·정렬">' +
      '<button type="button" class="chip top5-btn' + (S.top5 ? " on" : "") + '" data-top5="1" aria-pressed="' + (S.top5 ? "true" : "false") + '"' + helpAttr("top5") + '>🏆 TOP 5만</button>' +
      '<span class="chip-seg sort-seg" role="group" aria-label="정렬"' + helpAttr("sort") + '>' +
        SORTS.map(function (x) {
          return '<button type="button" class="chip seg' + (S.sort === x.k ? " on" : "") + '" data-sort="' + x.k + '" aria-pressed="' + (S.sort === x.k ? "true" : "false") + '">' + x.lb + '</button>';
        }).join("") +
      '</span></div>';
    $("summary").innerHTML = sum + tools + ' <span class="sl-legend"' + helpAttr("spectrum") + '><i style="background:' + spectrumGradient() + '"></i>게이지 1칸=1단계, 가운데 선이 0(만남·크로스 지점)</span> ' + cmapLegend();
    $("list").innerHTML = list.map(function (r, i) { return cardHTML(r, i + 1); }).join("");
    var emptyEl = $("empty");
    if (list.length) {
      emptyEl.hidden = true; emptyEl.innerHTML = "";
    } else {
      emptyEl.hidden = false;
      var ehtml = "";
      if (S.master && S.assetMode !== "etf") {
        ehtml += '<div class="empty-t">🛡️ 거장 엄선 <b>0종목</b> — 지금은 비과열 · ADX≥15를 모두 만족하는 종목이 없습니다.</div>' +
          '<button class="chip ex on" type="button" data-act="master-off">전체 보기 (거장 필터 끄기)</button>';
      } else {
        ehtml += '<div class="empty-t">' + (S.assetMode === "etf" ? "조건에 맞는 ETF가 없습니다. 다른 탭·필터를 눌러 보세요." : (S.tab === "perfect" ? "지금 4박자 만점 종목이 없습니다. 다른 탭을 눌러 보세요." : "조건에 맞는 종목이 없습니다. 필터를 풀어 보세요.")) + '</div>';
      }
      if (S.preset) {
        var acts = [];
        if (S.ex.div) acts.push('<button class="chip ex on" type="button" data-act="div-off">상승 다이버전스 끄기</button>');
        if (S.tab !== "all") acts.push('<button class="chip ex on" type="button" data-act="tab-all">전체 탭으로 보기</button>');
        if (S.exclHeld) acts.push('<button class="chip ex on" type="button" data-act="held-in">보유 종목 포함</button>');
        if (S.ex.cool) acts.push('<button class="chip ex on" type="button" data-act="cool-off">과열 제외 끄기</button>');
        if (acts.length) ehtml += '<div class="empty-acts">' + acts.join("") + '</div>';
      }
      emptyEl.innerHTML = ehtml;
    }
  }

  /* ───────── 📘 v8 화면 설명 모드 · 🔍 검색 토글 ───────── */
  function initHelpAttrs() {
    [
      ["pinBar", "pinBar"], ["swHeld", "held"], ["swMaster", "master"],
      ["refreshBtn", "refresh"], ["searchBtn", "search"], ["searchBar", "search"],
      ["copyBtn", "ctaModal"], ["promptBtn", "ctaModal"]
    ].forEach(function (p) { setHelpAttrs($(p[0]), p[1]); });
  }

  function setSearchOpen(open) {
    var bar = $("searchBar"); if (!bar) return;
    open = !!open;
    bar.hidden = !open;
    var sb = $("searchBtn");
    if (sb) { sb.classList.toggle("on", open); sb.setAttribute("aria-expanded", open ? "true" : "false"); }
    var inp = $("searchInput");
    if (open) {
      if (inp) { try { inp.focus(); } catch (e) { /* ignore */ } }
    } else {
      if (inp && inp.value) { inp.value = ""; S.q = ""; render(); }
      if (inp) { try { inp.blur(); } catch (e2) { /* ignore */ } }
    }
  }

  function hideHelp() {
    $("guideTip").hidden = true;
    if (S.helpSel) { S.helpSel.classList.remove("help-sel"); S.helpSel = null; }
  }

  function setGuide(on) {
    on = !!on;
    if (S.guide === on) return;
    S.guide = on;
    var root = document.documentElement;
    if (on) {
      root.setAttribute("data-guide", "on");
      S.drawerSaved = S.drawer;
      S.drawer = true;            // 설명 모드에서는 ⚙️ 세부 필터를 자동으로 펼쳐 안의 칩까지 누를 수 있게
      renderTabs();
    } else {
      root.removeAttribute("data-guide");
      S.drawer = S.drawerSaved;
      S.drawerSaved = false;
      renderTabs();
    }
    $("guideDim").hidden = !on;
    $("guideBanner").hidden = !on;
    if (!on) {
      hideHelp();
      try { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); } catch (e) { /* ignore */ }
    }
    var hb = $("helpBtn");
    if (hb) {
      hb.classList.toggle("on", on);
      hb.setAttribute("aria-pressed", on ? "true" : "false");
    }
  }

  function showHelp(el) {
    if (!el) return;
    var t = el.getAttribute("data-help-title") || "";
    if (!t) return;
    $("guideTipTitle").textContent = t;
    $("guideTipDesc").textContent = el.getAttribute("data-help-desc") || "";
    var tip = el.getAttribute("data-help-tip") || "";
    var tipEl = $("guideTipTip");
    tipEl.textContent = tip ? "💡 " + tip : "";
    tipEl.hidden = !tip;
    $("guideTip").hidden = false;
    if (S.helpSel && S.helpSel !== el) S.helpSel.classList.remove("help-sel");
    S.helpSel = el;
    el.classList.add("help-sel");
  }

  /* ───────── 데이터 ───────── */
  function setData(d, partial) {
    if (!d) return;
    if (d.meta) S.meta = d.meta;
    if (d.regime) S.regime = d.regime;
    if (Array.isArray(d.stocks)) S.stocks = d.stocks;
    S.partial = !!partial;
    S.held = {};
    ((S.meta && S.meta.held) || []).forEach(function (t) { S.held[t] = 1; });
    renderMeta(); renderTabs(); render();
    try { refreshRegimeLive(); } catch (e) { /* ignore */ }
  }

  function loadAll() {
    if (MINI) {
      // 1) /api/load 슬림(top 24) 이미 window.initialData 로 들어옴 → 곧바로 전체를 페이지 루프로
      var acc = [], meta0 = null, total0 = null;
      function page(from) {
        return fetch("api/all?from=" + from + "&to=" + (from + 400), { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (pg) {
          if (pg.meta) meta0 = pg.meta;
          if (pg.regime) S.regime = pg.regime;
          if (Array.isArray(pg.stocks)) acc = acc.concat(pg.stocks);
          total0 = pg.total != null ? pg.total : acc.length;
          var nextFrom = pg.to != null ? pg.to : (from + (pg.stocks ? pg.stocks.length : 0));
          if (nextFrom > from && nextFrom < total0 && pg.stocks && pg.stocks.length > 0 && from < 10000) return page(nextFrom);
          return null;
        });
      }
      return page(0).then(function () {
        if (meta0) S.meta = meta0;
        if (acc.length) S.stocks = acc;
        S.partial = false;
        S.held = {}; ((S.meta && S.meta.held) || []).forEach(function (t) { S.held[t] = 1; });
        renderMeta(); renderTabs(); render();
      }).catch(function () { S.partial = false; render(); });
    }
    return fetch(FILES.data + "?v=" + Date.now(), { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (d) {
      setData(d, false);
    });
  }

  function fetchDetail(t) {
    if (MINI) return fetch("api/detail?t=" + encodeURIComponent(t), { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error("no detail"); return r.json(); });
    return fetch("data/detail/" + encodeURIComponent(t) + ".json?v=" + Date.now(), { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error("no detail"); return r.json(); });
  }

  /* ───────── SVG 미니차트 ───────── */
  function lineChart(o) {
    // o: {series:[{v:[], c:'#hex', w:1.3}], marks:[{i, d, v, c?}], refs:[{v, dash}], yPad, zero}
    var W = 320, H = o.h || 86, PL = 3, PR = 3, PT = 7, PB = 5;
    var all = [];
    o.series.forEach(function (s) { s.v.forEach(function (x) { if (x != null && isFinite(x)) all.push(x); }); });
    if (!all.length) return "";
    var mn = Math.min.apply(null, all), mx = Math.max.apply(null, all);
    if (o.zero) { mn = Math.min(mn, 0); mx = Math.max(mx, 0); }
    if (mx - mn < 1e-9) { mx += 1; mn -= 1; }
    var pad = (mx - mn) * 0.08; mn -= pad; mx += pad;
    var n = o.series[0].v.length;
    function X(i) { return PL + (W - PL - PR) * (n > 1 ? i / (n - 1) : 0); }
    function Y(v) { return PT + (H - PT - PB) * (1 - (v - mn) / (mx - mn)); }
    var svg = '<svg class="mini-svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(o.aria || "지표 차트") + '">';
    (o.refs || []).forEach(function (r) {
      var y = Y(r.v).toFixed(1);
      svg += '<line x1="' + PL + '" x2="' + (W - PR) + '" y1="' + y + '" y2="' + y + '" stroke="' + (r.c || "#334a6e") + '" stroke-width="1" stroke-dasharray="' + (r.dash || "3 3") + '" opacity="0.75"/>';
      if (r.label) svg += '<text x="' + (PL + 2) + '" y="' + (y - 2.5).toFixed(1) + '" font-size="8" fill="#7b8fae">' + esc(r.label) + '</text>';
    });
    o.series.forEach(function (s) {
      var d = "", pen = false;
      for (var i = 0; i < s.v.length; i++) {
        var v = s.v[i];
        if (v == null || !isFinite(v)) { pen = false; continue; }
        d += (pen ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1) + " ";
        pen = true;
      }
      if (d) svg += '<path d="' + d.trim() + '" fill="none" stroke="' + s.c + '" stroke-width="' + (s.w || 1.35) + '" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>';
    });
    (o.marks || []).forEach(function (m) {
      var v = m.v;
      if (v == null || !isFinite(v)) return;
      var x = X(m.i), y = Y(v), up = m.d > 0;
      var col = up ? "#ff5f70" : "#4aa3ff";
      var ty = up ? Math.max(PT + 1, y - 4) : Math.min(H - PB - 1, y + 4);
      var tri = up
        ? '<path d="M' + x.toFixed(1) + ' ' + (ty - 3).toFixed(1) + ' l3.2 5 h-6.4 z" fill="' + col + '"/>'
        : '<path d="M' + x.toFixed(1) + ' ' + (ty + 3).toFixed(1) + ' l3.2 -5 h-6.4 z" fill="' + col + '"/>';
      svg += tri;
    });
    svg += "</svg>";
    return svg;
  }

  function chartFor(indKey, det) {
    if (indKey === "ad") return {
      s: [{ v: det.pdi, c: "#ff5f70" }, { v: det.mdi, c: "#34d399" }, { v: det.adx, c: "#dbe6f7", w: 1.1 }],
      m: (det.x.adx || []).map(function (x) { return { i: x[0], d: x[1], v: x[1] > 0 ? det.pdi[x[0]] : det.pdi[x[0]] }; }),
      refs: [{ v: 25, label: "25" }, { v: 20 }], aria: "ADX PDI MDI"
    };
    if (indKey === "st") return {
      s: [{ v: det.k, c: "#ff5f70" }, { v: det.kd, c: "#34d399" }],
      m: (det.x.sto || []).map(function (x) { return { i: x[0], d: x[1], v: det.k[x[0]] }; }),
      refs: [{ v: 80, label: "80" }, { v: 20, label: "20" }], aria: "Sto K D"
    };
    if (indKey === "rs") return {
      s: [{ v: det.rsi, c: "#ff5f70" }, { v: det.rsis, c: "#34d399" }],
      m: (det.x.rsi || []).map(function (x) { return { i: x[0], d: x[1], v: det.rsi[x[0]] }; }),
      refs: [{ v: 70, label: "70" }, { v: 30, label: "30" }], aria: "RSI Signal"
    };
    return {
      s: [{ v: det.macd, c: "#ff5f70" }, { v: det.msig, c: "#34d399" }],
      m: (det.x.macd || []).map(function (x) { return { i: x[0], d: x[1], v: det.macd[x[0]] }; }),
      refs: [{ v: 0 }], zero: true, aria: "MACD Signal"
    };
  }

  /* ───────── 🕯️ v7 미니 캔들 (최근 60거래봉 OHLC + 거래량 + 150/300일선) ─────────
     순수 SVG · 외부 라이브러리 0 · det.cb{o,h,l,v} + det.c(종가) + det.ma150/ma300. */
  var CD_UP = "#33a37f", CD_DN = "#d0606d";   // 뮤트 그린(상승) · 뮤트 레드(하락)
  var CD_MA = [
    { k: "ma150", lb: "150일", c: "#c084fc" },
    { k: "ma300", lb: "300일", c: "#60a5fa" }
  ];

  function candleChartHTML(r, det) {
    var cb = det && det.cb;
    if (!cb || !cb.o || !cb.o.length || !cb.h || !cb.l) {
      return '<div class="cd-none">캔들 데이터가 없습니다 — 60거래봉 미만(신규 상장) 종목입니다.</div>';
    }
    var n = cb.o.length;
    var close = (det.c || []).slice(-n);
    var dates = (det.d || []).slice(-n);
    var px = close.length && close[close.length - 1] != null ? close[close.length - 1] : r.p;
    var W = 320, H = 160;
    var PL = 2, PW = 268, PRX = PL + PW;            // 캔들 영역 (오른쪽 50px 는 이평선 값 라벨)
    var PT = 17, PB = 110;                          // 가격 영역
    var VT = 115, VB = 139;                         // 거래량 스트립
    var slot = PW / n;
    var bw = Math.max(1.4, Math.min(3.1, slot * 0.64));
    var i, j;
    var lo = Infinity, hi = -Infinity;
    for (i = 0; i < n; i++) {
      var lv = cb.l[i], hv = cb.h[i];
      if (lv != null && isFinite(lv) && lv < lo) lo = lv;
      if (hv != null && isFinite(hv) && hv > hi) hi = hv;
    }
    if (!isFinite(lo) || !isFinite(hi)) return '<div class="cd-none">캔들 데이터가 없습니다.</div>';
    if (!(hi > lo)) hi = lo + Math.max(Math.abs(lo) * 0.02, 0.02);
    var R = hi - lo;
    var padR = R * 0.05;
    var d0 = lo - padR, d1 = hi + padR;

    // MA150 / MA300 — 현재값이 60일 가격 범위 ±10% 안이면 '근처(선 그리기)', 멀면 '차트 밖(가장자리 표시)'
    var mas = [];
    CD_MA.forEach(function (m) {
      var raw = (det[m.k] || []).slice(-n);
      var arr = [];
      if (raw.length === n) { for (var q = 0; q < n; q++) { var v = raw[q]; arr.push(v != null && isFinite(v) ? v : null); } }
      var last = null;
      for (var q2 = arr.length - 1; q2 >= 0; q2--) { if (arr[q2] != null) { last = arr[q2]; break; } }
      if (last == null) return;
      var near = last >= lo - R * 0.10 && last <= hi + R * 0.10;
      mas.push({ lb: m.lb, c: m.c, arr: arr, last: last, near: near, gap: px ? (px / last - 1) * 100 : null, side: last > hi ? 1 : -1 });
    });
    // 근처인 이평선의 60봉 값도 가격 범위 안(±10%)까지만 y축에 반영 → 캔들이 납작해지지 않게
    mas.forEach(function (m) {
      if (!m.near) return;
      m.arr.forEach(function (v) {
        if (v == null) return;
        if (v < d0) d0 = Math.max(Math.min(d0, v), lo - R * 0.10);
        if (v > d1) d1 = Math.min(Math.max(d1, v), hi + R * 0.10);
      });
    });
    if (!(d1 > d0)) d1 = d0 + 1;

    function X(k) { return PL + slot * (k + 0.5); }
    function Y(v) { return PT + (PB - PT) * (d1 - v) / (d1 - d0); }

    var maxV = 0;
    if (cb.v) { for (i = 0; i < n; i++) { if (cb.v[i] > maxV) maxV = cb.v[i]; } }

    var s = '<svg class="mini-svg cd-svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="최근 ' + n + '거래일 미니 캔들 차트">';
    s += '<defs><clipPath id="cdClip"><rect x="' + PL + '" y="' + PT + '" width="' + PW + '" height="' + (PB - PT) + '"/></clipPath></defs>';

    // 거래량 (아래 스트립, 흐리게)
    if (maxV > 0) {
      for (i = 0; i < n; i++) {
        var vv = cb.v[i] || 0;
        if (vv <= 0) continue;
        var vh = Math.max(1, vv / maxV * (VB - VT));
        var vUp = close[i] >= cb.o[i];
        s += '<rect x="' + (X(i) - bw / 2).toFixed(1) + '" y="' + (VB - vh).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + vh.toFixed(1) + '" fill="' + (vUp ? CD_UP : CD_DN) + '" opacity="0.28"/>';
      }
    }
    s += '<line x1="' + PL + '" x2="' + PRX + '" y1="' + VB + '" y2="' + VB + '" stroke="#1c3357" stroke-width="0.8"/>';

    // 캔들 몸통 + 꼬리
    for (i = 0; i < n; i++) {
      var o = cb.o[i], h = cb.h[i], l = cb.l[i], c = close[i];
      if (o == null || h == null || l == null || c == null) continue;
      var up = c >= o;
      var col = up ? CD_UP : CD_DN;
      var xc = X(i), yh = Y(h), yl = Y(l), yo = Y(o), yc = Y(c);
      s += '<line x1="' + xc.toFixed(1) + '" x2="' + xc.toFixed(1) + '" y1="' + yh.toFixed(1) + '" y2="' + yl.toFixed(1) + '" stroke="' + col + '" stroke-width="1" opacity="0.85"/>';
      var top = Math.min(yo, yc), bh = Math.abs(yc - yo);
      if (bh < 0.9) {
        s += '<rect x="' + (xc - bw / 2).toFixed(1) + '" y="' + (top - 0.45).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="0.9" fill="' + col + '" opacity="0.95"/>';
      } else {
        s += '<rect x="' + (xc - bw / 2).toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" fill="' + col + '" opacity="0.95"/>';
      }
    }

    // 150·300일선 (근처일 때만 선 — 차트 영역 밖은 클리핑)
    mas.forEach(function (m) {
      if (!m.near) return;
      var d = "", pen = false;
      for (j = 0; j < n; j++) {
        var v = m.arr[j];
        if (v == null) { pen = false; continue; }
        d += (pen ? "L" : "M") + X(j).toFixed(1) + " " + Y(v).toFixed(1) + " ";
        pen = true;
      }
      if (d) s += '<path d="' + d.trim() + '" fill="none" stroke="' + m.c + '" stroke-width="1.2" stroke-linejoin="round" stroke-linecap="round" opacity="0.95" clip-path="url(#cdClip)" vector-effect="non-scaling-stroke"/>';
    });

    // 오른쪽 가장자리 현재값 라벨 (150·300선이 가까우면 서로 겹치지 않게 11px 간격)
    var labs = [];
    mas.forEach(function (m) {
      if (!m.near) return;
      var y = Y(m.last);
      if (y < PT + 5) y = PT + 5;
      if (y > PB - 5) y = PB - 5;
      labs.push({ y: y, m: m });
    });
    labs.sort(function (a, b) { return a.y - b.y; });
    for (i = 1; i < labs.length; i++) { if (labs[i].y - labs[i - 1].y < 20) labs[i].y = labs[i - 1].y + 20; }
    if (labs.length) {
      var over = labs[labs.length - 1].y - (PB - 5);
      if (over > 0) labs.forEach(function (L) { L.y -= over; });
      var under = labs[0].y - (PT + 5);
      if (under < 0) labs.forEach(function (L) { L.y -= under; });
    }
    labs.forEach(function (L) {
      var tx = PRX + 4, g = L.m.gap;
      s += '<text x="' + tx + '" y="' + (L.y - 1).toFixed(1) + '" font-size="7.5" font-weight="700" fill="' + L.m.c + '">' + L.m.lb + ' ' + Number(L.m.last).toFixed(2) + '</text>';
      if (g != null && isFinite(g)) s += '<text x="' + tx + '" y="' + (L.y + 8).toFixed(1) + '" font-size="7.5" font-weight="700" fill="' + (g >= 0 ? "#ff9aa5" : "#8dc1ff") + '">' + (g >= 0 ? "+" : "") + g.toFixed(2) + '%</text>';
    });

    // 차트 밖 이평선 — 가장자리 표시 (캔들 범위 밖으로 멀면 선 대신 컴팩트 표시 · 여러 개면 11px 씩 쌓기)
    var edgeTop = 0, edgeBot = 0;
    mas.forEach(function (m) {
      if (m.near) return;
      var txt = (m.side > 0 ? "▲ " : "▼ ") + m.lb + ' ' + Number(m.last).toFixed(2) + (m.gap != null && isFinite(m.gap) ? ' (' + (m.gap >= 0 ? "+" : "") + m.gap.toFixed(2) + '%)' : '') + (m.side > 0 ? ' 차트 위' : ' 차트 아래');
      var ty;
      if (m.side > 0) { ty = PT - 5 + 11 * edgeTop; edgeTop++; }
      else { ty = PB - 3 - 11 * edgeBot; edgeBot++; }
      var tw = txt.length * 4.6 + 6;
      s += '<rect x="' + (PL + 1) + '" y="' + (ty - 8).toFixed(1) + '" width="' + tw.toFixed(1) + '" height="10" rx="3" fill="#0b1d36" stroke="' + m.c + '" stroke-opacity="0.55" stroke-width="0.7"/>';
      s += '<text x="' + (PL + 4) + '" y="' + (ty - 0.5).toFixed(1) + '" font-size="7" font-weight="700" fill="' + m.c + '">' + esc(txt) + '</text>';
    });

    // 날짜 축 (처음 · 가운데 · 마지막)
    if (dates.length === n) {
      s += '<text x="' + PL + '" y="' + (H - 4) + '" font-size="7.5" fill="#7b8fae">' + esc(dates[0]) + '</text>';
      s += '<text x="' + (PL + PW / 2).toFixed(1) + '" y="' + (H - 4) + '" font-size="7.5" fill="#7b8fae" text-anchor="middle">' + esc(dates[Math.floor(n / 2)]) + '</text>';
      s += '<text x="' + PRX + '" y="' + (H - 4) + '" font-size="7.5" fill="#7b8fae" text-anchor="end">' + esc(dates[n - 1]) + '</text>';
    }
    s += '</svg>';

    // HTML 범례 (상승/하락/거래량 + 150·300선 현재값 · 현재가 거리)
    var lg = '<div class="cd-legend">' +
      '<span><i style="background:' + CD_UP + '"></i>상승</span>' +
      '<span><i style="background:' + CD_DN + '"></i>하락</span>' +
      '<span><i style="background:#7b8fae;opacity:.55"></i>거래량</span>';
    mas.forEach(function (m) {
      var g = m.gap;
      lg += '<span class="cd-ma" style="color:' + m.c + '">' + m.lb + ' $' + Number(m.last).toFixed(2) +
        (g != null && isFinite(g) ? ' <b class="' + (g >= 0 ? "up-c" : "dn-c") + '">' + (g >= 0 ? "+" : "") + g.toFixed(2) + '%</b>' : '') +
        (m.near ? '' : '<span class="cd-far">' + (m.side > 0 ? '▲ 차트 위' : '▼ 차트 아래') + '</span>') + '</span>';
    });
    lg += '</div>';

    return '<div class="cd-wrap">' + lg + s + '</div>';
  }

  function renderCandle(r, det) {
    var el = $("candles"); if (!el) return;
    try { el.innerHTML = candleChartHTML(r, det); }
    catch (e) { el.innerHTML = '<div class="cd-none">캔들 차트를 그리지 못했습니다.</div>'; }
  }

  /* ───────── 상세 모달 ───────── */
  function selPayload(r) {
    var beats = [];
    for (var i = 0; i < 4; i++) { var st = stOf(r, IND[i].k); beats.push(IND[i].nm + " " + STATE_TXT[st]); }
    return {
      ticker: r.t, name: r.n, price: r.p,
      beat_count: beatCount(r), beat_summary: beatCount(r) + "/4박자 (" + beats.join(" · ") + ")",
      beats: beats.join(" · "),
      stage: r.stage != null ? r.stage : null,
      stage_label: r.stage ? ("Stage " + r.stage + " · " + STAGES[r.stage].lb) : null,
      tt_score: r.tt_score != null ? r.tt_score : null,
      rs_pct: r.rs_pct != null ? r.rs_pct : null,
      rvol: r.rvol != null ? r.rvol : null,
      vcp: r.vcp != null ? r.vcp : null,
      stop: r.stop != null ? r.stop : null,
      target: r.target != null ? r.target : null,
      rr: r.rr != null ? r.rr : null,
      overheat: r.overheat != null ? r.overheat : null,
      wk_bull: r.wk_bull != null ? r.wk_bull : null,
      earn_days: r.earn_days != null ? r.earn_days : null,
      atr14: r.atr14 != null ? r.atr14 : null,
      pct_52h: r.pct_52h != null ? r.pct_52h : null,
      bb_squeeze: r.bb_squeeze != null ? r.bb_squeeze : null,
      bb_pctile: r.bb_pctile != null ? r.bb_pctile : null,
      bull_div: r.bull_div != null ? r.bull_div : null,
      div_type: r.div_type || "",
      obv_acc: r.obv_acc != null ? r.obv_acc : null,
      obv_trend: r.obv_trend != null ? r.obv_trend : null,
      obv_pos: r.obv_pos != null ? r.obv_pos : null,
      chart_pat: r.chart_pat || "",
      v6_pts: r.v6_pts != null ? r.v6_pts : 0,
      imminent_count: r.im || 0, crossed_count: r.cr || 0,
      ma150d: r.m ? r.m[0] : null, ma300d: r.m ? r.m[1] : null, ma150w: r.m ? r.m[2] : null, ma300w: r.m ? r.m[3] : null,
      selected_at_kst: kstNow()
    };
  }
  function saveSelection(r) {
    if (!r) return;
    try { localStorage.setItem("selected_treasure", JSON.stringify(selPayload(r))); } catch (e) { /* ignore */ }
  }

  function bigIndCell(r, i) {
    var g = indGauge(r, i), d = IND[i], v = r[d.k];
    var vals = d.k === "ad" ? ("ADX " + v[0] + " · PDI " + v[1] + " · MDI " + v[2]) :
      d.k === "st" ? ("%K " + v[0] + " · %D " + v[1]) :
      d.k === "rs" ? ("RSI " + v[0] + " · Sig " + v[1]) : ("MACD " + v[0] + " · Sig " + v[1]);
    return '<div class="ma-big">' +
      '<div class="row"><span class="lb">' + d.nm + ' <b class="stc s' + g.state + '">' + STATE_ICO[g.state] + STATE_TXT[g.state] + '</b></span>' + badgeHTML(g.step) + '</div>' +
      '<div class="val">' + vals + '</div>' +
      gaugeHTML(g.step, "big") +
      '<div class="sd">' + dirHTML(g.dir, true) + ' <span class="sc-note">' + d.scale + '</span></div>' +
      (i === 3 ? '<div class="rev-slot" data-rev-slot="big"' + (macdRevSummary(r) ? '' : ' hidden') + '>' + revCueHTML(macdRevSummary(r), true) + '</div>' : '') +
      '</div>';
  }
  function bigMaCell(r, i) {
    var g = maGauge(r, i), d = MAS[i];
    var val = g.nullish ? "이평선 데이터 없음" : fmtPrice(r.ma && r.ma[i] != null ? r.ma[i] : 0);
    return '<div class="ma-big">' +
      '<div class="row"><span class="lb">' + d.nm + '</span>' + badgeHTML(g.step, g.nullish) + '</div>' +
      '<div class="val">' + val + (g.nullish ? "" : " · " + (g.pct >= 0 ? "+" : "") + g.pct.toFixed(1) + "%") + '</div>' +
      gaugeHTML(g.step, "big") +
      '<div class="sd">' + (g.nullish ? "" : (g.pct >= 0 ? '<span class="sup">▲ 지지</span>' : '<span class="res">▼ 저항</span>')) + ' ' + dirHTML(g.dir, true) + ' <span class="sc-note">1칸=1%</span></div>' +
      '</div>';
  }

  /* ───────── 🛡️ 초보 방어 체크 (손절 · 목표 · 손익비) ───────── */
  function riskBoxHTML(r) {
    var stopPct = (r.stop != null && r.p) ? (r.stop / r.p - 1) * 100 : null;
    var tgtPct = (r.target != null && r.p) ? (r.target / r.p - 1) * 100 : null;
    var h = '<div class="risk-box"><div class="rk-grid">';
    h += '<div class="rk"><span class="rk-lb">권장 손절 <i>1.5 ATR</i></span><span class="rk-v dn-c">' + (r.stop != null ? fmtPrice(r.stop) : "—") + '</span><span class="rk-s">' + (stopPct != null ? (stopPct >= 0 ? "+" : "") + stopPct.toFixed(1) + "%" : "") + (r.atr14 != null ? " · ATR " + fmtPrice(r.atr14) : "") + '</span></div>';
    h += '<div class="rk"><span class="rk-lb">목표 <i>전고점 저항</i></span><span class="rk-v up-c">' + (r.target != null ? fmtPrice(r.target) : "—") + '</span><span class="rk-s">' + (tgtPct != null ? (tgtPct >= 0 ? "+" : "") + tgtPct.toFixed(1) + "%" : "") + '</span></div>';
    h += '<div class="rk"' + helpAttr("rr") + '><span class="rk-lb">손익비 <i>R:R</i></span><span class="rk-v' + (r.rr != null && r.rr >= 2 ? " gold" : "") + '">' + fmtRR(r.rr) + '</span><span class="rk-s">' + (r.rr != null ? (r.rr >= 2 ? "2배↑ 양호" : r.rr >= 1 ? "1배↑ 무난" : "1배 미만 불리") : "") + '</span></div>';
    h += '</div>';
    h += '<div class="rk-help"' + helpAttr("rr") + '><b>손익비 (R:R)</b> — 1원 잃을 각오로 들어갔을 때 몇 원 벌 수 있는지 보여 줘요 (손절까지 −1 vs 전고점 목표까지 +N). 보통 1:2 이상 괜찮고 1:3 이상이면 알짜 자리예요. 1:10 이상처럼 너무 큰 건 목표까지 오래 걸릴 수 있어요.</div>';
    if (r.stage) {
      h += '<div class="rk-line"><b class="xb stg' + r.stage + '">Stage ' + r.stage + ' · ' + STAGES[r.stage].lb + '</b><span>' + esc(STAGES[r.stage].desc) + '</span></div>';
    }
    var w = "";
    if (r.overheat === 1) w += '<div class="rk-warn">⚠️ 과열 구간 — RSI ' + (r.rs ? r.rs[0] : "—") + ' · Sto %K ' + (r.st ? r.st[0] : "—") + ' (RSI≥70 또는 %K≥80). 추격 매수 주의!</div>';
    if (r.ad && r.ad[0] != null && r.ad[0] < 15) w += '<div class="rk-warn">⚠️ 횡보 구간 — ADX ' + r.ad[0] + ' (&lt;15). 추세 확인 후 진입하세요.</div>';
    if (r.earn_days != null && r.earn_days <= 7) w += '<div class="rk-warn">⚠️ 실적 D-' + r.earn_days + ' — 실적 발표 전 변동성 주의. 발표 후 확인도 방법입니다.</div>';
    if (r.rr != null && r.rr < 1) w += '<div class="rk-warn">⚠️ 손익비 ' + fmtRR(r.rr) + ' — 목표가 가까워 보상 대비 위험이 큽니다.</div>';
    h += w;
    h += '<div class="rk-note">미너비니 추세 템플릿 <b>' + (r.tt_score != null ? r.tt_score + '/8' : '—') + '</b> 규칙 통과 · 52주 고점 대비 <b>' + (r.pct_52h != null ? r.pct_52h + '%' : '—') + '</b> · ' + (r.earn_days != null ? '실적 <b>D-' + r.earn_days + '</b>' : '실적 30일 밖/미확인') + '</div>';
    h += '<div class="x-row">' + expertBadges(r) + '</div>';
    h += '</div>';
    return h;
  }

  /* ───────── 🧪 백테스트 성적표 (data/backtest.json) ───────── */
  function ensureBacktest() {
    if (S.bt) { renderBacktest(); return; }
    if (S.btLoading) return;
    S.btLoading = true;
    fetch(FILES.bt + "?v=" + Date.now(), { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error("no bt"); return r.json(); })
      .then(function (b) { S.btLoading = false; S.bt = b; renderBacktest(); })
      .catch(function () { S.btLoading = false; renderBacktest(); });
  }
  function renderBacktest() {
    var el = $("btBody"); if (!el) return;
    var b = S.bt;
    if (!b || !b.rows || !b.rows.length) {
      el.innerHTML = '<div class="bt-err">백테스트 성적표를 불러오지 못했습니다. 잠시 후 다시 열어 주세요.</div>';
      return;
    }
    var html = '';
    if (b.insights && b.insights.length) {
      html += '<ul class="bt-ins">' + b.insights.map(function (s) { return '<li>' + esc(s) + '</li>'; }).join("") + '</ul>';
    }
    if (b.v6 && b.v6.signals && b.v6.signals.length) {
      html += '<div class="bt-v6-head">v6 승격 심사 — 20일 승률 우위(신호−보완집합) ≥ +1.0%p & n ≥ 200 만 승격(종합 점수 가점)</div><div class="bt-v6">';
      b.v6.signals.forEach(function (p) {
        html += '<span class="bt-v6i' + (p.promoted ? ' pr' : '') + '">' + esc(p.label) + ' <b>' + (p.edge20 > 0 ? '+' : '') + Number(p.edge20).toFixed(1) + '%p</b> · ' + (p.promoted ? '승격' : '표시만') + '</span>';
      });
      html += '</div>';
    }
    html += '<table class="bt-t"><thead><tr><th class="c-lb">조건</th><th class="c-n">표본</th><th>5일</th><th>10일</th><th>20일</th><th class="c-d">20일<br>MDD</th></tr></thead><tbody>';
    var lastGrp = null;
    b.rows.forEach(function (row) {
      if (row.grp !== lastGrp) { html += '<tr class="bt-grp"><td colspan="6">' + esc(row.grp) + '</td></tr>'; lastGrp = row.grp; }
      html += '<tr><td class="c-lb">' + esc(row.label) + '</td><td class="c-n">' + Number(row.n).toLocaleString("en-US") + '</td>';
      [5, 10, 20].forEach(function (h) {
        var w = row["h" + h + "_win"], a = row["h" + h + "_avg"];
        html += '<td class="c-h"><b>' + (w == null ? "—" : w + "%") + '</b><i class="' + (a == null ? "" : (a >= 0 ? "up-c" : "dn-c")) + '">' + (a == null ? "" : (a >= 0 ? "+" : "") + a.toFixed(2) + "%") + '</i></td>';
      });
      var d = row.h20_dd;
      html += '<td class="c-d">' + (d == null ? "—" : d.toFixed(1) + "%") + '</td></tr>';
    });
    html += '</tbody></table>';
    html += '<p class="bt-cav">' + esc(b.caveats || "") + '</p>';
    html += '<p class="bt-cav">기간 ' + esc(b.data_from || "—") + ' ~ ' + esc(b.data_to || "—") + ' · ' + (b.sample_tickers || 0) + '종목 · ' + (b.lookback_days || 0) + '거래일(' + (b.sample_step_days || 5) + '일 간격) · 갱신 ' + esc(String(b.updated_at_kst || "").slice(0, 16)) + '</p>';
    el.innerHTML = html;
  }

  function openModal(t) {
    var r = S.stocks.find(function (x) { return x.t === t; });
    if (!r) return;
    S.cur = r; S.detail = null; S.detailT = t;
    saveSelection(r);
    var m = $("modal");
    m.hidden = false;
    document.body.style.overflow = "hidden";
    var chCls = r.ch > 0 ? "up" : r.ch < 0 ? "dn" : "fl";
    var indHtml = "", maHtml = "";
    for (var i = 0; i < 4; i++) { indHtml += bigIndCell(r, i); maHtml += bigMaCell(r, i); }
    $("sheet").innerHTML =
      '<div class="sheet-head"><div><div class="sh-t">' + esc(r.t) + '</div><div class="sh-n">' + esc(r.n) + ' · ' + esc(r.s) + (r.h ? ' · <b>보유 중</b>' : '') + '</div></div>' +
      '<div class="sh-p"><span class="sh-price">' + fmtPrice(r.p) + '</span><span class="sh-chg chg ' + chCls + '">' + fmtChg(r.ch) + '</span></div>' +
      '<button class="close-x" id="closeBtn" aria-label="닫기">✕</button></div>' +
      '<div class="sheet-sub"><span class="pill gold">보물 점수 <b>' + r.sc + '</b></span><span class="pill">4박자 <b>' + beatCount(r) + '/4</b> (직전 ' + r.im + ' · 돌파 ' + r.cr + ')</span><span class="pill">기준 <b>' + esc(S.meta.data_date) + '</b></span></div>' +
      '<div class="sect" id="candleSect"><div class="sect-h"><h2>🕯️ 60일 미니 캔들</h2><span>최근 60거래봉 · 거래량 · 150/300일선</span></div><div id="candles" class="cd-box"><div class="loading-s">캔들 불러오는 중…</div></div></div>' +
      '<div class="sect"><div class="sect-h"><h2>🛡️ 초보 방어 체크</h2><span>손절 · 목표 · 손익비</span></div>' + riskBoxHTML(r) + '</div>' +
      '<div class="sect"><div class="sect-h"><h2>🧪 v6 거장 기법 4종</h2><span>BB · 다이버전스 · OBV · 패턴</span></div>' + v6BoxHTML(r) + '</div>' +
      '<div class="sect"><div class="sect-h"><h2>4박자 크로스 게이지</h2><span>0 = 크로스 지점 · − 시그널 아래</span></div>' + zeroRowHTML(r, true) + cmapLegend() + '<div class="ma-grid">' + indHtml + '</div></div>' +
      '<div class="sect"><div class="sect-h"><h2>150·300 이평선 근접 게이지</h2><span>0 = 터치 · 1칸=1%</span></div><div class="ma-grid" id="maGridBig">' + maHtml + '</div><div id="maTable"></div></div>' +
      '<div class="sect"><div class="sect-h"><h2>삼성증권 4박자 차트</h2><span>최근 70봉 · ▲ 골든 / ▼ 데드</span></div><div id="charts"><div class="loading">차트 불러오는 중…</div></div></div>' +
      '<div class="sect"><details class="bt-box" id="btBox"><summary><span class="bt-sum-t">🧪 백테스트 성적표</span><span class="bt-sum-s">전문가 필터 5종 + v6 4종 실제 승률 · 탭해서 펼치기</span></summary><div id="btBody" class="bt-body"><div class="loading-s">불러오는 중…</div></div></details></div>' +
      '<p class="detail-note">지표 공식은 삼성증권 MPOP 화면 실측값(2026-12-30 AAPL: ADX 23.12 · MACD −1.34 · RSI 38.11 · Sto %K 73.11)으로 역검증해 소수 둘째 자리까지 일치합니다. 투자 조언이 아닌 참고용 스크리닝입니다.</p>';
    var cb = $("closeBtn"); if (cb) cb.onclick = closeModal;
    if ($("modalFoot")) $("sheet").classList.add("has-foot");
    if (S.bt) renderBacktest(); else ensureBacktest();
    $("sheet").scrollTop = 0;

    fetchDetail(t).then(function (det) {
      if (S.detailT !== t) return;
      S.detail = det;
      renderCandle(r, det);
      renderDetailCharts(r, det);
    }).catch(function () {
      if (S.detailT !== t) return;
      var c = $("charts"); if (c) c.innerHTML = '<div class="empty">차트 데이터를 불러오지 못했습니다.</div>';
      var cd = $("candles"); if (cd) cd.innerHTML = '<div class="cd-none">캔들 데이터를 불러오지 못했습니다.</div>';
    });
  }

  function copyCheckRequest(r) {
    var txt = "보물섬에서 고른 " + r.t + " (" + r.n + ") — 재무·시장 가능성·4박자 차트·Stage/RVOL/VCP/손익비(R:R)까지 종합해서 너의 최종 의견(매수 / 관망 / 말림)과 근거를 알려 줘";
    function done() { toast("복사됨! 모아에게 붙여넣어 보내세요"); }
    function fallback() {
      try {
        var ta = document.createElement("textarea");
        ta.value = txt; ta.style.position = "fixed"; ta.style.opacity = "0";
        document.body.appendChild(ta); ta.select();
        document.execCommand("copy"); document.body.removeChild(ta); done();
      } catch (e) { toast("복사 실패 — 길게 눌러 복사하세요"); }
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done).catch(fallback);
    else fallback();
  }

  var toastTimer = null;
  function toast(msg) {
    var el = $("toast"); el.textContent = msg; el.classList.add("show");
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { el.classList.remove("show"); }, 1900);
  }

  function renderDetailCharts(r, det) {
    var html = "";
    var defs = [
      { k: "ad", n: "1", name: "ADX · PDI(14) / MDI(14)", vals: "ADX " + r.ad[0] + " · PDI " + r.ad[1] + " · MDI " + r.ad[2], st: r.ad[3], gi: 0,
        legend: '<span><i style="background:#ff5f70"></i>PDI</span><span><i style="background:#34d399"></i>MDI</span><span><i style="background:#dbe6f7"></i>ADX</span>' },
      { k: "st", n: "2", name: "Sto %K(10,5) / %D(5)", vals: "%K " + r.st[0] + " · %D " + r.st[1], st: r.st[2], gi: 1,
        legend: '<span><i style="background:#ff5f70"></i>%K</span><span><i style="background:#34d399"></i>%D</span>' },
      { k: "rs", n: "3", name: "RSI(14) / Signal(6)", vals: "RSI " + r.rs[0] + " · Signal " + r.rs[1], st: r.rs[2], gi: 2,
        legend: '<span><i style="background:#ff5f70"></i>RSI</span><span><i style="background:#34d399"></i>Signal</span>' },
      { k: "mc", n: "4", name: "MACD(12,26) / Signal(9)", vals: "MACD " + r.mc[0] + " · Signal " + r.mc[1], st: r.mc[2], gi: 3,
        legend: '<span><i style="background:#ff5f70"></i>MACD</span><span><i style="background:#34d399"></i>Signal</span>',
        revSlot: '<span class="rev-slot rev-inline" data-rev-slot="chart"' + (macdRevDetail(det) ? '' : ' hidden') + '>' + revCueHTML(macdRevDetail(det), false) + '</span>' }
    ];
    defs.forEach(function (d) {
      var cdata = chartFor(d.k, det);
      var g = indGauge(r, d.gi);
      html += '<div class="beat-row">' +
        '<div class="beat-head"><span class="beat-step">' + d.n + '</span><span class="beat-name">' + d.name + '</span>' +
        '<span class="beat s' + d.st + '">' + STATE_ICO[d.st] + STATE_TXT[d.st] + '</span>' + (d.revSlot || '') +
        '<span class="beat-vals">' + d.vals + '</span></div>' +
        '<div class="legend">' + d.legend + '<span>· ' + IND[d.gi].scale + '</span></div>' +
        lineChart({ series: cdata.s, marks: cdata.m, refs: cdata.refs, zero: cdata.zero, aria: cdata.aria }) +
        '<div class="row-g">' + badgeHTML(g.step) + dirHTML(g.dir, true) + '<span class="sc-note">' + IND[d.gi].sub + '</span></div>' +
        '</div>';
    });
    // 주가 + 150/300일선
    html += '<div class="beat-row"><div class="beat-head"><span class="beat-name">주가 · 150일선 · 300일선</span><span class="beat-vals">최근 70봉</span></div>' +
      '<div class="legend"><span><i style="background:#ffe08a"></i>종가</span><span><i style="background:#c084fc"></i>150일</span><span><i style="background:#60a5fa"></i>300일</span><span><i style="background:#94a3b8"></i>20일</span><span><i style="background:#f97316"></i>50일</span></div>' +
      lineChart({ h: 100, series: [{ v: det.c, c: "#ffe08a", w: 1.5 }, { v: det.ma20 || [], c: "#94a3b8", w: 1 }, { v: det.ma50 || [], c: "#f97316", w: 1 }, { v: det.ma150 || [], c: "#c084fc", w: 1.2 }, { v: det.ma300 || [], c: "#60a5fa", w: 1.2 }], aria: "주가 이평선" }) +
      '</div>';
    $("charts").innerHTML = html;
    applyModalMacdRev(macdRevDetail(det));

    // 이평선 표 + 큰 게이지 값 갱신
    var ma = det.ma || {};
    r.ma = [ma.d150, ma.d300, ma.w150, ma.w300];
    var mg = $("maGridBig");
    if (mg) { var mh = ""; for (var i = 0; i < 4; i++) mh += bigMaCell(r, i); mg.innerHTML = mh; }
    var rows = [["20일", ma.d20], ["50일", ma.d50], ["120일", ma.d120], ["150일", ma.d150], ["200일", ma.d200], ["300일", ma.d300], ["150주", ma.w150], ["300주", ma.w300]];
    var t = '<table class="ma-table"><thead><tr><th>이평선</th><th>값</th><th>현재가 거리</th></tr></thead><tbody>' +
      rows.map(function (x) {
        var v = x[1];
        if (v == null) return '<tr><td>' + x[0] + '</td><td colspan="2">데이터 부족</td></tr>';
        var d = (r.p / v - 1) * 100;
        return '<tr><td>' + x[0] + '</td><td>' + fmtPrice(v) + '</td><td class="' + (d >= 0 ? "up-c" : "dn-c") + '">' + (d >= 0 ? "+" : "") + d.toFixed(2) + '% ' + (d >= 0 ? "▲" : "▼") + '</td></tr>';
      }).join("") + '</tbody></table>';
    $("maTable").innerHTML = t;
  }

  function closeModal() {
    $("modal").hidden = true;
    document.body.style.overflow = "";
    S.cur = null; S.detailT = null;
  }

  /* ───────── 이벤트 ───────── */
  function bind() {
    $("tabs").addEventListener("click", function (e) {
      var b = e.target.closest("[data-tab]"); if (!b) return;
      S.tab = b.getAttribute("data-tab");
      if (S.assetMode === "etf") { S.etfAutoTab = false; S.prevTab = null; }   // ETF 안에서 탭을 직접 고르면 자동 전환 기억 해제
      S.preset = null; renderTabs(); render();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
    function applyFilterClick(e) {
      var b = e.target.closest("[data-f]"); if (!b) return;
      var f = b.getAttribute("data-f");
      if (f.indexOf("asset:") === 0) {
        var am = f.slice(6);
        if (am !== "all" && am !== "stock" && am !== "etf") return;
        var wasMode = S.assetMode;
        S.assetMode = am;
        if (am === "etf") {
          if (wasMode !== "etf") {
            if (S.tab !== "all") { S.prevTab = S.tab; S.etfAutoTab = true; }
            else { S.prevTab = null; S.etfAutoTab = false; }
            S.tab = "all";   // ETF → 탭 제한 풀고 ETF 30종목 전체 보기
          }
        } else if (wasMode === "etf" && S.etfAutoTab && S.prevTab) {
          S.tab = S.prevTab; S.prevTab = null; S.etfAutoTab = false;   // ETF를 벗어나면 보던 탭으로 복귀
        }
        saveAssetMode();
        S.preset = null;
        renderTabs(); render();
        return;
      }
      if (f === "near") S.near = !S.near;
      else S.side = (S.side === f ? null : f);
      S.preset = null;
      renderTabs(); render();
    }
    var fbar = $("filterBar");
    if (fbar) fbar.addEventListener("click", function (e) {
      if (e.target.closest("#drawerToggle")) { S.drawer = !S.drawer; renderTabs(); return; }
      applyFilterClick(e);
    });
    var fdr = $("filterDrawer");
    if (fdr) fdr.addEventListener("click", function (e) {
      var b = e.target.closest("[data-ex]");
      if (b) {
        var k = b.getAttribute("data-ex");
        S.ex[k] = !S.ex[k];
        S.preset = null;
        renderTabs(); render();
        return;
      }
      applyFilterClick(e);
    });
    /* 🎯 v9 시황 프리셋 버튼 */
    var rb0 = $("regimeBar");
    if (rb0) rb0.addEventListener("click", function (e) {
      var b = e.target.closest("[data-preset]"); if (!b) return;
      applyPreset(b.getAttribute("data-preset"));
    });
    /* 🏆 v10: TOP 5만 토글 · 3방향 정렬 (표시 줄 안의 버튼 — render 때마다 다시 그려지므로 위임) */
    var sumEl = $("summary");
    if (sumEl) sumEl.addEventListener("click", function (e) {
      var t5 = e.target.closest ? e.target.closest("[data-top5]") : null;
      if (t5) { S.top5 = !S.top5; render(); return; }
      var so = e.target.closest ? e.target.closest("[data-sort]") : null;
      if (so) { var k = so.getAttribute("data-sort"); if (k && S.sort !== k) { S.sort = k; render(); } }
    });
    var pb0 = $("pinBar");
    if (pb0) pb0.addEventListener("click", function (e) {
      var b = e.target.closest("[data-pin]"); if (!b) return;
      var t = b.getAttribute("data-pin");
      if (!S.stocks.some(function (x) { return x.t === t; })) { toast("ETF 데이터를 아직 불러오는 중입니다"); return; }
      openModal(t);
    });
    /* 🔍 검색 토글 · ? 설명 모드 · 오버레이 터치 처리 */
    var sb = $("searchBtn");
    if (sb) sb.addEventListener("click", function () { var bar = $("searchBar"); setSearchOpen(bar ? bar.hidden : false); });
    var sc = $("searchClose");
    if (sc) sc.addEventListener("click", function () { setSearchOpen(false); });
    var hb2 = $("helpBtn");
    if (hb2) hb2.addEventListener("click", function () { setGuide(!S.guide); });
    var gc = $("guideClose");
    if (gc) gc.addEventListener("click", function () { setGuide(false); });
    var gtc = $("guideTipClose");
    if (gtc) gtc.addEventListener("click", function () { hideHelp(); });
    /* 설명 모드에서는 모든 터치를 가로채: 설명 있는 요소면 설명 카드, 빈 곳이면 종료.
       (세로 스크롤은 그대로 둬서 화면 아래 카드·게이지 설명도 볼 수 있다. 필터·모달 같은 일반 동작은 완전히 멈춤) */
    document.addEventListener("click", function (e) {
      if (!S.guide) return;
      var t = e.target;
      if (t && t.closest && t.closest("#guideBanner, #guideTip, #helpBtn")) return;
      e.preventDefault();
      e.stopPropagation();
      var el = t && t.closest ? t.closest("[data-help-title]") : null;
      if (el) showHelp(el);
      else setGuide(false);
    }, true);
    $("toggleHeld").addEventListener("change", function (e) {
      /* v11: 보유 종목 포함/제외 토글은 시황 프리셋과 독립 — S.preset 을 해제하지 않는다 */
      S.exclHeld = e.target.checked;
      e.target.closest(".switch").classList.toggle("on", S.exclHeld);
      render();
    });
    var tm = $("toggleMaster");
    if (tm) tm.addEventListener("change", function (e) {
      S.master = e.target.checked;
      S.preset = null;
      e.target.closest(".switch").classList.toggle("on", S.master);
      render();
    });
    $("empty").addEventListener("click", function (e) {
      var b = e.target.closest("[data-act]"); if (!b) return;
      var act = b.getAttribute("data-act");
      /* v11: held-in 은 보유 토글만 바꾸므로 프리셋 금색 표시를 유지한다 */
      if (act === "held-in") {
        S.exclHeld = false;
        syncSwitchDom(); render(); return;
      }
      if (act === "master-off") {
        S.master = false;
        for (var k in S.ex) S.ex[k] = false;
      } else if (act === "div-off") S.ex.div = false;
      else if (act === "tab-all") S.tab = "all";
      else if (act === "cool-off") S.ex.cool = false;
      S.preset = null;
      syncSwitchDom(); renderTabs(); render();
    });
    var qi = null;
    $("searchInput").addEventListener("input", function (e) {
      clearTimeout(qi); var v = e.target.value;
      qi = setTimeout(function () { S.q = v; render(); }, 120);
    });
    $("searchInput").addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); try { e.target.blur(); } catch (x) { /* ignore */ } }
    });
    $("list").addEventListener("click", function (e) {
      var c = e.target.closest(".card"); if (!c) return;
      openModal(c.getAttribute("data-t"));
    });
    $("modal").addEventListener("click", function (e) {
      if (e.target.id === "modalBg") closeModal();
    });
    document.addEventListener("keydown", function (e) {
      if (S.guide) {
        if (e.key === "Escape") { if (S.helpSel) hideHelp(); else setGuide(false); }
        return;
      }
      if (e.key === "Escape" && !$("modal").hidden) closeModal();
    });
    $("refreshBtn").addEventListener("click", function () {
      var b = this; b.classList.add("spin");
      (MINI ? loadAll() : fetch(FILES.data + "?v=" + Date.now(), { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (d) { setData(d, false); }))
        .then(function () { b.classList.remove("spin"); toast("새로고침 완료"); })
        .catch(function () { b.classList.remove("spin"); toast("불러오기 실패"); });
    });
    var pb = $("promptBtn");
    if (pb) pb.addEventListener("click", function () { saveSelection(S.cur); });
    var cbtn = $("copyBtn");
    if (cbtn) cbtn.addEventListener("click", function () { if (S.cur) copyCheckRequest(S.cur); });
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && MINI) loadAll();
    });
  }

  function boot() {
    initHelpAttrs();
    if (S.assetMode === "etf") S.tab = "all";   // 저장된 ETF 필터로 시작하면 ETF 30종목 전체가 바로 보이게
    bind();
    if (MINI) {
      if (window.initialData) {
        var d = window.initialData;
        if (d.meta) S.meta = d.meta;
        if (d.regime) S.regime = d.regime;
        S.held = {}; ((S.meta && S.meta.held) || []).forEach(function (t) { S.held[t] = 1; });
        S.stocks = d.top || d.stocks || [];
        S.partial = true;
        renderMeta(); renderTabs(); render();
        loadAll();
      } else {
        $("list").innerHTML = '<div class="loading">데이터를 불러오는 중…</div>';
        loadAll();
      }
    } else {
      $("list").innerHTML = '<div class="loading">데이터를 불러오는 중…</div>';
      loadAll().catch(function () { $("list").innerHTML = '<div class="empty">데이터를 불러오지 못했습니다. 새로고침해 주세요.</div>'; });
    }
    var sw = document.querySelector(".switch"); if (sw) sw.classList.toggle("on", S.exclHeld);
    var swm = $("swMaster"); if (swm) swm.classList.toggle("on", S.master);
    var cbm = $("toggleMaster"); if (cbm) cbm.checked = S.master;
    setTimeout(ensureBacktest, 300);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
