/* Pass Open? web page. Talks to the API on AWS (API Gateway + Lambda). */
const API = (window.PASSOPEN_API || "").replace(/\/$/, "");
const TZ = "Asia/Kolkata";
const $ = (id) => document.getElementById(id);

const state = {
  mode: "demo",
  clock: "2026-12-28T11:30+05:30", // replay clock for the sample day
  trip: null,
  status: null,
  map: null,
  layers: null,
};

// ------------------------------------------------------------- helpers
const fmtTime = (iso) =>
  iso ? new Date(iso).toLocaleTimeString("en-IN", { timeZone: TZ, hour: "numeric", minute: "2-digit" }) : "";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function addMinutes(iso, min) {
  const d = new Date(new Date(iso).getTime() + min * 60000);
  const ist = new Date(d.getTime() + 330 * 60000).toISOString().slice(0, 16);
  return ist + "+05:30";
}
function clockAt(hhmm) {
  return `2026-12-28T${hhmm}+05:30`;
}

async function api(method, path, body = {}) {
  const payload = { mode: state.mode, ...(state.mode === "demo" ? { at: state.clock } : {}), ...body };
  let url = API + path;
  const opts = { method, headers: { "content-type": "application/json" } };
  if (method === "GET") url += "?" + new URLSearchParams(payload);
  else opts.body = JSON.stringify(payload);
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function toast(msg, ms = 3500) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), ms);
}

async function busy(btn, fn) {
  btn.disabled = true;
  btn.classList.add("spin");
  try {
    return await fn();
  } catch (e) {
    toast("⚠️ " + e.message);
  } finally {
    btn.disabled = false;
    btn.classList.remove("spin");
  }
}

// ---------------------------------------------------------------- map
function initMap() {
  state.map = L.map("map", { zoomControl: true, scrollWheelZoom: false }).setView([32.36, 77.16], 11);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 16,
    attribution: "© OpenStreetMap contributors",
  }).addTo(state.map);
  state.layers = L.layerGroup().addTo(state.map);
}

const COLORS = { open: "#12a150", closing: "#e08a00", restricted: "#e08a00", closed: "#d63333", stuck: "#d63333" };
const LABEL = { open: "Open", closing: "Rule starts later", restricted: "4×4 only", closed: "Closed", stuck: "Drivers stuck" };
function cpLabel(c) {
  const u = c.update;
  if (c.state === "closing" && u) return (u.status === "closed" ? "Closes at " : "4×4 only from ") + fmtTime(u.effective_from);
  return LABEL[c.state];
}

function drawMap(s) {
  if (!state.map) return;
  state.layers.clearLayers();
  const pts = s.checkpoints.map((c) => [c.lat, c.lon]);
  for (let i = 1; i < s.checkpoints.length; i++) {
    L.polyline([pts[i - 1], pts[i]], { color: COLORS[s.checkpoints[i].state], weight: 6, opacity: 0.8 }).addTo(state.layers);
  }
  s.checkpoints.forEach((c) => {
    L.circleMarker([c.lat, c.lon], { radius: 8, color: "#fff", weight: 2, fillColor: COLORS[c.state], fillOpacity: 1 })
      .bindTooltip(`${c.name}: ${cpLabel(c)}`)
      .addTo(state.layers);
  });
  s.reports.forEach((r) => {
    const icon = { clear: "☀️", snowing: "🌨️", slippery: "🧊", stuck: "🚫" }[r.kind];
    L.marker([r.lat, r.lon], { icon: L.divIcon({ html: `<span style="font-size:20px">${icon}</span>`, className: "", iconSize: [22, 22] }) })
      .bindTooltip(`${esc(r.scout)}: ${r.kind} at ${fmtTime(r.at)}`)
      .addTo(state.layers);
  });
  s.tripwires.forEach((t) => {
    L.circle([t.lat, t.lon], { radius: 2000, color: "#d63333", fillOpacity: 0.12 }).addTo(state.layers);
  });
  state.map.fitBounds(pts, { padding: [20, 20] });
}

