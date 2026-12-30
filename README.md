# 🏝️ 보물섬 — 미국 보물주 발굴

미국 보유 종목(28개)을 뺀 **새 보물주**를 매일 찾는 PWA.
삼성증권(mPOP) 해외주식 차트의 **4박자 지표**(ADX → Sto %K/%D → RSI/Signal → MACD/Signal)와
**150·300 일·주 이동평균** 근접도를 `-10 ~ 0 ~ +10` 게이지로 보여 준다.

- 라이브: https://tommyoon007.github.io/treasure-island/
- 피클 미니앱: `🏝️ 보물섬` (같은 UI, `mini-apps/treasure-island/`)

## 지표 공식 (삼성증권 MPOP 화면 실측 역검증)

2026-12-30 AAPL 스크린샷(현재가 340.06, 직전 종가 343.40 + 장중가 340.06 한 봉)과 소수 둘째 자리까지 일치:

| 지표 | 공식 | 스크린샷 | 계산값 |
|---|---|---|---|
| ADX(14) | TR·±DM EMA(span 14) → PDI/MDI → DX → EMA(DX, 14) | 23.12 | 23.12 |
| MACD(12,26) | EMA(12) − EMA(26), Signal(9) = EMA(MACD, 9) | −1.34 | −1.34 |
| RSI(14) | 커틀러 방식(14일 단순평균), Signal(6) = EMA(RSI, 6) | 38.11 | 38.11 |
| Sto %K(10,5) | raw %K(10)의 EMA(span 5), %D(5) = EMA(%K, 5) | 73.11 | 73.11 |

크로스 화살표 위치도 스크린샷과 RSI 16/16, Sto 8/8, MACD 6/6 일치한다.

## 게이지 (`-10 ~ 0 ~ +10`)

- **0 = 만남(이평선 터치) · 크로스 지점**, −는 아래(저항/시그널 아래), +는 위(지지/시그널 위)
- 이평선 1칸 = 1% · ADX 1칸 = 2pt · Sto 1칸 = 1.5pt · RSI 1칸 = 1pt · MACD = (MACD−Signal) ÷ max(주가×0.4%, 최근 20봉 MACD 표준편차×0.5) × 10칸
- **→0** = 전봉보다 0에 접근 · **↔** = 이격
- 색 기준(채도 절반): **빨강 돌파(+1~+2)** · **노랑 근접(-2~0)** · **녹색 먼 거리(±3~±7)** · **회색 아주 먼 거리(±8~±10)** · 상태 칩 `▲ 돌파`=빨강 `⚡ 직전`=노랑 `↗ 상승`=녹색 `관망`=회색

## 구성

- `scripts/universe.json` — 유니버스 748종목 (S&P 500 503 + Nasdaq-100 신규 15 + S&P 600 유동성 상위 230) · 한국 종목 없음
- `scripts/build_universe.py` — 유니버스 재빌드(필요할 때만)
- `scripts/scan.py` — 일봉 8년 다운로드 → 지표·게이지·점수 → `data/data.json` + `data/detail/<T>.json`
- `scripts/make_icons.py` — 보물상자 PWA 아이콘
- `.github/workflows/update-data.yml` — 매일 06:40 KST(화~토) 미국장 마감 후 자동 스캔 + 커밋
- `index.html · app.js · style.css · sw.js · manifest.webmanifest` — PWA

## 상태 구분

- `⚡ 직전` (imminent): 시그널 아래에서 간격이 좁혀지며 임계 이내 (Sto ≤8 · RSI ≤4 · ADX ≤6 · MACD 정규화)
- `▲ 돌파` (crossed): 최근 3봉 내 골든크로스
- `↗ 상승` (rising): 시그널 위에서 간격 확대
- `관망` (falling): 그 외
