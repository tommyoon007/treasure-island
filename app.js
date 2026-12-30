/* 🏝️ 보물섬 — 미국 보물주 발굴 (web PWA + Pickle mini-app 공용 프론트엔드) */
(function () {
  "use strict";
  var MINI = window.__TI_MODE__ === "mini";
  var API_BASE = MINI ? "api/" : "data/";
  var FILES = { data: MINI ? "api/all" : "data/data.json", detail: MINI ? "api/detail?t=" : "data/detail/" };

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

  var S = {
    meta: null, stocks: [], held: {}, partial: false, total: null,
    tab: "imminent", exclHeld: true, near: false, side: null, q: "",
    cur: null, detail: null, detailT: null
  };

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

  /* ───────── 게이지 색: 색상환 스펙트럼 (원래 채도에서 1/3만 덜어낸 ~2/3, HSL S 52~62%) ─────────
     +1 빨강 → +4 장밋빛 → +7 자주 → +10 보라 · 0 주황(최근접) ·
     -1 주황 → -2 올리브 → -3~-6 에메랄드 그린 → -7~-10 회색 */
  var SPEC_POS = [
    { n: 1, h: 0, s: 60, l: 60 }, { n: 4, h: 340, s: 58, l: 58 },
    { n: 7, h: 305, s: 56, l: 58 }, { n: 10, h: 275, s: 54, l: 56 }
  ];
  var SPEC_NEG = [
    { n: -10, h: 210, s: 8, l: 42 }, { n: -7, h: 165, s: 24, l: 47 },
    { n: -6, h: 148, s: 40, l: 50 }, { n: -3, h: 132, s: 50, l: 53 },
    { n: -2, h: 78, s: 48, l: 54 }, { n: -1, h: 36, s: 56, l: 56 }
  ];
  function specAt(step) {
    step = clamp10(step);
    if (step === 0) return { h: 28, s: 62, l: 58 }; // 0 주황(최근접)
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
    return '<span class="cmap-legend" aria-label="색상환 스펙트럼: 회색(-10)에서 녹색을 거쳐 0 주황(최근접), 빨강을 거쳐 보라(+10)">' +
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
    $("metaPills").innerHTML = pills.join("");
  }

  function renderTabs() {
    $("tabs").innerHTML = TABS.map(function (t) {
      return '<button class="chip tab' + (S.tab === t.id ? " on" : "") + '" data-tab="' + t.id + '">' + t.lb + '</button>';
    }).join("");
    var chips = '';
    chips += '<button class="chip' + (S.near ? " on" : "") + '" data-f="near">150·300 근접(±5%)</button>';
    chips += '<button class="chip up' + (S.side === "up" ? " on" : "") + '" data-f="up">▲ 지지</button>';
    chips += '<button class="chip dn' + (S.side === "dn" ? " on" : "") + '" data-f="dn">▼ 저항</button>';
    $("filters").innerHTML = chips;
  }

  /* ───────── 필터/정렬 ───────── */
  function beatCount(r) { return (r.im || 0) + (r.cr || 0); }
  function nearCount(r) { var n = 0, i; for (i = 0; i < 4; i++) { if (r.m && r.m[i] != null && Math.abs(r.m[i]) <= 5) n++; } return n; }
  function sideCounts(r) { var up = 0, dn = 0, i; for (i = 0; i < 4; i++) { if (r.m && r.m[i] != null) { if (r.m[i] >= 0) up++; else dn++; } } return [up, dn]; }

  function filtered() {
    var q = S.q.trim().toUpperCase();
    var out = S.stocks.filter(function (r) {
      if (S.exclHeld && (r.h === 1 || S.held[r.t])) return false;
      if (S.tab === "imminent" && beatCount(r) === 0) return false;
      if (S.tab === "crossed" && !(r.cr > 0)) return false;
      if (S.tab === "perfect" && beatCount(r) !== 4) return false;
      if (S.near && nearCount(r) === 0) return false;
      if (S.side) { var sc = sideCounts(r); if (S.side === "up" && !sc[0]) return false; if (S.side === "dn" && !sc[1]) return false; }
      if (q && r.t.indexOf(q) !== 0 && r.n.toUpperCase().indexOf(q) === -1) return false;
      return true;
    });
    if (S.tab === "crossed" || S.tab === "perfect") {
      out = out.slice().sort(function (a, b) { return (b.sc - a.sc) || (beatCount(b) - beatCount(a)) || a.t.localeCompare(b.t); });
    }
    return out;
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
  function cardHTML(r) {
    var chCls = r.ch > 0 ? "up" : r.ch < 0 ? "dn" : "fl";
    var beats = "";
    for (var i = 0; i < 4; i++) {
      var st = stOf(r, IND[i].k);
      beats += '<span class="beat s' + st + '"><span class="k">' + (i + 1) + '</span>' + IND[i].nm + ' ' + (st === 1 ? "⚡직전" : st === 2 ? "▲돌파" : st === 3 ? "↗상승" : "관망") + '</span>';
    }
    var indHtml = "", maHtml = "";
    for (i = 0; i < 4; i++) { indHtml += indCell(r, i); maHtml += maCell(r, i); }
    return '<button class="card" data-t="' + esc(r.t) + '" aria-label="' + esc(r.t + " " + r.n) + ' 상세 보기">' +
      '<div class="c-row1"><div class="c-id"><span class="tk">' + esc(r.t) + '</span><span class="nm">' + esc(r.n) + '</span><span class="sec">' + esc(r.s) + '</span></div>' +
      '<div class="c-px"><span class="price">' + fmtPrice(r.p) + '</span><span class="chg ' + chCls + '">' + fmtChg(r.ch) + '</span></div></div>' +
      '<div class="c-row2">' + beats + '<span class="score">보물 ' + Math.round(r.sc) + '점</span></div>' +
      '<div class="glabel">4박자 크로스 게이지 <span>0 = 크로스 지점 · − = 시그널 아래</span></div>' +
      '<div class="g-grid">' + indHtml + '</div>' +
      '<div class="glabel">150·300 이평선 게이지 <span>0 = 터치 · 1칸=1% · +위 지지 ▲ / −아래 저항 ▼</span></div>' +
      '<div class="g-grid">' + maHtml + '</div>' +
      '</button>';
  }

  function render() {
    var list = filtered();
    var heldN = 0;
    if (S.exclHeld) heldN = S.stocks.filter(function (r) { return r.h === 1 || S.held[r.t]; }).length;
    var sum = "표시 <b>" + list.length + "</b>종목";
    if (S.exclHeld) sum += " · 보유 " + heldN + "종목 제외";
    if (S.partial) sum += " · <span class='loading-inline'>전체 목록 불러오는 중…</span>";
    $("summary").innerHTML = sum + ' <span class="sl-legend"><i style="background:' + spectrumGradient() + '"></i>게이지 1칸=1단계, 가운데 선이 0(만남·크로스 지점)</span> ' + cmapLegend();
    $("list").innerHTML = list.map(cardHTML).join("");
    $("empty").hidden = list.length > 0;
    $("empty").textContent = list.length ? "" : (S.tab === "perfect" ? "지금 4박자 만점 종목이 없습니다. 다른 탭을 눌러 보세요." : "조건에 맞는 종목이 없습니다. 필터를 풀어 보세요.");
  }

  /* ───────── 데이터 ───────── */
  function setData(d, partial) {
    if (!d) return;
    if (d.meta) S.meta = d.meta;
    if (Array.isArray(d.stocks)) S.stocks = d.stocks;
    S.partial = !!partial;
    S.held = {};
    ((S.meta && S.meta.held) || []).forEach(function (t) { S.held[t] = 1; });
    renderMeta(); renderTabs(); render();
  }

  function loadAll() {
    if (MINI) {
      // 1) /api/load 슬림(top 24) 이미 window.initialData 로 들어옴 → 곧바로 전체를 2쪽으로
      return fetch("api/all?from=0&to=400", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (a) {
        return fetch("api/all?from=400&to=800", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (b) {
          var merged = (a.stocks || []).concat(b.stocks || []);
          if (a.meta) S.meta = a.meta;
          if (merged.length >= (a.total || merged.length)) { S.stocks = merged; S.partial = false; }
          S.held = {}; ((S.meta && S.meta.held) || []).forEach(function (t) { S.held[t] = 1; });
          renderMeta(); renderTabs(); render();
        });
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

  /* ───────── 상세 모달 ───────── */
  function selPayload(r) {
    var beats = [];
    for (var i = 0; i < 4; i++) { var st = stOf(r, IND[i].k); beats.push(IND[i].nm + " " + STATE_TXT[st]); }
    return {
      ticker: r.t, name: r.n, price: r.p,
      stage: beatCount(r) + "/4박자 (" + beats.join(" · ") + ")",
      imminent_count: r.im || 0, crossed_count: r.cr || 0, beat_count: beatCount(r),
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
    var action = "";
    if (MINI) {
      action = ""; // 미니앱은 정적 prompt 링크(#promptBtn)가 modal-foot 에 있음
    } else {
      action = '<div class="act-wrap"><button class="btn-copy" id="copyBtn">📋 모아 점검 요청 복사</button>' +
        '<p class="act-hint">' + esc("보물섬에서 고른 " + r.t + " (" + r.n + ") 재무·시장 가능성·4박자 차트를 자세히 점검해 줘") + '</p></div>';
    }
    $("sheet").innerHTML =
      '<div class="sheet-head"><div><div class="sh-t">' + esc(r.t) + '</div><div class="sh-n">' + esc(r.n) + ' · ' + esc(r.s) + (r.h ? ' · <b>보유 중</b>' : '') + '</div></div>' +
      '<div class="sh-p"><span class="sh-price">' + fmtPrice(r.p) + '</span><span class="sh-chg chg ' + chCls + '">' + fmtChg(r.ch) + '</span></div>' +
      '<button class="close-x" id="closeBtn" aria-label="닫기">✕</button></div>' +
      '<div class="sheet-sub"><span class="pill gold">보물 점수 <b>' + r.sc + '</b></span><span class="pill">4박자 <b>' + beatCount(r) + '/4</b> (직전 ' + r.im + ' · 돌파 ' + r.cr + ')</span><span class="pill">기준 <b>' + esc(S.meta.data_date) + '</b></span></div>' +
      action +
      '<div class="sect"><div class="sect-h"><h2>4박자 크로스 게이지</h2><span>0 = 크로스 지점 · − 시그널 아래</span></div>' + cmapLegend() + '<div class="ma-grid">' + indHtml + '</div></div>' +
      '<div class="sect"><div class="sect-h"><h2>150·300 이평선 근접 게이지</h2><span>0 = 터치 · 1칸=1%</span></div><div class="ma-grid" id="maGridBig">' + maHtml + '</div><div id="maTable"></div></div>' +
      '<div class="sect"><div class="sect-h"><h2>삼성증권 4박자 차트</h2><span>최근 70봉 · ▲ 골든 / ▼ 데드</span></div><div id="charts"><div class="loading">차트 불러오는 중…</div></div></div>' +
      '<p class="detail-note">지표 공식은 삼성증권 MPOP 화면 실측값(2026-12-30 AAPL: ADX 23.12 · MACD −1.34 · RSI 38.11 · Sto %K 73.11)으로 역검증해 소수 둘째 자리까지 일치합니다. 투자 조언이 아닌 참고용 스크리닝입니다.</p>';
    var cb = $("closeBtn"); if (cb) cb.onclick = closeModal;
    var copyBtn = $("copyBtn");
    if (copyBtn) copyBtn.onclick = function () { copyCheckRequest(r); };
    if (MINI && $("modalFoot")) $("sheet").classList.add("has-foot");
    $("sheet").scrollTop = 0;

    fetchDetail(t).then(function (det) {
      if (S.detailT !== t) return;
      S.detail = det;
      renderDetailCharts(r, det);
    }).catch(function () {
      if (S.detailT !== t) return;
      var c = $("charts"); if (c) c.innerHTML = '<div class="empty">차트 데이터를 불러오지 못했습니다.</div>';
    });
  }

  function copyCheckRequest(r) {
    var txt = "보물섬에서 고른 " + r.t + " (" + r.n + ") 재무·시장 가능성·4박자 차트를 자세히 점검해 줘";
    function done() { toast("복사됨!"); }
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
        legend: '<span><i style="background:#ff5f70"></i>MACD</span><span><i style="background:#34d399"></i>Signal</span>' }
    ];
    defs.forEach(function (d) {
      var cdata = chartFor(d.k, det);
      var g = indGauge(r, d.gi);
      html += '<div class="beat-row">' +
        '<div class="beat-head"><span class="beat-step">' + d.n + '</span><span class="beat-name">' + d.name + '</span>' +
        '<span class="beat s' + d.st + '">' + STATE_ICO[d.st] + STATE_TXT[d.st] + '</span>' +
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
      S.tab = b.getAttribute("data-tab"); renderTabs(); render();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
    $("filters").addEventListener("click", function (e) {
      var b = e.target.closest("[data-f]"); if (!b) return;
      var f = b.getAttribute("data-f");
      if (f === "near") S.near = !S.near;
      else S.side = (S.side === f ? null : f);
      renderTabs(); render();
    });
    $("toggleHeld").addEventListener("change", function (e) {
      S.exclHeld = e.target.checked;
      e.target.closest(".switch").classList.toggle("on", S.exclHeld);
      render();
    });
    var qi = null;
    $("searchInput").addEventListener("input", function (e) {
      clearTimeout(qi); var v = e.target.value;
      qi = setTimeout(function () { S.q = v; render(); }, 120);
    });
    $("list").addEventListener("click", function (e) {
      var c = e.target.closest(".card"); if (!c) return;
      openModal(c.getAttribute("data-t"));
    });
    $("modal").addEventListener("click", function (e) {
      if (e.target.id === "modalBg") closeModal();
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !$("modal").hidden) closeModal(); });
    $("refreshBtn").addEventListener("click", function () {
      var b = this; b.classList.add("spin");
      (MINI ? loadAll() : fetch(FILES.data + "?v=" + Date.now(), { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (d) { setData(d, false); }))
        .then(function () { b.classList.remove("spin"); toast("새로고침 완료"); })
        .catch(function () { b.classList.remove("spin"); toast("불러오기 실패"); });
    });
    var pb = $("promptBtn");
    if (pb) pb.addEventListener("click", function () { saveSelection(S.cur); });
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && MINI) loadAll();
    });
  }

  function boot() {
    bind();
    if (MINI) {
      if (window.initialData) {
        var d = window.initialData;
        if (d.meta) S.meta = d.meta;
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
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