// ------------------------------------------------------------- render
function renderStatus(s) {
  state.status = s;
  $("route-name").textContent = s.route;
  $("model-line").textContent = "AI: Strands Agents on " + s.model;
  $("clock").textContent = fmtTime(s.at);
  $("clock-label").textContent = state.mode === "demo" ? "Replay clock · 28 Dec" : "Now (IST)";

  if (!$("dest").options.length) {
    s.checkpoints.slice(1).forEach((c) => $("dest").add(new Option(c.name, c.id, false, c.id === "sissu")));
    s.checkpoints.forEach((c) => $("scout-cp").add(new Option(c.name, c.id, false, c.id === "solang")));
  }

  $("checkpoints").innerHTML = s.checkpoints
    .map((c) => `<li><span class="dot s-${c.state}"></span><b>${esc(c.name)}</b> <span class="muted">${cpLabel(c)}</span></li>`)
    .join("");

  const snow = s.heavy_snow ? `Heavy snow forecast near ${s.heavy_snow.name} from ${fmtTime(s.heavy_snow.at)}. ` : "No heavy snow in the forecast. ";
  $("forecast-line").textContent = s.forecast_updated ? `${snow}${s.forecast_source}, updated ${fmtTime(s.forecast_updated)}.` : "No forecast loaded yet.";

  $("tripwires").innerHTML = s.tripwires
    .map((t) => `<div class="tripwire">🚨 <b>Tripwire near ${esc(t.name)}</b>: ${t.drivers.length} drivers stuck since ${fmtTime(t.since)}. Everyone heading there is being warned, before any official update.</div>`)
    .join("");

  $("updates").innerHTML =
    s.updates
      .map(
        (u) => `<div class="update">
      <div class="meta">${esc(u.source)} · ${fmtTime(u.posted_at)}</div>
      <div><b>${esc(u.summary_en)}</b></div>
      <div class="facts"><span class="pill">${esc(u.status)}</span><span class="pill">${esc(u.vehicles)}</span>${u.effective_from ? `<span class="pill">from ${fmtTime(u.effective_from)}</span>` : ""}<span class="pill">${esc(u.checkpoints.length)} checkpoints</span></div>
      <div class="raw">"${esc(u.raw)}"</div>
      <div class="meta">Read by ${esc(u.parsed_by)}</div>
    </div>`
      )
      .join("") || `<p class="muted small">No official updates yet.</p>`;

  $("leaderboard").innerHTML =
    s.leaderboard.map((x) => `<li><b>${esc(x.name)}</b> · ${x.points} pts<span class="badges">${x.badges.map(esc).join(" · ")}</span></li>`).join("") ||
    `<li class="muted">No scouts yet. Be the first!</li>`;

  drawMap(s);
}

function renderVerdict(v, who) {
  const lang = $("lang").value;
  const el = $("verdict");
  el.className = "verdict " + v.verdict;
  const times = v.leave_dest_by
    ? `<div class="times">
        <div class="time"><span>Leave ${esc(v.dest_name)} by</span><b>${fmtTime(v.leave_dest_by)}</b></div>
        <div class="time"><span>Be back past ${esc(v.gate_name)} by</span><b>${fmtTime(v.back_past_gate_by)}</b></div>
      </div>`
    : "";
  const alt = v.alternative ? `<div class="alt">Safe today: ${esc(v.alternative.headline[lang] || v.alternative.headline.en)}</div>` : "";
  const canWatch = v.verdict !== "no_go";
  el.innerHTML = `
    ${who ? `<div class="muted small">${esc(who)}</div>` : ""}
    <div class="headline">${esc(v.headline[lang] || v.headline.en)}</div>
    ${times}
    <ul>${v.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
    ${alt}
    <div class="sources">Sources: ${v.sources.map(esc).join(" · ") || "none"}</div>
    ${canWatch && !state.trip ? `<div class="actions"><button id="btn-watch" class="primary">🔔 Watch my trip and warn me</button></div>` : ""}`;
  el.classList.remove("hidden");
  if (canWatch) $("btn-watch").onclick = (e) => busy(e.target, startTrip);
}

function renderTrip(t) {
  const el = $("trip");
  if (!t) return el.classList.add("hidden");
  el.className = "trip " + t.state;
  el.innerHTML = `<div class="muted small">Watching ${esc(t.family)}'s trip to ${esc(t.verdict.dest_name)} · left ${fmtTime(t.depart)}</div>
    <div class="msg">${esc(t.message)}</div>`;
  if (t.message.startsWith("🔔")) renderVerdict(t.verdict, `Updated for ${t.family}'s trip`);
  if (["leave_soon", "leave_now", "turn_back"].includes(t.state) || t.message.startsWith("🔔")) toast(t.message, 5000);
}

// ------------------------------------------------------------- actions
async function refresh() {
  renderStatus(await api("GET", "/api/status"));
  if (state.trip) {
    const { trip } = await api("GET", "/api/trips/" + state.trip.id);
    state.trip = trip;
    renderTrip(trip);
  }
}

async function checkNow(who) {
  const v = await api("POST", "/api/check", { dest: $("dest").value, four_by_four: $("fourbyfour").checked });
  renderVerdict(v, who);
  return v;
}

async function startTrip() {
  const r = await api("POST", "/api/trips", { dest: $("dest").value, four_by_four: $("fourbyfour").checked, family: $("scout-name").value.split(" ")[0] || "Family", lang: $("lang").value });
  if (!r.trip) return toast("Not safe to start this trip.");
  state.trip = r.trip;
  renderTrip(r.trip);
  $("btn-watch")?.remove();
  toast("🔔 Trip watch on. We'll warn you before the turn-back time.");
}

