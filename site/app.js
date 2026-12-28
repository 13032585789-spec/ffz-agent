(function () {
  const S = window.FFZ_SITE || {};
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const QS = ["q1", "q2", "q3", "q4", "q5", "q6", "q7"];
  const QN = { q1: "Extraction", q2: "Electricity", q3: "Heating", q4: "Appliances", q5: "Vehicles", q6: "Cooking", q7: "Backup" };
  const chip = (a) => `<span class="chip ${["No", "Partly", "Yes"].includes(a) ? "a-" + a : "a-unk"}">${esc(a || "?")}</span>`;
  const statusTag = (s) => `<span class="status s-${esc((s || "").replace(/\s/g, ""))}">${esc(s)}</span>`;
  let D = { candidates: [], evidence: [], searchlog: [], meta: {}, runs: [] };
  let sortKey = "answered_no", sortDir = -1;

  document.title = S.title || document.title;
  $("#title").textContent = S.title || "Fossil Free Zones";
  $("#org").textContent = S.org || "";

  async function get(name, fallback) {
    try { const r = await fetch(`data/${name}.json?v=${Date.now()}`); return r.ok ? r.json() : fallback; }
    catch { return fallback; }
  }

  async function load() {
    const [c, e, l, m, r] = await Promise.all([get("candidates", []), get("evidence", []), get("searchlog", []), get("meta", {}), get("runs", [])]);
    D = { candidates: c, evidence: e, searchlog: l, meta: m, runs: r };
    renderHeader(); renderOverview(); fillFilters(); renderTable(); renderLog(); renderMap();
  }

  function renderHeader() {
    const last = D.runs[D.runs.length - 1];
    const upd = D.meta.updated ? new Date(D.meta.updated).toLocaleString() : "–";
    $("#lastrun").innerHTML = last
      ? `Last run ${esc(last.date)}: <b class="${last.status === "ok" ? "ok" : "bad"}">${esc(last.status)}</b>, +${last.new_candidates.length} candidates<br>Data updated ${esc(upd)}`
      : `Data updated ${esc(upd)}`;
    $("#foot").innerHTML = `Data from the team's candidate sheet. Every candidate needs checking with the place before it is listed as a Fossil Free Zone.` +
      (S.sheetUrl ? ` · <a href="${esc(S.sheetUrl)}" target="_blank" rel="noopener">Open the sheet</a>` : "");
  }

  function bars(el, pairs) {
    const max = Math.max(1, ...pairs.map((p) => p[1]));
    el.innerHTML = `<div class="bars">${pairs.map(([k, v]) =>
      `<div class="bar"><span>${esc(k)}</span><div class="t"><i style="width:${(100 * v) / max}%"></i></div><span class="n">${v}</span></div>`).join("")}</div>`;
  }

  function renderOverview() {
    const c = D.candidates;
    const by = (f) => c.reduce((m, x) => ((m[f(x)] = (m[f(x)] || 0) + 1), m), {});
    const st = by((x) => x.status);
    const kpi = (v, l) => `<div class="kpi"><div class="v">${v}</div><div class="l">${l}</div></div>`;
    $("#kpis").innerHTML = [
      kpi(c.length, "candidates"),
      kpi(c.filter((x) => x.track === "A: small zone").length, "small zones (track A)"),
      kpi(st["Confirmed"] || 0, "confirmed"),
      kpi(c.filter((x) => x.evidence_rows).length, "with evidence rows"),
      kpi(D.searchlog.length, "search rounds"),
    ].join("");
    bars($("#chart-rounds"), D.searchlog.map((s) => [`${s.date} (R${s.round})`, s.new_rows]));
    bars($("#chart-types"), Object.entries(by((x) => x.type)).sort((a, b) => b[1] - a[1]).slice(0, 12));
    const top = c.filter((x) => x.track === "A: small zone").sort((a, b) => b.answered_no - a.answered_no || a.unknown - b.unknown).slice(0, 8);
    $("#top").innerHTML = `<table><tbody>${top.map((x) => rowHtml(x)).join("")}</tbody></table>`;
    bindRows($("#top"));
  }

  function fillFilters() {
    const opts = (sel, vals) => { const el = $(sel); [...new Set(vals)].filter(Boolean).sort().forEach((v) => el.insertAdjacentHTML("beforeend", `<option>${esc(v)}</option>`)); };
    opts("#f-region", D.candidates.map((x) => x.region));
    opts("#f-type", D.candidates.map((x) => x.type));
    opts("#f-status", D.candidates.map((x) => x.status));
    opts("#m-type", D.candidates.map((x) => x.type));
    opts("#m-status", D.candidates.map((x) => x.status));
  }

  function rowHtml(x) {
    return `<tr data-row="${x.row}"><td class="name">${esc(x.candidate)}<small>${esc(x.place)}</small></td>
      <td>${esc(x.type)}</td><td>${statusTag(x.status)}</td>${QS.map((q) => `<td>${chip(x[q])}</td>`).join("")}
      <td>${x.answered_no}/7</td><td>${x.evidence_rows}</td><td>${x.round ?? ""}</td></tr>`;
  }

  function renderTable() {
    const q = $("#q").value.trim().toLowerCase();
    const f = { region: $("#f-region").value, type: $("#f-type").value, status: $("#f-status").value, track: $("#f-track").value };
    let rows = D.candidates.filter((x) =>
      (!q || (x.candidate + " " + x.place + " " + x.summary).toLowerCase().includes(q)) &&
      Object.entries(f).every(([k, v]) => !v || x[k] === v));
    rows.sort((a, b) => { const A = a[sortKey], B = b[sortKey]; return (A > B ? 1 : A < B ? -1 : 0) * sortDir; });
    $("#count").textContent = `${rows.length} of ${D.candidates.length}`;
    $("#table tbody").innerHTML = rows.map(rowHtml).join("");
    bindRows($("#table"));
  }

  function bindRows(root) {
    root.querySelectorAll("tr[data-row]").forEach((tr) => tr.addEventListener("click", () => openDetail(+tr.dataset.row)));
  }

  function openDetail(row) {
    const x = D.candidates.find((c) => c.row === row); if (!x) return;
    const ev = D.evidence.filter((e) => e.candidate === x.candidate);
    const src = (l, u) => (u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(l || "source")}</a>` : esc(l));
    const verify = S.verifyUrl ? `<a class="btn" href="${esc(S.verifyUrl)}?candidate=${encodeURIComponent(x.candidate)}" target="_blank" rel="noopener">Verify or update</a> ` : "";
    $("#detail-body").innerHTML = `
      <h2>${esc(x.candidate)}</h2>
      <p class="muted">${esc(x.place)} · ${esc(x.type)} · ${esc(x.region)} · round ${esc(x.round)} (${esc(x.added)})</p>
      <p>${statusTag(x.status)} <b>${esc(x.category || "No category yet")}</b></p>
      <div class="qgrid">${QS.map((q) => `<div>${chip(x[q])}<br>${q.toUpperCase()} ${QN[q]}</div>`).join("")}</div>
      <p>${esc(x.summary)}</p>
      <p><b>Still to ask:</b> ${esc(x.still_to_ask || "–")}</p>
      <p><b>Sources:</b> ${src(x.source1, x.url1)}${x.source2 ? " · " + src(x.source2, x.url2) : ""}</p>
      <p>${verify}</p>
      <h3>Evidence (${ev.length})</h3>
      ${ev.length ? ev.map((e) => `<div class="ev">
          <b>${esc(e.question)}</b> ${e.fuel !== "All" ? esc(e.fuel) : ""} ${chip(e.answer)} <span class="lvl lvl-${esc((e.level || "D")[0])}">${esc(e.level)}</span>
          ${e.checked ? ' <span class="chip a-No">checked</span>' : ""}
          <div>${esc(e.excerpt)}</div>
          <div class="meta">${src(e.source, e.url)} · ${esc(e.by)} · ${esc(e.date)}${e.query ? " · query: " + esc(e.query) : ""}</div>
          ${e.note ? `<div class="meta">${esc(e.note)}</div>` : ""}
        </div>`).join("") : '<p class="muted">No evidence rows yet. The daily run fills these in.</p>'}`;
    $("#detail").hidden = false;
  }

  const STATUS_COLOR = { "To verify": "#c98a12", Contacted: "#2f62a8", Confirmed: "#1f8a4c", "Not eligible": "#b23a2a" };
  let map, layer;
  function renderMap() {
    if (!window.L) { $("#map").innerHTML = '<p class="muted" style="padding:20px">The map library could not load.</p>'; return; }
    if (!map) {
      map = L.map("map", { worldCopyJump: true }).setView([34.5, 104], 4);
      L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
        maxZoom: 18, subdomains: "abcd",
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>',
      }).addTo(map);
      layer = L.layerGroup().addTo(map);
      $("#legend").innerHTML = Object.entries(STATUS_COLOR).map(([k, c]) => `<div><i style="background:${c}"></i>${k}</div>`).join("") +
        '<div><i class="ring"></i>approximate location</div><div class="muted">Bigger dot = more answers No</div>';
    }
    const f = { type: $("#m-type").value, status: $("#m-status").value, track: $("#m-track").value };
    const rows = D.candidates.filter((x) => Object.entries(f).every(([k, v]) => !v || x[k] === v));
    layer.clearLayers();
    let placed = 0, approx = 0;
    const seen = {};
    rows.forEach((x) => {
      if (x.lat == null || x.lng == null) return;
      placed++;
      const rough = x.precision === "province" || x.precision === "area";
      if (rough) approx++;
      // spread markers that share a point (e.g. several places with only a province)
      const k = x.lat.toFixed(2) + "," + x.lng.toFixed(2); const n = (seen[k] = (seen[k] || 0) + 1) - 1;
      const ang = n * 2.4, r = n ? 0.25 + 0.08 * n : 0;
      const ll = [x.lat + r * Math.sin(ang), x.lng + r * Math.cos(ang)];
      const color = STATUS_COLOR[x.status] || "#777";
      const m = L.circleMarker(ll, {
        radius: 6 + 1.6 * (x.answered_no || 0), color, weight: rough ? 2 : 1, dashArray: rough ? "3 3" : null,
        fillColor: color, fillOpacity: rough ? 0.15 : 0.7,
      }).addTo(layer);
      m.bindPopup(`<b>${esc(x.candidate)}</b><br>${esc(x.place)} · ${esc(x.type)}<br>${statusTag(x.status)} ${x.answered_no}/7 No` +
        (rough ? '<br><span class="muted">Location approximate</span>' : "") +
        `<br><a class="btn" href="#" data-open="${x.row}">Details</a>`);
      m.on("popupopen", (e) => e.popup.getElement().querySelector("[data-open]").addEventListener("click", (ev) => { ev.preventDefault(); openDetail(x.row); }));
    });
    $("#m-count").textContent = `${placed} on the map (${approx} approximate)` + (rows.length - placed ? `, ${rows.length - placed} without a location` : "");
  }

  function renderLog() {
    const runs = [...D.runs].reverse();
    $("#runs").innerHTML = runs.length ? `<div class="loglist">${runs.map((r) => `<div class="row"><b>${esc(r.date)}</b> round ${r.round}: ${esc(r.status)} ·
        +${r.new_candidates.length} candidates · ${r.evidence_rows} evidence rows · backfilled ${r.backfilled.length}
        ${r.conflicts.length ? `<div class="muted">Conflicts: ${esc(r.conflicts.join("; "))}</div>` : ""}
        ${r.errors.length ? `<div class="muted">Problems: ${esc(r.errors.join("; "))}</div>` : ""}</div>`).join("")}</div>`
      : '<p class="muted">No runs from the website agent yet.</p>';
    $("#log").innerHTML = `<div class="loglist">${[...D.searchlog].reverse().map((s) => `<div class="row"><b>${esc(s.date)}</b> round ${s.round}: ${s.new_rows} new rows, ${s.queries} queries
      <div class="muted">${esc(s.queries_text)}</div>${s.next_ideas ? `<div class="muted">Next: ${esc(s.next_ideas)}</div>` : ""}</div>`).join("")}</div>`;
  }

  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("on", x === b));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("on", v.id === "view-" + b.dataset.view));
    if (b.dataset.view === "map" && map) setTimeout(() => map.invalidateSize(), 50);
  }));
  ["#q", "#f-region", "#f-type", "#f-status", "#f-track"].forEach((s) => $(s).addEventListener("input", renderTable));
  ["#m-type", "#m-status", "#m-track"].forEach((s) => $(s).addEventListener("input", renderMap));
  document.querySelectorAll("th[data-sort]").forEach((th) => th.addEventListener("click", () => {
    const k = th.dataset.sort; sortDir = sortKey === k ? -sortDir : -1; sortKey = k; renderTable();
  }));
  $("#close").addEventListener("click", () => ($("#detail").hidden = true));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#detail").hidden = true; });
  load();
})();
