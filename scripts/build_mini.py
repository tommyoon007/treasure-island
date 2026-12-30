#!/usr/bin/env python3
"""🏝️ 보물섬 — 웹 PWA 산출물에서 피클 미니앱(index.html + app.py)을 빌드.

- index.html: 웹 index.html 의 CSS·JS 를 인라인으로 접고, 모달 하단에 정적 prompt 링크를 넣는다.
- app.py: GitHub Pages 의 data/data.json·data/detail/<T>.json 을 캐시와 함께 중계하고,
  실패 시/첫 페인트용으로 최신 스냅샷(data.json + 상위 12종목 상세)을 gzip+base64 로 품는다.
"""
import base64
import gzip
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
MINI_DIR = os.path.join(WORKSPACE, "mini-apps", "treasure-island")
DETAIL_TOP = 12

APP_TEMPLATE = r'''"""🏝️ 보물섬 — 피클 미니앱 백엔드

미니앱 페이지는 외부 호스트로 fetch 할 수 없어서, 여기서 GitHub Pages 데이터를 읽어 준다.
- GET /api/load          : 요약(meta) + 상위 24종목(top) + 전체 수(total)   ← 첫 페인트(60KB 이하)
- GET /api/all?from=&to= : 전체 종목 요약 페이지(기본 300개씩, 응답 192KB 한도 안전)
- GET /api/detail?t=     : 종목별 최근 70봉 지표 시계열(미니차트)
- GET /api/backtest      : 전문가 필터 5종 백테스트 성적표(data/backtest.json)

소스: GitHub Pages data.json → raw.githubusercontent.com → DATA_DIR 캐시 → 내장 스냅샷(gzip+base64).
공개 시세·지표만 다룬다. 개인 정보 없음.
"""
import base64
import gzip
import json
import os
import re
import tempfile
import time

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)
app.json.ensure_ascii = False
try:
    app.json.compact = True
except Exception:  # noqa: BLE001
    pass

BASE = "https://tommyoon007.github.io/treasure-island/"
DATA_SOURCES = [
    BASE + "data/data.json",
    "https://raw.githubusercontent.com/tommyoon007/treasure-island/main/data/data.json",
]
DETAIL_SOURCES = [
    BASE + "data/detail/{t}.json",
    "https://raw.githubusercontent.com/tommyoon007/treasure-island/main/data/detail/{t}.json",
]
BACKTEST_SOURCES = [
    BASE + "data/backtest.json",
    "https://raw.githubusercontent.com/tommyoon007/treasure-island/main/data/backtest.json",
]
HEADERS = {
    "User-Agent": "treasure-island-mini/1.0",
    "Accept": "application/json,text/plain,*/*",
    "Cache-Control": "no-cache",
}
LOAD_TOP = 24
ALL_PAGE = 250     # v6 필드 추가로 종목당 JSON 이 커져 300→250 (페이지 응답 ~140KB < 192KB 한도)
DATA_TTL = 120      # 초 — 이 시간 안의 캐시는 원격 재요청 없이 재사용
DETAIL_TTL = 600
TICKER_RE = re.compile(r"^[A-Z0-9\-]{1,8}$")

BUNDLE_B64 = __BUNDLE__
DETAIL_BUNDLE_B64 = __DETAIL_BUNDLE__
BACKTEST_BUNDLE_B64 = __BT_BUNDLE__

_bundle_cache = {"v": None}
_detail_bundle_cache = {"v": None}
_bt_bundle_cache = {"v": None}


def data_dir():
    d = os.environ.get("DATA_DIR")
    if not d:
        d = os.path.join(tempfile.gettempdir(), "treasure-island-mini")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return d


def _decode_b64gz(s):
    if not s:
        return None
    try:
        return json.loads(gzip.decompress(base64.b64decode(s)).decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def bundle():
    if _bundle_cache["v"] is None:
        _bundle_cache["v"] = _decode_b64gz(BUNDLE_B64) or {"meta": {}, "stocks": []}
    return _bundle_cache["v"]


def detail_bundle():
    if _detail_bundle_cache["v"] is None:
        _detail_bundle_cache["v"] = _decode_b64gz(DETAIL_BUNDLE_B64) or {}
    return _detail_bundle_cache["v"]


def bt_bundle():
    if _bt_bundle_cache["v"] is None:
        _bt_bundle_cache["v"] = _decode_b64gz(BACKTEST_BUNDLE_B64) or {"rows": []}
    return _bt_bundle_cache["v"]


def valid_bt(d):
    return isinstance(d, dict) and isinstance(d.get("rows"), list) and bool(d.get("rows"))


def valid(d):
    return isinstance(d, dict) and isinstance(d.get("stocks"), list) and isinstance(d.get("meta"), dict) and d["stocks"]


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, payload):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except OSError:
        pass


def fetch_json(urls, timeout=4):
    for u in urls:
        try:
            r = requests.get(u, headers=HEADERS, params={"_": int(time.time())}, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception:  # noqa: BLE001
            continue
    return None


def get_data():
    """(payload, source) — source: live | cache | stale | bundle"""
    cp = os.path.join(data_dir(), "data.json")
    try:
        age = time.time() - os.path.getmtime(cp)
        if age <= DATA_TTL:
            cached = read_json(cp)
            if valid(cached):
                return cached, "cache"
    except Exception:  # noqa: BLE001
        pass
    remote = fetch_json(DATA_SOURCES)
    if valid(remote):
        write_json(cp, remote)
        return remote, "live"
    try:
        cached = read_json(cp)
        if valid(cached):
            return cached, "stale"
    except Exception:  # noqa: BLE001
        pass
    return bundle(), "bundle"


def meta_for(meta, source):
    m = dict(meta or {})
    m["source_state"] = source
    return m


@app.get("/api/load")
def load():
    d, src = get_data()
    stocks = d.get("stocks") or []
    return jsonify(meta=meta_for(d.get("meta"), src), regime=d.get("regime"), top=stocks[:LOAD_TOP], total=len(stocks), partial=True)


@app.get("/api/all")
def all_stocks():
    try:
        frm = int(request.args.get("from", 0))
        to = int(request.args.get("to", frm + ALL_PAGE))
    except Exception:  # noqa: BLE001
        frm, to = 0, ALL_PAGE
    frm = max(0, frm)
    to = max(frm, min(to, frm + ALL_PAGE))
    d, src = get_data()
    stocks = d.get("stocks") or []
    return jsonify(meta=meta_for(d.get("meta"), src), regime=d.get("regime"), stocks=stocks[frm:to], total=len(stocks), **{"from": frm, "to": min(to, len(stocks))})


@app.get("/api/detail")
def detail():
    t = (request.args.get("t") or "").strip().upper()
    if not TICKER_RE.match(t):
        return jsonify(error="invalid ticker"), 400
    cp = os.path.join(data_dir(), "detail_%s.json" % t)
    try:
        age = time.time() - os.path.getmtime(cp)
        if age <= DETAIL_TTL:
            return jsonify(read_json(cp))
    except Exception:  # noqa: BLE001
        pass
    urls = [u.format(t=t) for u in DETAIL_SOURCES]
    remote = fetch_json(urls, timeout=5)
    if isinstance(remote, dict) and remote.get("t") == t:
        write_json(cp, remote)
        return jsonify(remote)
    try:
        cached = read_json(cp)
        if isinstance(cached, dict) and cached.get("t") == t:
            return jsonify(cached)
    except Exception:  # noqa: BLE001
        pass
    bd = detail_bundle().get(t)
    if bd:
        return jsonify(bd)
    return jsonify(error="detail_unavailable", ticker=t), 404


@app.get("/api/backtest")
def backtest():
    cp = os.path.join(data_dir(), "backtest.json")
    try:
        age = time.time() - os.path.getmtime(cp)
        if age <= DATA_TTL:
            cached = read_json(cp)
            if valid_bt(cached):
                return jsonify(cached)
    except Exception:  # noqa: BLE001
        pass
    remote = fetch_json(BACKTEST_SOURCES)
    if valid_bt(remote):
        write_json(cp, remote)
        return jsonify(remote)
    try:
        cached = read_json(cp)
        if valid_bt(cached):
            return jsonify(cached)
    except Exception:  # noqa: BLE001
        pass
    return jsonify(bt_bundle())


@app.get("/api/ping")
def ping():
    return jsonify(ok=True)
'''