async function ask() {
  const r = await api("POST", "/api/ask", { question: $("question").value, lang: $("lang").value, dest: $("dest").value, four_by_four: $("fourbyfour").checked });
  $("answer").innerHTML = `${esc(r.answer)}<span class="by">Answered by a Strands agent · ${esc(r.answered_by)}</span>`;
  $("answer").classList.remove("hidden");
  renderVerdict(r.verdict);
}

async function sendPost() {
  const text = $("post-text").value.trim();
  if (!text) return toast("Paste a post first.");
  const c = await api("POST", "/api/posts", { text, source: $("post-source").value });
  toast(`📢 Read: ${c.summary_en}`, 5000);
  $("post-text").value = "";
  $("post-source").value = "";
  await refresh();
}

async function report(kind, extra = {}) {
  const r = await api("POST", "/api/reports", { kind, scout: $("scout-name").value, checkpoint: $("scout-cp").value, ...extra });
  const nb = r.new_badges.length ? ` New badge: ${r.new_badges.join(", ")}` : "";
  $("scout-result").textContent = `Thanks ${r.scout.name}! +10 pts (${r.scout.points} total).${nb}`;
  if (r.tripwires.length) toast(`🚨 Tripwire: drivers stuck near ${r.tripwires[0].name}. Warning everyone heading there.`, 5000);
  return r;
}

// ------------------------------------------------------------ story
async function step(n) {
  const btn = document.querySelector(`[data-step="${n}"]`);
  await busy(btn, async () => {
    if (n === 0) {
      const r = await api("POST", "/api/demo/reset");
      state.clock = r.start;
      state.trip = null;
      ["verdict", "trip", "answer"].forEach((id) => $(id).classList.add("hidden"));
      $("post-text").value = "";
      document.querySelectorAll(".story button").forEach((b) => b.classList.remove("done"));
      $("scout-name").value = "Priya (Chennai)";
      await refresh();
      return;
    }
    if (n === 1) {
      state.clock = clockAt("11:30");
      $("dest").value = "sissu";
      $("fourbyfour").checked = false;
      $("scout-name").value = "Priya (Chennai)";
      await refresh();
      await checkNow("Priya's family, Manali, 11:30 AM. Hatchback, two kids, grandparents.");
      await startTrip();
    }
    if (n === 2) {
      state.clock = clockAt("12:40");
      const p = state.status.samples.posts[0];
      document.querySelector(".desk").open = true;
      $("post-source").value = p.source;
      $("post-text").value = p.text;
      await sendPost();
    }
    if (n === 3) {
      state.clock = clockAt("13:40");
      await refresh();
    }
    if (n === 4) {
      for (const s of state.status.samples.stuck) {
        state.clock = clockAt(s.time);
        $("scout-name").value = s.scout;
        await report("stuck", { lat: s.lat, lon: s.lon });
      }
      await refresh();
    }
    if (n === 5) {
      state.clock = clockAt("14:15");
      $("dest").value = "sissu";
      $("fourbyfour").checked = false;
      await refresh();
      await checkNow("Arjun's family, Manali, 2:15 PM. Sedan, first snow trip.");
    }
    btn.classList.add("done");
  });
}

// --------------------------------------------------------------- wire
function setMode(mode) {
  state.mode = mode;
  document.querySelectorAll(".mode").forEach((b) => b.classList.toggle("on", b.dataset.mode === mode));
  $("story").classList.toggle("hidden", mode !== "demo");
  $("clock-plus").classList.toggle("hidden", mode !== "demo");
  state.trip = null;
  ["verdict", "trip", "answer"].forEach((id) => $(id).classList.add("hidden"));
  refresh().catch((e) => toast("⚠️ " + e.message));
}

window.addEventListener("DOMContentLoaded", async () => {
  initMap();
  document.querySelectorAll(".mode").forEach((b) => (b.onclick = () => setMode(b.dataset.mode)));
  document.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => step(+b.dataset.step)));
  $("clock-plus").onclick = (e) => busy(e.target, async () => { state.clock = addMinutes(state.clock, 10); await refresh(); });
  $("btn-check").onclick = (e) => busy(e.target, () => checkNow());
  $("btn-ask").onclick = (e) => busy(e.target, ask);
  $("question").onkeydown = (e) => e.key === "Enter" && $("btn-ask").click();
  $("btn-post").onclick = (e) => busy(e.target, sendPost);
  document.querySelectorAll("[data-kind]").forEach((b) => (b.onclick = (e) => busy(e.target, async () => { await report(b.dataset.kind); await refresh(); })));
  setInterval(() => state.mode === "live" && refresh().catch(() => {}), 60000);

  const s = await api("GET", "/api/status").catch(() => null);
  if (!s || !s.forecast_updated) await step(0);
  else renderStatus(s);
});
