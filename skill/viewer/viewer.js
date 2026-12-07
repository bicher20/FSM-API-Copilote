/* Visualiseur de plan Nomadia : carte animée, relecture de la journée, planning et analyse.
   Données : window.NOMADIA_PLAN (en ligne) ou window.NOMADIA_PLAN_URL (fichier JSON). Aucune dépendance hors Leaflet et Chart.js. */
(function () {
  "use strict";
  var REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var NF = new Intl.NumberFormat("fr-FR");
  var NF1 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
  var C = { ink: "#14213d", ink2: "#4a5568", ink3: "#7a8699", line: "#d8dee6", late: "#c62828", good: "#0a8a1f",
            warn: "#fbb315", un: "#6b7787", time: "#e08a00", travel: "#b8c1cc" };
  var $ = function (id) { return document.getElementById(id); };
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    if (attrs) for (var k in attrs) { if (k === "style") e.style.cssText = attrs[k]; else e.setAttribute(k, attrs[k]); }
    if (text != null) e.textContent = text;
    return e;
  }
  function hhmm(t) { var m = ((Math.round(t) % 1440) + 1440) % 1440; return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); }
  function hours(min) { return NF1.format(Math.round(min / 6) / 10); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function plural(n, one, many) { return NF.format(n) + " " + (n > 1 ? many : one); }

  var D, S = { t: 0, playing: false, speed: 24, sel: null, hidden: {}, tab: "map" };
  var segs = [], segTotal = 0;

  /* ---------- temps : on ne déroule que les plages travaillées (les nuits sont sautées) ---------- */
  function buildSegments() {
    var byDay = {};
    D.resources.forEach(function (r) {
      r.shifts.forEach(function (s) {
        var d = Math.floor(s[0] / 1440);
        var b = byDay[d] || (byDay[d] = [Infinity, -Infinity]);
        b[0] = Math.min(b[0], s[0]); b[1] = Math.max(b[1], s[1]);
      });
    });
    var keys = Object.keys(byDay).map(Number).sort(function (a, b) { return a - b; });
    if (!keys.length) keys = [0], byDay[0] = D.horizon.slice();
    segs = keys.map(function (d) {
      var a = Math.floor((byDay[d][0] - 15) / 30) * 30, b = Math.ceil((byDay[d][1] + 15) / 30) * 30;
      return { day: d, a: a, b: b };
    });
    var acc = 0;
    segs.forEach(function (s) { s.off = acc; acc += s.b - s.a; });
    segTotal = acc;
  }
  function timeToPos(t) {
    for (var i = 0; i < segs.length; i++) {
      var s = segs[i];
      if (t < s.a) return s.off / segTotal;
      if (t <= s.b) return (s.off + t - s.a) / segTotal;
    }
    return 1;
  }
  function posToTime(p) {
    var x = p * segTotal;
    for (var i = 0; i < segs.length; i++) { var s = segs[i]; if (x <= s.off + (s.b - s.a)) return s.a + (x - s.off); }
    return segs[segs.length - 1].b;
  }
  function dayLabel(t) { var d = D.days[Math.floor(t / 1440)]; return d ? d.label : ""; }

  /* ---------- état d'une ressource à l'instant t ---------- */
  function where(r, t) {
    var st = r.steps, last = r.depot;
    for (var i = 0; i < st.length; i++) {
      var s = st[i];
      if (t < s[1]) return { p: last, mode: "idle" };
      if (t <= s[2]) {
        if (s[0] === "t" && s[3] && s[4]) {
          var k = s[2] > s[1] ? (t - s[1]) / (s[2] - s[1]) : 1;
          return { p: [s[3][0] + (s[4][0] - s[3][0]) * k, s[3][1] + (s[4][1] - s[3][1]) * k], mode: "travel" };
        }
        return { p: s[3] || last, mode: s[0] === "v" ? "visit" : s[0] === "b" ? "break" : "travel", job: s[4] };
      }
      last = (s[0] === "t" ? s[4] : s[3]) || last;
    }
    return { p: r.path.length ? r.path[r.path.length - 1] : last, mode: "idle" };
  }
  function activityAt(t) {
    var n = 0;
    D.resources.forEach(function (r) {
      for (var i = 0; i < r.steps.length; i++) { var s = r.steps[i]; if (s[0] === "v" && s[1] <= t && t < s[2]) { n++; break; } }
    });
    return n;
  }

  /* ---------- en-tête, indicateurs, listes ---------- */
  function header() {
    var m = D.meta, v = m.volumetry || {}, u = m.units || {};
    var f = $("facts");
    [[NF.format(v.resources), u.resources || (v.resources > 1 ? "ressources" : "ressource")],
     [NF.format(v.jobs), u.jobs || (v.jobs > 1 ? "interventions" : "intervention")],
     [v.days > 1 ? NF.format(v.days) : "1", v.days > 1 ? "jours" : "jour"]].forEach(function (x) {
      var s = el("span"); s.appendChild(el("b", null, x[0])); s.appendChild(document.createTextNode(" " + x[1])); f.appendChild(s);
    });
    if (m.goal) f.appendChild(el("span", null, "Objectif : " + m.goal));
    if (m.place) f.appendChild(el("span", null, m.place));
    if (m.payload_url) { var a = el("a", { href: m.payload_url, target: "_blank", rel: "noopener" }, "Requête envoyée (JSON)"); var sp = el("span"); sp.appendChild(a); f.appendChild(sp); }
    if (m.desc) { $("desc").textContent = m.desc; $("desc").hidden = false; }
    var src = $("source");
    src.appendChild(el("span", { class: "dot" }));
    if (m.source === "sandbox") { src.classList.add("sim"); src.appendChild(document.createTextNode("SIMULATEUR local, pas un vrai calcul d'optimisation")); }
    else src.appendChild(document.createTextNode("Plan calculé par l'API Nomadia (environnement de test)" + (m.computed_at ? ", le " + m.computed_at : "")));
  }
  function countUp(node, value, fmt) {
    if (REDUCED || !isFinite(value)) { node.textContent = fmt(value); return; }
    var t0 = performance.now(), dur = 900;
    (function step(now) {
      var k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      node.textContent = fmt(value * e);
      if (k < 1) requestAnimationFrame(step);
    })(t0);
  }
  function kpis() {
    var k = D.kpis, box = $("kpis");
    var pct = k.submitted ? Math.round(100 * k.allocated / k.submitted) : 0;
    var items = [
      { v: k.allocated, f: function (x) { return NF.format(Math.round(x)); }, sub: " / " + NF.format(k.submitted), l: "interventions planifiées (" + pct + " %)",
        d: "Interventions placées dans une tournée, sur le total envoyé à l'API. Les autres sont listées avec leur raison dans Analyse." },
      { v: k.used, f: function (x) { return NF.format(Math.round(x)); }, sub: " / " + NF.format(k.resources), l: "ressources mobilisées",
        d: "Ressources (techniciens, véhicules…) qui ont au moins une intervention, sur le total disponible." },
      { v: k.km, f: function (x) { return NF.format(Math.round(x)); }, sub: " km", l: "parcourus au total", d: "Distance totale des trajets, calculée par l'API." },
      { v: k.travel_h, f: function (x) { return NF1.format(x); }, sub: " h", l: "de trajet, pour " + NF1.format(k.work_h) + " h sur place",
        d: "Temps passé à rouler, comparé au temps passé chez les clients." },
      { v: k.late, f: function (x) { return NF.format(Math.round(x)); }, sub: "", l: k.late > 1 ? "arrivées en retard" : "arrivée en retard", alert: k.late > 0,
        d: "Interventions qui commencent après l'heure limite promise au client." },
      { v: k.credits, f: function (x) { return x == null ? "–" : NF.format(Math.round(x)); }, sub: "", l: k.plan === "sandbox" ? "crédits (simulés)" : "crédits consommés",
        d: "Coût de cet appel sur le compte de test : 5 + ressources × interventions planifiées. Consulter cette page ne coûte rien." }
    ];
    items.forEach(function (it) {
      var d = el("div", { class: "kpi" + (it.alert ? " alert" : ""), title: it.d });
      var dd = el("dd"), num = el("span");
      dd.appendChild(num); if (it.sub) dd.appendChild(el("small", null, it.sub));
      d.appendChild(dd); d.appendChild(el("dt", null, it.l)); box.appendChild(d);
      if (it.v == null) num.textContent = "–"; else countUp(num, it.v, it.f);
    });
  }
  function groupsUI() {
    var wrap = $("groups-wrap");
    if (D.color_by !== "group") { wrap.hidden = true; return; }
    $("groups-title").textContent = (D.meta.units && D.meta.units.groups) || "Agences";
    D.groups.forEach(function (g) {
      var n = D.resources.filter(function (r) { return r.group === g.id; }).length;
      var b = el("button", { class: "chip", "aria-pressed": "true", style: "--c:" + g.color, title: "Afficher ou masquer " + g.label });
      b.appendChild(el("i")); b.appendChild(document.createTextNode(g.label + " (" + n + ")"));
      b.addEventListener("click", function () {
        S.hidden[g.id] = !S.hidden[g.id];
        b.setAttribute("aria-pressed", S.hidden[g.id] ? "false" : "true");
        if (S.sel && S.hidden[resById[S.sel].group]) select(null);
        applyVisibility();
      });
      $("groups").appendChild(b);
    });
  }
  var resById = {}, resItems = {};
  function resList() {
    var ul = $("res-list"), maxW = 1;
    D.resources.forEach(function (r) { resById[r.id] = r; maxW = Math.max(maxW, r.work + r.travel); });
    D.resources.forEach(function (r) {
      var li = el("li", { class: r.jobs ? "" : "idle" });
      var b = el("button", { "aria-pressed": "false", style: "--c:" + r.color });
      b.appendChild(el("span", { class: "sw" }));
      b.appendChild(el("span", { class: "nm" }, r.id));
      b.appendChild(el("span", { class: "meta" }, r.jobs ? plural(r.jobs, "arrêt", "arrêts") + ", " + NF.format(Math.round(r.km)) + " km" + (r.late ? ", " + r.late + " en retard" : "") : "non mobilisée"));
      var bar = el("span", { class: "bar" }), fill = el("span", { style: "width:" + (100 * (r.work + r.travel) / maxW).toFixed(1) + "%" });
      bar.appendChild(fill); b.appendChild(bar);
      b.addEventListener("click", function () { select(S.sel === r.id ? null : r.id); });
      li.appendChild(b); ul.appendChild(li); resItems[r.id] = { li: li, b: b };
    });
  }

  /* ---------- carte ---------- */
  var map, routeLayers = {}, visitMarks = [], vehicles = {}, unMarks = [], depotMarks = [], canvasR;
  function visitStyle(v, state) {
    var c = v.r.color, late = v.s[5];
    var dim = (S.sel && S.sel !== v.r.id) ? 0.18 : 1;
    if (state === "now") return { radius: 7, color: "#fff", weight: 2, fillColor: late ? C.late : c, fillOpacity: dim, opacity: dim };
    if (state === "done") return { radius: 4.5, color: late ? C.late : "#fff", weight: late ? 2 : 1, fillColor: c, fillOpacity: dim, opacity: dim };
    return { radius: 4.5, color: late ? C.late : c, weight: late ? 2.2 : 1.6, fillColor: "#fff", fillOpacity: dim, opacity: dim };
  }
  function buildMap() {
    canvasR = L.canvas({ padding: 0.3 });
    map = L.map("map", { zoomControl: true, preferCanvas: false, attributionControl: true, zoomSnap: 0.25 });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, className: "basemap",
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">les contributeurs d\'OpenStreetMap</a>'
    }).addTo(map);
    var bounds = L.latLngBounds([]);
    D.resources.forEach(function (r) {
      if (r.path.length > 1) {
        var pl = L.polyline(r.path, { color: r.color, weight: 2.5, opacity: 0.85, className: "route-path", interactive: true });
        pl.bindTooltip(function () { return "<b>" + r.id + "</b><br>" + plural(r.jobs, "arrêt", "arrêts") + ", " + NF.format(Math.round(r.km)) + " km"; }, { sticky: true });
        pl.on("click", function () { select(S.sel === r.id ? null : r.id); });
        pl.addTo(map); routeLayers[r.id] = pl;
        r.path.forEach(function (p) { bounds.extend(p); });
      }
      r.steps.forEach(function (s) {
        if (s[0] !== "v" || !s[3]) return;
        var v = { r: r, s: s, state: "" };
        v.m = L.circleMarker(s[3], Object.assign({ renderer: canvasR }, visitStyle(v, "todo")));
        v.m.bindTooltip(function () {
          var w = s[7] != null ? "<br>Créneau " + hhmm(s[7]) + " à " + hhmm(s[8] != null ? s[8] : s[7]) : "";
          return "<b>" + s[4] + "</b><br>" + r.id + ", " + dayLabel(s[1]) + " de " + hhmm(s[1]) + " à " + hhmm(s[2]) + w +
            (s[6] && s[6] !== "normal" ? "<br>Priorité : " + s[6] : "") + (s[5] ? '<br><b style="color:#ff9b9b">Arrivée en retard</b>' : "");
        });
        v.m.addTo(map); visitMarks.push(v); bounds.extend(s[3]);
      });
    });
    D.unallocated.forEach(function (u) {
      if (!u.p) return;
      var m = L.circleMarker(u.p, { renderer: canvasR, radius: 4.5, color: C.un, weight: 1.6, dashArray: "2 2", fillColor: "#fff", fillOpacity: 1 });
      m.bindTooltip("<b>" + u.job + "</b><br>Non planifiée : " + u.reason);
      m.addTo(map); unMarks.push(m); bounds.extend(u.p);
    });
    var seen = {}, nDepots = {};
    D.resources.forEach(function (r) { if (r.depot) nDepots[r.depot.join(",")] = 1; });
    var showDepots = Object.keys(nDepots).length <= 12;
    D.resources.forEach(function (r) {
      if (!r.depot || !showDepots) return;
      var key = r.depot.join(",");
      if (seen[key]) return; seen[key] = 1;
      var g = D.groups.filter(function (x) { return x.id === r.group; })[0];
      var mk = L.marker(r.depot, { icon: L.divIcon({ className: "", html: '<span class="depot" style="--c:' + r.color + '"></span>', iconSize: [14, 14] }), keyboard: false, zIndexOffset: 500 });
      if (D.color_by === "group" && g) mk.bindTooltip("<b>" + g.label + "</b><br>départ des tournées");
      mk.addTo(map); depotMarks.push({ m: mk, group: r.group }); bounds.extend(r.depot);
    });
    D.resources.forEach(function (r) {
      if (!r.jobs) return;
      var mk = L.marker(r.depot || r.path[0], { icon: L.divIcon({ className: "", html: '<span class="veh" style="--c:' + r.color + '"></span>', iconSize: [14, 14] }), keyboard: false, zIndexOffset: 1000 });
      mk.bindTooltip(function () { var w = where(r, S.t); return "<b>" + r.id + "</b><br>" + ({ visit: "en intervention" + (w.job ? " (" + w.job + ")" : ""), travel: "en route", break: "en pause", idle: "à l'arrêt" })[w.mode]; });
      mk.on("click", function () { select(S.sel === r.id ? null : r.id); });
      mk.addTo(map); vehicles[r.id] = { m: mk, r: r, mode: "" };
    });
    var fit = function () { if (bounds.isValid()) map.fitBounds(bounds, { padding: [28, 28] }); else map.setView([46.6, 2.4], 6); };
    fit(); setTimeout(function () { map.invalidateSize(); fit(); }, 60);
    drawRoutes();
  }
  function drawRoutes() {
    if (REDUCED) return;
    var ids = Object.keys(routeLayers), stagger = Math.min(40, 1400 / Math.max(1, ids.length));
    ids.forEach(function (id, i) {
      var p = routeLayers[id]._path; if (!p || !p.getTotalLength) return;
      var len = p.getTotalLength();
      p.style.strokeDasharray = len + " " + len; p.style.strokeDashoffset = len;
      p.getBoundingClientRect();
      p.style.transition = "stroke-dashoffset 1.6s cubic-bezier(.4,0,.2,1) " + (i * stagger) + "ms";
      p.style.strokeDashoffset = "0";
      setTimeout(function () { p.style.strokeDasharray = ""; p.style.strokeDashoffset = ""; p.style.transition = ""; }, 1700 + i * stagger);
    });
    map.once("zoomstart", function () { ids.forEach(function (id) { var p = routeLayers[id]._path; if (p) { p.style.strokeDasharray = ""; p.style.strokeDashoffset = ""; p.style.transition = ""; } }); });
  }
  function visible(r) { return !S.hidden[r.group]; }
  function applyVisibility() {
    D.resources.forEach(function (r) {
      var on = visible(r);
      if (routeLayers[r.id]) { if (on) routeLayers[r.id].addTo(map); else routeLayers[r.id].remove(); }
      if (vehicles[r.id]) { if (on) vehicles[r.id].m.addTo(map); else vehicles[r.id].m.remove(); }
      resItems[r.id].li.hidden = !on;
    });
    visitMarks.forEach(function (v) { if (visible(v.r)) v.m.addTo(map); else v.m.remove(); });
    depotMarks.forEach(function (d) { if (S.hidden[d.group]) d.m.remove(); else d.m.addTo(map); });
    if (ganttBuilt) ganttRows.forEach(function (g) { g.row.hidden = !visible(g.r); });
  }
  function select(id) {
    S.sel = id;
    Object.keys(resItems).forEach(function (k) { resItems[k].b.setAttribute("aria-pressed", k === id ? "true" : "false"); });
    Object.keys(routeLayers).forEach(function (k) {
      routeLayers[k].setStyle({ opacity: !id || k === id ? 0.85 : 0.1, weight: k === id ? 4 : 2.5 });
      if (k === id) routeLayers[k].bringToFront();
    });
    Object.keys(vehicles).forEach(function (k) {
      var n = vehicles[k].m.getElement(); if (n) n.firstChild.classList.toggle("dim", !!id && k !== id);
    });
    visitMarks.forEach(function (v) { v.state = ""; });
    updateMap(true);
    if (id && routeLayers[id]) map.fitBounds(routeLayers[id].getBounds(), { padding: [40, 40], maxZoom: 14 });
    if (ganttBuilt) ganttRows.forEach(function (g) { g.row.classList.toggle("sel", g.r.id === id); g.row.classList.toggle("dim", !!id && g.r.id !== id); });
    if (id && S.tab !== "map" && resItems[id]) resItems[id].b.scrollIntoView({ block: "nearest" });
  }
  function updateMap() {
    if (!map) return;
    var t = S.t;
    visitMarks.forEach(function (v) {
      var st = t >= v.s[2] ? "done" : t >= v.s[1] ? "now" : "todo";
      if (st !== v.state) { v.state = st; v.m.setStyle(visitStyle(v, st)); if (st === "now") v.m.bringToFront(); }
    });
    Object.keys(vehicles).forEach(function (k) {
      var V = vehicles[k], w = where(V.r, t);
      if (w.p) V.m.setLatLng(w.p);
      if (w.mode !== V.mode) { V.mode = w.mode; var n = V.m.getElement(); if (n) n.firstChild.classList.toggle("on-visit", w.mode === "visit"); }
    });
  }

  /* ---------- frise de relecture ---------- */
  var actPts = [];
  function ribbon() {
    var n = 240, max = 1;
    for (var i = 0; i <= n; i++) { var t = posToTime(i / n), a = activityAt(t); actPts.push([i / n, a, t]); max = Math.max(max, a); }
    var d = "M0,100 " + actPts.map(function (p) { return "L" + (p[0] * 1000).toFixed(1) + "," + (100 - 92 * p[1] / max).toFixed(1); }).join(" ") + " L1000,100 Z";
    var svg = $("activity"); svg.setAttribute("viewBox", "0 0 1000 100");
    svg.innerHTML = '<defs><clipPath id="past"><rect id="past-rect" x="0" y="0" width="0" height="100"/></clipPath></defs>' +
      '<path d="' + d + '"/><path class="past" clip-path="url(#past)" d="' + d + '"/>';
    var ticks = $("ticks"), px = ticks.clientWidth || 800, perTick = segTotal / Math.max(1, px / 56);
    var step = [60, 120, 180, 240, 360, 720].filter(function (x) { return x >= perTick; })[0] || 720;
    segs.forEach(function (s, i) {
      if (segs.length > 1) { var dl = el("span", { class: "day", style: "left:" + (100 * s.off / segTotal) + "%" }, D.days[s.day] ? D.days[s.day].label : ""); ticks.appendChild(dl); }
      for (var t = Math.ceil(s.a / step) * step; t < s.b; t += step) {
        var x = 100 * (s.off + t - s.a) / segTotal;
        if (segs.length > 1 && (x - 100 * s.off / segTotal < 6 || 100 * (s.off + s.b - s.a) / segTotal - x < 3)) continue;
        ticks.appendChild(el("span", { style: "left:" + x + "%" }, hhmm(t).replace(":00", " h")));
      }
    });
    var scrub = $("scrub");
    scrub.addEventListener("input", function () { pause(); setTime(posToTime(scrub.value / 1000)); });
    $("play").addEventListener("click", function () { S.playing ? pause() : play(); });
    Array.prototype.forEach.call(document.querySelectorAll(".speed button"), function (b) {
      b.addEventListener("click", function () {
        S.speed = +b.dataset.speed;
        Array.prototype.forEach.call(document.querySelectorAll(".speed button"), function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      });
    });
    document.addEventListener("keydown", function (e) {
      if (e.target && /INPUT|BUTTON|TEXTAREA|SELECT/.test(e.target.tagName) && e.target.id !== "scrub") return;
      if (e.code === "Space") { e.preventDefault(); S.playing ? pause() : play(); }
    });
  }
  function setTime(t) {
    S.t = t;
    var p = timeToPos(t);
    $("scrub").value = Math.round(p * 1000);
    var r = $("past-rect"); if (r) r.setAttribute("width", (p * 1000).toFixed(1));
    $("clock-time").textContent = hhmm(t);
    $("clock-day").textContent = dayLabel(t);
    $("scrub").setAttribute("aria-valuetext", dayLabel(t) + " " + hhmm(t));
    updateMap();
    if (ganttBuilt) ganttNow();
  }
  var raf = 0, last = 0;
  function play() {
    if (timeToPos(S.t) >= 0.999) setTime(segs[0].a);
    S.playing = true; $("play").setAttribute("aria-label", "Mettre en pause");
    $("play-icon").setAttribute("d", "M7 5h4v14H7zM13 5h4v14h-4z");
    last = performance.now(); raf = requestAnimationFrame(tick);
  }
  function pause() {
    S.playing = false; cancelAnimationFrame(raf);
    $("play").setAttribute("aria-label", "Lire la journée"); $("play-icon").setAttribute("d", "M8 5v14l11-7z");
  }
  function tick(now) {
    var dt = Math.min(0.1, (now - last) / 1000); last = now;
    var p = timeToPos(S.t), np = Math.min(1, p + S.speed * dt / segTotal);
    setTime(posToTime(np));
    if (np >= 1) { pause(); return; }
    raf = requestAnimationFrame(tick);
  }

  /* ---------- planning ---------- */
  var ganttBuilt = false, ganttRows = [], gW = 0, LAB = 132, nowLine;
  function gx(t) { return LAB + timeToPos(t) * gW; }
  function buildGantt() {
    ganttBuilt = true;
    var box = $("gantt");
    gW = Math.max(box.clientWidth - LAB - 16, segTotal * (segs.length > 1 ? 1.1 : 1.5));
    var grid = el("div", { class: "g-grid", style: "width:" + (LAB + gW + 8) + "px" });
    var head = el("div", { class: "g-head" }); head.appendChild(el("div", { class: "lab" }));
    segs.forEach(function (s) {
      if (segs.length > 1) head.appendChild(el("div", { class: "g-day", style: "left:" + gx(s.a) + "px" }, D.days[s.day] ? D.days[s.day].label : ""));
      for (var t = Math.ceil(s.a / 60) * 60; t < s.b; t += 60) head.appendChild(el("div", { class: "g-tick", style: "left:" + gx(t) + "px" }, hhmm(t).slice(0, 2) + " h"));
    });
    grid.appendChild(head);
    D.resources.forEach(function (r) {
      var row = el("div", { class: "g-row", style: "--c:" + r.color });
      var lab = el("div", { class: "lab", tabindex: "0", role: "button", "aria-label": "Isoler " + r.id });
      lab.appendChild(el("i")); lab.appendChild(document.createTextNode(r.id));
      lab.addEventListener("click", function () { select(S.sel === r.id ? null : r.id); });
      lab.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(S.sel === r.id ? null : r.id); } });
      row.appendChild(lab);
      var frag = document.createDocumentFragment();
      r.shifts.forEach(function (s) { frag.appendChild(el("div", { class: "g-shift", style: "left:" + gx(s[0]) + "px;width:" + Math.max(1, gx(s[1]) - gx(s[0])) + "px" })); });
      r.steps.forEach(function (s, i) {
        var x = gx(s[1]), w = Math.max(s[0] === "v" ? 2 : 1, gx(s[2]) - x);
        var cls = s[0] === "v" ? "g-visit" + (s[5] ? " late" : "") + (s[6] && s[6] !== "normal" && s[6] !== "low" ? " prio" : "") : s[0] === "t" ? "g-travel" : "g-break";
        frag.appendChild(el("div", { class: cls, style: "left:" + x + "px;width:" + w + "px", "data-r": r.id, "data-i": i }));
      });
      row.appendChild(frag);
      grid.appendChild(row); ganttRows.push({ row: row, r: r });
    });
    nowLine = el("div", { class: "g-now" }); grid.appendChild(nowLine);
    box.appendChild(grid);
    grid.addEventListener("mousemove", ganttTip); grid.addEventListener("mouseleave", hideTip);
    applyVisibility(); select(S.sel); ganttNow();
    var x = gx(S.t) - box.clientWidth / 2; box.scrollLeft = Math.max(0, x);
  }
  function ganttNow() { if (nowLine) nowLine.style.left = gx(S.t) + "px"; }
  var tip;
  function ganttTip(e) {
    var t = e.target, r = t.dataset && t.dataset.r;
    if (!r) return hideTip();
    var s = resById[r].steps[+t.dataset.i], html;
    if (s[0] === "v") html = "<b>" + s[4] + "</b><br>" + r + ", " + hhmm(s[1]) + " à " + hhmm(s[2]) +
      (s[7] != null ? "<br>Créneau " + hhmm(s[7]) + " à " + hhmm(s[8] != null ? s[8] : s[7]) : "") +
      (s[6] && s[6] !== "normal" ? "<br>Priorité : " + s[6] : "") + (s[5] ? '<br><span class="late">Arrivée en retard</span>' : "");
    else if (s[0] === "t") html = "<b>Trajet</b><br>" + r + ", " + hhmm(s[1]) + " à " + hhmm(s[2]) + " (" + Math.round(s[2] - s[1]) + " min)";
    else html = "<b>Pause</b><br>" + r + ", " + hhmm(s[1]) + " à " + hhmm(s[2]);
    tip.innerHTML = html; tip.hidden = false;
    var x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8), y = e.clientY + 16;
    if (y + tip.offsetHeight > window.innerHeight - 8) y = e.clientY - tip.offsetHeight - 12;
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  function hideTip() { if (tip) tip.hidden = true; }

  /* ---------- analyse ---------- */
  var statsBuilt = false;
  var valueLabels = {
    id: "valueLabels",
    afterDatasetsDraw: function (chart, args, opts) {
      if (!opts || !opts.enabled) return;
      var ctx = chart.ctx; ctx.save(); ctx.font = "600 12px 'IBM Plex Sans', sans-serif"; ctx.fillStyle = C.ink; ctx.textBaseline = "middle";
      chart.getDatasetMeta(0).data.forEach(function (bar, i) {
        var v = chart.data.datasets[0].data[i]; if (v == null) return;
        ctx.fillText(NF.format(v) + (opts.suffix ? opts.suffix(i, v) : ""), bar.x + 6, bar.y);
      });
      ctx.restore();
    }
  };
  function wrapLabel(t) {
    var out = [], line = "";
    String(t).split(" ").forEach(function (w) { if ((line + " " + w).trim().length > 24 && line) { out.push(line); line = w; } else line = (line + " " + w).trim(); });
    if (line) out.push(line);
    return out.length > 1 ? out : t;
  }
  function buildStats() {
    statsBuilt = true;
    if (!window.Chart) return;
    Chart.defaults.font.family = "'IBM Plex Sans', system-ui, sans-serif";
    Chart.defaults.font.size = 12;
    Chart.defaults.color = C.ink2;
    Chart.defaults.locale = "fr-FR";
    Chart.defaults.animation = REDUCED ? false : { duration: 1100, easing: "easeOutQuart" };
    var grid = { color: "#eef1f5" }, k = D.kpis;
    var tipCfg = { backgroundColor: C.ink, padding: 10, cornerRadius: 8, titleFont: { weight: "600" }, displayColors: false };

    var pts = [];
    segs.forEach(function (s) { for (var t = s.a; t <= s.b; t += 10) pts.push({ t: t, n: activityAt(t) }); });
    new Chart($("c-activity"), {
      type: "line",
      data: { labels: pts.map(function (p) { return (segs.length > 1 ? dayLabel(p.t).split(" ")[0] + " " : "") + hhmm(p.t); }),
              datasets: [{ label: "Ressources en intervention", data: pts.map(function (p) { return p.n; }), borderColor: C.ink, borderWidth: 2,
                           backgroundColor: "rgba(20,33,61,.10)", fill: true, pointRadius: 0, pointHoverRadius: 4, tension: 0.25 }] },
      options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
                 plugins: { legend: { display: false }, tooltip: Object.assign({}, tipCfg, { callbacks: { label: function (c) { return plural(c.parsed.y, "ressource en intervention", "ressources en intervention"); } } }) },
                 scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 12, maxRotation: 0 } }, y: { beginAtZero: true, grid: grid, ticks: { precision: 0 } } } }
    });

    var onTime = k.allocated - (k.late || 0), un = k.submitted - k.allocated;
    new Chart($("c-punct"), {
      type: "bar",
      data: { labels: ["À l'heure", "En retard", "Non planifiées"],
              datasets: [{ data: [onTime, k.late || 0, un], backgroundColor: [C.good, C.late, C.un], borderRadius: 4, barThickness: 22 }] },
      options: { indexAxis: "y", maintainAspectRatio: false, layout: { padding: { right: 96 } },
                 plugins: { legend: { display: false }, tooltip: tipCfg,
                            valueLabels: { enabled: true, suffix: function (i, v) { return " (" + (k.submitted ? Math.round(100 * v / k.submitted) : 0) + " %)"; } } },
                 scales: { x: { beginAtZero: true, grid: grid, ticks: { precision: 0 } }, y: { grid: { display: false }, ticks: { color: C.ink, font: { weight: "500" } } } } },
      plugins: [valueLabels]
    });

    var reasons = {};
    D.unallocated.forEach(function (u) { reasons[u.reason] = (reasons[u.reason] || 0) + 1; });
    var rk = Object.keys(reasons).sort(function (a, b) { return reasons[b] - reasons[a]; });
    if (!rk.length) {
      var fig = $("fig-reasons"); fig.querySelector(".cbox").remove();
      fig.appendChild(el("p", { style: "margin:24px 0;color:" + C.ink2 }, "Toutes les interventions demandées ont trouvé une place dans le plan."));
    } else {
      new Chart($("c-reasons"), {
        type: "bar",
        data: { labels: rk.map(wrapLabel), datasets: [{ data: rk.map(function (x) { return reasons[x]; }), backgroundColor: C.un, borderRadius: 4, barThickness: 18 }] },
        options: { indexAxis: "y", maintainAspectRatio: false, layout: { padding: { right: 40 } },
                   plugins: { legend: { display: false }, tooltip: tipCfg, valueLabels: { enabled: true } },
                   scales: { x: { beginAtZero: true, grid: grid, ticks: { precision: 0 } }, y: { grid: { display: false }, ticks: { color: C.ink } } } },
        plugins: [valueLabels]
      });
    }

    var rs = D.resources.slice().sort(function (a, b) { return (b.work + b.travel) - (a.work + a.travel); });
    $("load-box").style.height = Math.max(200, rs.length * 18 + 60) + "px";
    new Chart($("c-load"), {
      type: "bar",
      data: { labels: rs.map(function (r) { return r.id; }),
              datasets: [{ label: "Sur place", data: rs.map(function (r) { return +(r.work / 60).toFixed(2); }), backgroundColor: rs.map(function (r) { return r.color; }), borderRadius: 0, barPercentage: 0.8 },
                         { label: "Trajet", data: rs.map(function (r) { return +(r.travel / 60).toFixed(2); }), backgroundColor: C.travel, borderRadius: { topRight: 4, bottomRight: 4 }, barPercentage: 0.8 }] },
      options: { indexAxis: "y", maintainAspectRatio: false,
                 animation: REDUCED ? false : { duration: 900, delay: function (c) { return c.type === "data" ? c.dataIndex * 18 + c.datasetIndex * 250 : 0; } },
                 plugins: { legend: { position: "top", align: "start", labels: { boxWidth: 12, boxHeight: 12, color: C.ink,
                              generateLabels: function () { return [{ text: "Temps sur place (couleur de l'agence ou de la ressource)", fillStyle: C.ink3, strokeStyle: C.ink3, lineWidth: 0 }, { text: "Temps de trajet", fillStyle: C.travel, strokeStyle: C.travel, lineWidth: 0 }]; } } },
                            tooltip: Object.assign({}, tipCfg, { displayColors: false, callbacks: { label: function (c) { return c.dataset.label + " : " + NF1.format(c.parsed.x) + " h"; } } }) },
                 scales: { x: { stacked: true, beginAtZero: true, grid: grid, title: { display: true, text: "heures", color: C.ink2 } },
                           y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false, font: { family: "'IBM Plex Sans Condensed', sans-serif", size: 11 } } } } }
    });
    table();
  }
  function table() {
    var cols = [["Ressource", function (r) { return r.id; }], ["Interventions", function (r) { return r.jobs; }], ["Retards", function (r) { return r.late; }],
                ["Sur place (h)", function (r) { return r.work / 60; }], ["Trajet (h)", function (r) { return r.travel / 60; }], ["Km", function (r) { return r.km; }]];
    if (D.color_by === "group") cols.splice(1, 0, ["Agence", function (r) { var g = D.groups.filter(function (x) { return x.id === r.group; })[0]; return g ? g.label : ""; }]);
    var sort = { i: 2 + (D.color_by === "group" ? 1 : 0) - 1, dir: -1 };
    var wrap = $("res-table");
    function draw() {
      var rows = D.resources.slice().sort(function (a, b) { var x = cols[sort.i][1](a), y = cols[sort.i][1](b); return (x > y ? 1 : x < y ? -1 : 0) * sort.dir; });
      var t = el("table"), th = el("tr");
      cols.forEach(function (c, i) {
        var h = el("th", { scope: "col", tabindex: "0" }, c[0]);
        if (i === sort.i) h.setAttribute("aria-sort", sort.dir < 0 ? "descending" : "ascending");
        var go = function () { sort = { i: i, dir: sort.i === i ? -sort.dir : -1 }; draw(); };
        h.addEventListener("click", go); h.addEventListener("keydown", function (e) { if (e.key === "Enter") go(); });
        th.appendChild(h);
      });
      var thead = el("thead"); thead.appendChild(th); t.appendChild(thead);
      var tb = el("tbody");
      rows.forEach(function (r) {
        var tr = el("tr");
        cols.forEach(function (c) { var v = c[1](r); tr.appendChild(el("td", null, typeof v === "number" ? NF1.format(Math.round(v * 10) / 10) : v)); });
        tb.appendChild(tr);
      });
      t.appendChild(tb); wrap.innerHTML = ""; wrap.appendChild(t);
    }
    draw();
  }

  /* ---------- aide : tout ce qu'il faut pour lire le plan sans personne à côté ---------- */
  function help() {
    var m = D.meta, k = D.kpis, sim = m.source === "sandbox", u = m.units || {};
    var R = u.resources || "ressources", J = u.jobs || "interventions";
    var groupTxt = D.color_by === "group" ? "Chaque couleur est une agence (ou un dépôt) : " + D.groups.map(function (g) { return '<span class="sw" style="background:' + g.color + '"></span>' + esc(g.label); }).join(", ") + "."
      : D.color_by === "resource" ? "Chaque couleur est une ressource." : "Toutes les tournées ont la même couleur ; cliquez sur une tournée pour l'isoler.";
    var h = [];
    h.push("<h3>D'où vient ce plan</h3>");
    if (sim) h.push('<p class="note"><b>Plan du simulateur local, pas de l\'API Nomadia.</b> Il sert à vérifier l\'affichage et les échanges sans clé ni crédit. Il ne cherche pas la meilleure solution : ne jugez pas la qualité du moteur sur cette page.</p>');
    else h.push("<p>La requête" + (m.payload_url ? ' (<a href="' + esc(m.payload_url) + '" target="_blank" rel="noopener">voir le fichier JSON envoyé</a>)' : "") +
      " a été envoyée à l'API Scheduler de Nomadia, sur l'environnement de test" + (m.computed_at ? ", le " + esc(m.computed_at) : "") +
      ". Tout ce que vous voyez (qui fait quoi, dans quel ordre, à quelle heure) est la réponse de l'API, sans retouche. Les clients, adresses et " + esc(R) + " sont fictifs mais réalistes.</p>");
    h.push("<p>En entrée : " + NF.format(m.volumetry.resources) + " " + esc(R) + " avec leurs horaires et compétences, " + NF.format(m.volumetry.jobs) + " " + esc(J) +
      " avec leur durée, leur créneau et leur priorité" + (m.goal ? ", et un objectif : " + esc(m.goal).toLowerCase() : "") + ". En sortie : les tournées, et pour chaque intervention non placée, la raison.</p>");
    h.push("<h3>Faut-il une clé API pour regarder ?</h3>");
    h.push('<p class="ok">Non. Consulter cette page est gratuit et ne demande aucune clé ni aucun compte.</p>');
    h.push("<p>Une clé n'est utile que pour calculer <i>vos</i> plans avec <i>vos</i> données : c'est la clé de l'environnement de test, à créer sur le " +
      '<a href="https://scheduler-api-test.nomadia-app.com/dashboard/cles-api" target="_blank" rel="noopener">portail des clés Nomadia</a>. ' +
      "Si la carte affiche « API KEY REQUIRED », ce n'est pas Nomadia : votre navigateur montre une ancienne version de la page, rechargez-la (Ctrl + Maj + R, ou Cmd + Maj + R sur Mac).</p>");
    h.push("<h3>La carte</h3><ul><li>" + groupTxt + "</li>" +
      "<li>Rond blanc cerclé : intervention à venir. Rond plein : intervention terminée. Contour rouge : arrivée en retard. Rond gris en pointillés : intervention que l'API n'a pas pu placer.</li>" +
      "<li>Carré foncé : point de départ (agence, dépôt, hub). Point qui se déplace : une ressource, à l'heure affichée en bas ; il pulse quand elle est en intervention.</li>" +
      "<li>Les traits relient les arrêts dans l'ordre, en ligne droite : ce n'est pas l'itinéraire routier. Les temps et distances, eux, viennent de l'API.</li>" +
      "<li>Cliquez sur une tournée (ou sur son nom à gauche) pour l'isoler ; cliquez encore pour tout revoir. Les pastilles d'agence masquent ou affichent une agence.</li></ul>");
    h.push("<h3>La frise du bas</h3><ul><li>▶ rejoue la journée ; trois vitesses. Vous pouvez aussi glisser le curseur, ou appuyer sur Espace.</li>" +
      "<li>La courbe montre combien de " + esc(R) + " sont en intervention à chaque instant ; la partie ambrée est le temps déjà écoulé.</li>" +
      (D.days.length > 1 ? "<li>Sur plusieurs jours, la nuit est sautée : on passe directement au matin suivant.</li>" : "") + "</ul>");
    h.push("<h3>L'onglet Planning</h3><ul><li>Une ligne par ressource, le temps de gauche à droite. Fond gris : ses horaires de travail.</li>" +
      "<li>Bloc de couleur : une intervention (survolez-le pour le détail). Bordure foncée à gauche : intervention prioritaire. Bloc blanc à contour rouge : arrivée en retard.</li>" +
      "<li>Trait fin : trajet. Hachures : pause. Trait ambré vertical : l'heure de la frise.</li></ul>");
    h.push("<h3>L'onglet Analyse</h3><ul><li>Activité au fil de la journée, ponctualité, raisons des interventions non placées et charge de chaque ressource (sur place et en trajet).</li>" +
      "<li>« Voir les chiffres par ressource » ouvre le tableau complet, triable en cliquant sur les titres de colonnes.</li></ul>");
    h.push("<h3>Les indicateurs à gauche</h3><dl>" +
      "<dt>Planifiées</dt><dd>Interventions placées dans une tournée, sur le total demandé.</dd>" +
      "<dt>Mobilisées</dt><dd>Ressources qui ont au moins une intervention, sur le total disponible.</dd>" +
      "<dt>Km</dt><dd>Distance totale des trajets, calculée par l'API.</dd>" +
      "<dt>Heures</dt><dd>Temps de trajet, comparé au temps passé chez les clients.</dd>" +
      "<dt>Retards</dt><dd>Interventions qui commencent après l'heure limite promise au client.</dd>" +
      "<dt>Crédits</dt><dd>Ce que l'appel a coûté sur le compte de test : 5 + ressources × interventions planifiées" + (k.credits != null ? " (ici " + NF.format(k.credits) + ")" : "") + ". Une erreur ne coûte rien, et regarder cette page non plus.</dd></dl>");
    var un = k.submitted - k.allocated;
    h.push("<h3>Pourquoi certaines interventions ne sont pas planifiées ?</h3>");
    h.push(un > 0 ? "<p>Ici, " + NF.format(un) + " sur " + NF.format(k.submitted) + ". L'API donne la raison de chacune (onglet Analyse). Le plus souvent : pas assez de temps dans la journée, toutes les ressources compétentes sont déjà pleines, ou aucune n'a la compétence demandée. Ce n'est pas une panne : c'est l'information qui dit s'il faut plus de " + esc(R) + ", des créneaux plus larges ou une autre répartition.</p>"
      : "<p>Ici, toutes les interventions demandées ont trouvé une place.</p>");
    h.push("<h3>Essayer avec vos propres données</h3><p>Le <a href=\"https://github.com/bicher20/FSM-API-Copilote\" target=\"_blank\" rel=\"noopener\">copilote d'intégration</a> transforme un fichier Excel ou CSV (interventions et techniciens) en requête valide, montre le coût avant l'appel, puis trace le plan comme ici. Contact : Marouane Bicher, <a href=\"mailto:marouane.bicher@nomadia.com\">marouane.bicher@nomadia.com</a>, +33 7 80 90 16 25.</p>");
    $("help-body").innerHTML = h.join("");
    var dlg = $("help");
    $("help-open").addEventListener("click", function () { pause(); if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", ""); });
    $("help-close").addEventListener("click", function () { dlg.close ? dlg.close() : dlg.removeAttribute("open"); });
    dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });
  }

  /* ---------- onglets ---------- */
  function tabs() {
    var map_ = { map: "view-map", gantt: "view-gantt", stats: "view-stats" };
    var order = ["map", "gantt", "stats"];
    function show(name) {
      S.tab = name;
      order.forEach(function (n) {
        $("tab-" + n).setAttribute("aria-selected", n === name ? "true" : "false");
        $("tab-" + n).tabIndex = n === name ? 0 : -1;
        $(map_[n]).hidden = n !== name;
      });
      if (name === "map" && map) map.invalidateSize();
      if (name === "gantt" && !ganttBuilt) buildGantt();
      if (name === "stats" && !statsBuilt) buildStats();
    }
    order.forEach(function (n, i) {
      var b = $("tab-" + n);
      b.addEventListener("click", function () { show(n); });
      b.addEventListener("keydown", function (e) {
        var d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (d) { var nx = order[(i + d + 3) % 3]; show(nx); $("tab-" + nx).focus(); }
      });
    });
    var h = (location.hash || "").slice(1);
    if (map_[h]) show(h);
  }

  function start(data) {
    D = data;
    tip = $("tip");
    document.title = D.meta.title || document.title;
    $("title").textContent = D.meta.title || $("title").textContent;
    buildSegments();
    header(); kpis(); groupsUI(); resList();
    if (window.L) buildMap(); else $("map").textContent = "La carte n'a pas pu se charger (Leaflet indisponible).";
    ribbon(); tabs(); help();
    setTime(segs[0].a);
    $("app").removeAttribute("aria-busy");
    if (!REDUCED && S.tab === "map") setTimeout(function () { if (!S.playing && timeToPos(S.t) < 0.01) play(); }, 1500);
  }
  function boot() {
    if (window.NOMADIA_PLAN) return start(window.NOMADIA_PLAN);
    if (window.NOMADIA_PLAN_URL) {
      fetch(window.NOMADIA_PLAN_URL).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(start)
        .catch(function (e) { $("title").textContent = "Le plan n'a pas pu être chargé (" + e.message + "). Rechargez la page."; });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