def gz_b64(obj):
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(raw, 9)).decode("ascii")


def main():
    data = json.load(open(os.path.join(ROOT, "data", "data.json"), encoding="utf-8"))
    html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "style.css"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
    # 미니앱에서는 복사 버튼(웹 전용) 경로가 없으므로 clipboard 호출 문자열을 지운다(경고 방지)
    js = js.replace("navigator.clipboard", "window.__noClipboard")

    meta = data["meta"]
    stocks = data["stocks"]
    print(f"building mini from data {meta['updated_at_kst']} · {len(stocks)} stocks · scanned {meta['scanned']}")

    det = {}
    for s in stocks[:DETAIL_TOP]:
        try:
            det[s["t"]] = json.load(open(os.path.join(ROOT, "data", "detail", s["t"] + ".json"), encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    bundle_obj = {"meta": meta, "stocks": stocks, "regime": data.get("regime")}

    # ── index.html ──
    out = html
    out = out.replace('  <link rel="manifest" href="manifest.webmanifest">\n', "")
    out = out.replace('  <link rel="icon" type="image/png" href="icon-192.png">\n', "")
    out = out.replace('  <link rel="apple-touch-icon" href="apple-touch-icon.png">\n', "")
    out = re.sub(r'  <link rel="stylesheet" href="style\.css\?v=\d+">', lambda m: "  <style>\n" + css + "\n  </style>", out, count=1)
    if "<style>\n" not in out:
        raise SystemExit("cannot inline style.css")
    i0 = out.find('  <script>window.__TI_MODE__ = "web";</script>')
    i1 = out.find('</body>')
    if i0 == -1 or i1 == -1:
        raise SystemExit("cannot locate script block")
    new_tail = ('  <script>window.__TI_MODE__ = "mini";</script>\n  <script>\n' + js + '\n  </script>\n')
    # </body> 앞의 SW 등록 스크립트는 통째로 덮어쓴다
    out = out[:i0] + new_tail + out[i1:]
    foot = (
        '<div class="sheet-foot" id="modalFoot">\n'
        '        <a class="btn-prompt" id="promptBtn" href="prompt:보물섬에서 방금 고른 종목의 재무·시장 가능성·4박자 차트·Stage/손익비를 종합해 너의 최종 의견(매수/관망/말림)과 근거를 알려 줘" '
        'title="재무 · 시장 가능성 · 4박자 · Stage/R:R 종합해 매수/관망/말림 판정">\n'
        '          <span class="bp-t">💎 모아 최종 의견 요청</span>\n'
        '          <span class="bp-s">재무 · 시장 가능성 · 4박자 · Stage/R:R 종합해 매수/관망/말림 판정</span>\n'
        '        </a>\n'
        '        <p class="fhint">연 종목 저장됨 · 누르면 💎 모아가 최종 의견(매수/관망/말림)을 판정해요</p>\n'
        '      </div>'
    )
    fb = out.find("      <!--WEBFOOT:BEGIN-->")
    fe = out.find("      <!--WEBFOOT:END-->")
    if fb == -1 or fe == -1:
        raise SystemExit("cannot locate WEBFOOT block")
    out = out[:fb] + foot + out[fe + len("      <!--WEBFOOT:END-->"):]
    out = out.replace("자동 갱신: GitHub Actions가 미국장 마감 후 매일 06:40 KST(화~토)에 스캔 · ",
                      "피클 미니앱 · 자동 갱신: GitHub Actions가 미국장 마감 후 매일 06:40 KST(화~토)에 스캔 · ")
    if "<!--WEBFOOT:" in out:
        raise SystemExit("WEBFOOT marker left")

    os.makedirs(MINI_DIR, exist_ok=True)
    with open(os.path.join(MINI_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(out)

    # ── app.py ──
    b64 = gz_b64(bundle_obj)
    db64 = gz_b64(det)
    bt_path = os.path.join(ROOT, "data", "backtest.json")
    if os.path.exists(bt_path):
        bt = json.load(open(bt_path, encoding="utf-8"))
    else:
        bt = {"rows": []}
    btb64 = gz_b64(bt)
    py = (APP_TEMPLATE.replace("__BUNDLE__", json.dumps(b64)).replace("__DETAIL_BUNDLE__", json.dumps(db64))
          .replace("__BT_BUNDLE__", json.dumps(btb64)))
    with open(os.path.join(MINI_DIR, "app.py"), "w", encoding="utf-8") as f:
        f.write(py)
    print("mini index.html %.0fKB · app.py %.0fKB (bundle %d stocks gz→b64 %.0fKB, detail %d gz→b64 %.0fKB)" % (
        os.path.getsize(os.path.join(MINI_DIR, "index.html")) / 1024, os.path.getsize(os.path.join(MINI_DIR, "app.py")) / 1024,
        len(stocks), len(b64) / 1024, len(det), len(db64) / 1024))


if __name__ == "__main__":
    main()
