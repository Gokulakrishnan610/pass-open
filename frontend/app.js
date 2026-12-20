/* Pass Open? web page. Talks to the API on AWS (CloudFront → API Gateway → Lambda). */
const API = (window.PASSOPEN_API || "").replace(/\/$/, "");
const TZ = "Asia/Kolkata";
const $ = (id) => document.getElementById(id);

const state = { mode: "demo", clock: "2026-12-28T11:30+05:30", trip: null, status: null, four: false, map: null, layers: null, fitted: false };

// ------------------------------------------------------------- helpers
const fmtTime = (iso) => (iso ? new Date(iso).toLocaleTimeString("en-IN", { timeZone: TZ, hour: "numeric", minute: "2-digit" }).replace(" am", " AM").replace(" pm", " PM") : "");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const noEmoji = (s) => String(s ?? "").replace(/[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}\uFE0F\u200D]/gu, "").replace(/\s{2,}/g, " ").trim();
const icon = (name, cls = "") => `<svg class="i ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const addMinutes = (iso, min) => new Date(new Date(iso).getTime() + (min + 330) * 60000).toISOString().slice(0, 16) + "+05:30";
const clockAt = (hhmm) => `2026-12-28T${hhmm}+05:30`;

async function api(method, path, body = {}) {
  const payload = { mode: state.mode, ...(state.mode === "demo" ? { at: state.clock } : {}), ...body };
  let url = API + path;
  const opts = { method, headers: { "content-type": "application/json" } };
  if (method === "GET") url += "?" + new URLSearchParams(payload);
  else opts.body = JSON.stringify(payload);
  const t0 = performance.now();
  const res = await fetch(url, opts);
  const data = await res.json();
  state.lastMs = Math.round(performance.now() - t0);
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function toast(msg, kind = "info", ms = 4000) {
  const ic = { info: "info", alert: "bell-ring", stop: "siren", ok: "circle-check" }[kind] || "info";
  const t = $("toast");
  t.innerHTML = icon(ic) + `<span>${esc(noEmoji(msg))}</span>`;
  t.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), ms);
}

async function busy(btn, fn) {
  btn.disabled = true;
  btn.classList.add("busy");
  try {
    return await fn();
  } catch (e) {
    toast(e.message, "stop");
  } finally {
    btn.disabled = false;
    btn.classList.remove("busy");
  }
}

// ---------------------------------------------------------------- map
const COLORS = { open: "#15803d", closing: "#b45309", restricted: "#b45309", closed: "#b91c1c", stuck: "#b91c1c" };
const KIND_ICON = { clear: "sun", snowing: "cloud-snow", slippery: "snowflake", stuck: "octagon-x" };

function initMap() {
  state.map = L.map("map", { zoomControl: false, scrollWheelZoom: false, attributionControl: true }).setView([32.36, 77.16], 11);
  L.control.zoom({ position: "bottomright" }).addTo(state.map);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 17,
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(state.map);
  state.layers = L.layerGroup().addTo(state.map);
}

function drawMap(s) {
  state.layers.clearLayers();
  const pts = s.checkpoints.map((c) => [c.lat, c.lon]);
  L.polyline(pts, { color: "#ffffff", weight: 9, opacity: 0.9 }).addTo(state.layers);
  for (let i = 1; i < s.checkpoints.length; i++) {
    L.polyline([pts[i - 1], pts[i]], { color: COLORS[s.checkpoints[i].state], weight: 5, opacity: 0.95, lineCap: "round" }).addTo(state.layers);
  }
  s.tripwires.forEach((t) => L.circle([t.lat, t.lon], { radius: 2000, color: COLORS.stuck, weight: 1.5, fillOpacity: 0.08 }).addTo(state.layers));
  s.checkpoints.forEach((c, i) => {
    const big = i === 0 || i === s.checkpoints.length - 1 || c.id === "solang";
    L.circleMarker([c.lat, c.lon], { radius: big ? 7 : 5, color: "#fff", weight: 2.5, fillColor: COLORS[c.state], fillOpacity: 1 })
      .bindTooltip(`${c.name} · ${cpLabel(c)}`, { direction: "right", offset: [8, 0] })
      .addTo(state.layers);
  });
  s.reports.forEach((r) => {
    const html = `<div class="pin pin-${r.kind}">${icon(KIND_ICON[r.kind])}</div>`;
    L.marker([r.lat, r.lon], { icon: L.divIcon({ html, className: "", iconSize: [26, 26], iconAnchor: [13, 13] }) })
      .bindTooltip(`${r.scout}: ${r.kind}, ${fmtTime(r.at)}`)
      .addTo(state.layers);
  });
  if (!state.fitted) {
    state.map.fitBounds(pts, { padding: [24, 24] });
    state.fitted = true;
  }
}

// ------------------------------------------------------------- render
const LABEL = { open: "Open", restricted: "4×4 only", closed: "Closed", stuck: "Drivers stuck" };
function cpLabel(c) {
  const u = c.update;
  if (c.state === "closing" && u) return (u.status === "closed" ? "Closes " : "4×4 only from ") + fmtTime(u.effective_from);
  return LABEL[c.state] || "Open";
}

function badgeIcon(name) {
  if (/tripwire/i.test(name)) return "shield-check";
  if (/first snow/i.test(name)) return "snowflake";
  if (/trusted/i.test(name)) return "award";
  return "map-pin";
}

function renderAws(s) {
  const a = s.aws;
  if (!a) return;
  const onAws = a.region !== "local";
  const ai = s.model.startsWith("Amazon Bedrock") ? "Amazon Bedrock · Nova Lite" : s.model;
  $("awsbar").innerHTML = `
    <span class="aws-live">${icon("server")}${onAws ? "Live on AWS" : "Local dev"}</span>
    <span>API Gateway → Lambda <b>${esc(a.function.replace(/-[A-Za-z0-9]{8,}$/, ""))}</b> (${esc(a.region)}, arm64)</span>
    <span>${icon("database")}DynamoDB <b>${esc(a.table.replace(/-[A-Za-z0-9]{8,}$/, ""))}</b> · ${a.records} ${a.records === 1 ? "record" : "records"}</span>
    <span>${icon("clock")}${s.mode === "live" && s.forecast_updated ? `EventBridge Scheduler refreshed the forecast at ${fmtTime(s.forecast_updated)}` : "EventBridge Scheduler refreshes the live forecast every 10 min"}</span>
    <span>${icon("sparkles")}AI: ${esc(ai)}, rule fallback</span>
    ${state.lastMs ? `<span class="ms">${state.lastMs} ms</span>` : ""}`;
}

function renderStatus(s) {
  loadLiveWeather(s.checkpoints);
  renderAws(s);
  state.status = s;
  $("model-line").textContent = "AI agent: Strands Agents on " + s.model;
  $("clock").textContent = fmtTime(s.at);
  $("clock-label").textContent = state.mode === "demo" ? "28 Dec" : "Today";

  if (!$("dest").options.length) {
    s.checkpoints.slice(1).forEach((c) => $("dest").add(new Option(c.name, c.id, false, c.id === "sissu")));
    s.checkpoints.forEach((c) => $("scout-cp").add(new Option(c.name, c.id, false, c.id === "solang")));
  }

  $("checkpoints").innerHTML = s.checkpoints
    .map((c) => `<li class="st-${c.state}"><span class="node"></span>
      <span class="name">${esc(c.name)}${c.id === "solang" ? '<span class="gate">Police checkpoint</span>' : ""}${c.elev_m ? `<span class="elev">${c.elev_m.toLocaleString("en-IN")} m</span>` : ""}</span>
      <span class="badge b-${c.state}">${esc(cpLabel(c))}</span></li>`)
    .join("");

  const snow = s.heavy_snow ? `Heavy snow expected near ${s.heavy_snow.name} from ${fmtTime(s.heavy_snow.at)}.` : "No heavy snow in the forecast.";
  $("forecast-line").innerHTML = s.forecast_updated ? `${icon("cloud-snow")} ${esc(snow)} ${esc(s.forecast_source)}, updated ${fmtTime(s.forecast_updated)}.` : "Forecast not loaded yet.";

  $("tripwires").innerHTML = s.tripwires
    .map((t) => `<div class="alert">${icon("siren")}<div><b>Tripwire near ${esc(t.name)}</b><br>${t.drivers.length} drivers report being stuck since ${fmtTime(t.since)}. Everyone heading there is being warned, before any official update.</div></div>`)
    .join("");

  $("updates").innerHTML =
    s.updates
      .map((u) => {
        const st = u.status === "closed" ? "closed" : u.status === "restricted" ? "restricted" : "open";
        const stLabel = u.status === "closed" ? "Closed" : u.status === "restricted" ? (u.vehicles === "4x4" ? "4×4 only" : "Restricted") : "Open";
        return `<article class="update">
          <div class="u-meta">${icon("megaphone")}${esc(u.source)} · ${fmtTime(u.posted_at)}</div>
          <p class="u-sum">${esc(u.summary_en)}</p>
          <div class="u-facts"><span class="badge b-${st}">${stLabel}</span>${u.effective_from ? `<span class="badge b-neutral">From ${fmtTime(u.effective_from)}</span>` : ""}<span class="badge b-neutral">${u.checkpoints.length} checkpoints</span></div>
          <p class="u-raw">${esc(u.raw)}</p>
          <div class="u-by">${icon("sparkles")}Read by ${esc(u.parsed_by)}</div>
        </article>`;
      })
      .join("") || `<p class="muted">No official updates yet.</p>`;

  $("leaderboard").innerHTML =
    s.leaderboard
      .map((x) => `<li><div><b>${esc(x.name)}</b><div class="badges">${x.badges.map((b) => `<span class="badge b-neutral">${icon(badgeIcon(b))}${esc(noEmoji(b))}</span>`).join("")}</div></div><span class="pts">${x.points} pts</span></li>`)
      .join("") || `<li class="muted" style="display:block">No scouts yet. Be the first to report.</li>`;

  drawMap(s);
}

const VERDICT_ICON = { go: "circle-check", go_turn_back: "timer", no_go: "octagon-x" };
function reasonIcon(r) {
  if (/snow/i.test(r)) return "cloud-snow";
  if (/4×4|4x4/i.test(r)) return "car-front";
  if (/stuck/i.test(r)) return "siren";
  if (/closed|closes/i.test(r)) return "octagon-x";
  if (/too late|reach/i.test(r)) return "clock";
  return "info";
}

function renderVerdict(v, who) {
  const lang = $("lang").value;
  const el = $("verdict");
  $("verdict-empty").classList.add("hidden");
  el.className = "card verdict v-" + v.verdict;
  const head = noEmoji(v.headline[lang] || v.headline.en);
  const times = v.leave_dest_by
    ? `<div class="times">
        <div class="time"><span>Leave ${esc(v.dest_name)} by</span><b>${fmtTime(v.leave_dest_by)}</b></div>
        <div class="time"><span>Back past ${esc(v.gate_name.split(" ")[0])} by</span><b>${fmtTime(v.back_past_gate_by)}</b></div>
      </div>`
    : "";
  const alt = v.alternative ? `<div class="alt">${icon("navigation")}<span>Safe today: ${esc(noEmoji(v.alternative.headline[lang] || v.alternative.headline.en))}</span></div>` : "";
  const watch = v.verdict !== "no_go" && !state.trip;
  el.innerHTML = `
    <div class="v-band">${icon(VERDICT_ICON[v.verdict])}<div>${who ? `<div class="v-who">${esc(who)}</div>` : ""}<div class="v-head">${esc(head)}</div></div></div>
    <div class="v-body">
      ${times}
      <ul class="reasons">${v.reasons.map((r) => `<li>${icon(reasonIcon(r))}<span>${esc(r)}</span></li>`).join("")}</ul>
      ${alt}
      <p class="sources">Sources: ${v.sources.map(esc).join(" · ") || "none"}</p>
      <div class="v-actions">
        ${watch ? `<button id="btn-watch" class="btn btn-secondary">${icon("bell-ring")}Watch my trip and warn me</button>` : ""}
        <a class="btn btn-secondary share" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(shareText(v, head))}">${icon("message-circle")}Share on WhatsApp</a>
      </div>
    </div>`;
  el.classList.remove("hidden");
  if (watch) $("btn-watch").onclick = (e) => busy(e.currentTarget, startTrip);
}

function shareText(v, head) {
  return `${head}\nChecked on Pass Open? ${location.origin}`;
}

// Live weather right now from Open-Meteo (free, no key), shown in both modes.
const WX_POINTS = ["manali", "solang", "sissu"];
async function loadLiveWeather(cps) {
  const pts = WX_POINTS.map((id) => cps.find((c) => c.id === id)).filter(Boolean);
  if (!pts.length || state.wxLoaded) return;
  state.wxLoaded = true;
  try {
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${pts.map((p) => p.lat).join(",")}&longitude=${pts.map((p) => p.lon).join(",")}&current=temperature_2m,snowfall,wind_speed_10m&timezone=Asia%2FKolkata`;
    const data = await (await fetch(url)).json();
    const list = Array.isArray(data) ? data : [data];
    $("live-weather").innerHTML = `<span class="wx-label">${icon("radio")}Live now</span>` + list
      .map((d, i) => {
        const c = d.current;
        const snow = c.snowfall > 0 ? ` · snow ${c.snowfall} cm` : "";
        return `<span class="wx-chip"><b>${esc(pts[i].name)}</b> ${Math.round(c.temperature_2m)}°C${snow} · wind ${Math.round(c.wind_speed_10m)} km/h</span>`;
      })
      .join("");
  } catch (e) {
    state.wxLoaded = false;
  }
}

const TRIP_ICON = { ok: "navigation", leave_soon: "timer", leave_now: "bell-ring", turn_back: "triangle-alert" };
function renderTrip(t) {
  const el = $("trip");
  if (!t) return el.classList.add("hidden");
  const updated = t.message.startsWith("🔔");
  el.className = "card trip s-" + t.state + (t.state !== "ok" || updated ? " flash" : "");
  el.innerHTML = `<div class="trip-icon">${icon(updated ? "bell-ring" : TRIP_ICON[t.state])}</div>
    <div><div class="trip-who">Watching ${esc(t.family)}'s trip to ${esc(t.verdict.dest_name)} · left ${fmtTime(t.depart)}</div>
    <div class="trip-msg">${esc(noEmoji(t.message))}</div></div>`;
  if (updated) renderVerdict(t.verdict, `Updated for ${t.family}'s trip`);
  if (t.state !== "ok" || updated) toast(t.message, t.state === "turn_back" ? "stop" : "alert", 5000);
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
  const v = await api("POST", "/api/check", { dest: $("dest").value, four_by_four: state.four });
  renderVerdict(v, who);
  return v;
}

async function startTrip() {
  const r = await api("POST", "/api/trips", { dest: $("dest").value, four_by_four: state.four, family: $("scout-name").value.split(" ")[0] || "Family", lang: $("lang").value });
  if (!r.trip) return toast("It's not safe to start this trip now.", "stop");
  state.trip = r.trip;
  renderTrip(r.trip);
  $("btn-watch")?.remove();
  toast("Trip watch is on. We'll warn you before your turn-back time.", "ok");
}

async function ask() {
  const r = await api("POST", "/api/ask", { question: $("question").value, lang: $("lang").value, dest: $("dest").value, four_by_four: state.four });
  $("answer").innerHTML = `${esc(noEmoji(r.answer))}<span class="by">${icon("sparkles")}Strands agent · ${esc(r.answered_by)}</span>`;
  $("answer").classList.remove("hidden");
  renderVerdict(r.verdict);
}

async function sendPost() {
  const text = $("post-text").value.trim();
  if (!text) return toast("Paste a post first.");
  const c = await api("POST", "/api/posts", { text, source: $("post-source").value });
  toast(`New official update read: ${c.summary_en}`, "alert", 5000);
  $("post-text").value = "";
  $("post-source").value = "";
  await refresh();
}

async function report(kind, extra = {}) {
  const r = await api("POST", "/api/reports", { kind, scout: $("scout-name").value, checkpoint: $("scout-cp").value, ...extra });
  const nb = r.new_badges.length ? ` New badge: ${r.new_badges.map(noEmoji).join(", ")}.` : "";
  $("scout-result").textContent = `Thanks, ${r.scout.name}. +10 points (${r.scout.points} total).${nb}`;
  if (r.tripwires.length) toast(`Tripwire: drivers stuck near ${r.tripwires[0].name}. Warning everyone heading there.`, "stop", 5000);
  return r;
}

// ------------------------------------------------------------ story
function setVehicle(v) {
  state.four = v === "4x4";
  document.querySelectorAll("[data-vehicle]").forEach((b) => {
    b.classList.toggle("on", b.dataset.vehicle === v);
    b.setAttribute("aria-checked", b.dataset.vehicle === v);
  });
}

async function step(n) {
  const btn = document.querySelector(`[data-step="${n}"]`);
  await busy(btn, async () => {
    if (n === 0) {
      const r = await api("POST", "/api/demo/reset");
      state.clock = r.start;
      state.trip = null;
      ["verdict", "trip", "answer"].forEach((id) => $(id).classList.add("hidden"));
      $("verdict-empty").classList.remove("hidden");
      $("post-text").value = "";
      $("scout-result").textContent = "";
      document.querySelectorAll(".steps button").forEach((b) => b.classList.remove("done"));
      $("scout-name").value = "Priya (Chennai)";
      await refresh();
      return;
    }
    if (n === 1) {
      state.clock = clockAt("11:30");
      $("dest").value = "sissu";
      setVehicle("car");
      $("scout-name").value = "Priya (Chennai)";
      await refresh();
      await checkNow("Priya's family · Manali, 11:30 AM · hatchback, two kids");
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
      setVehicle("car");
      await refresh();
      await checkNow("Arjun's family · Manali, 2:15 PM · sedan, first snow trip");
    }
    btn.classList.add("done");
  });
}

// --------------------------------------------------------------- wire
function setMode(mode) {
  state.mode = mode;
  document.querySelectorAll("[data-mode]").forEach((b) => {
    b.classList.toggle("on", b.dataset.mode === mode);
    b.setAttribute("aria-selected", b.dataset.mode === mode);
  });
  $("story").classList.toggle("hidden", mode !== "demo");
  $("clock-plus").classList.toggle("hidden", mode !== "demo");
  state.trip = null;
  ["verdict", "trip", "answer"].forEach((id) => $(id).classList.add("hidden"));
  $("verdict-empty").classList.remove("hidden");
  refresh().catch((e) => toast(e.message, "stop"));
}

window.addEventListener("DOMContentLoaded", async () => {
  initMap();
  document.querySelectorAll("[data-mode]").forEach((b) => (b.onclick = () => setMode(b.dataset.mode)));
  document.querySelectorAll("[data-vehicle]").forEach((b) => (b.onclick = () => setVehicle(b.dataset.vehicle)));
  document.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => step(+b.dataset.step)));
  $("clock-plus").onclick = (e) => busy(e.currentTarget, async () => { state.clock = addMinutes(state.clock, 10); await refresh(); });
  $("btn-check").onclick = (e) => busy(e.currentTarget, () => checkNow());
  $("btn-ask").onclick = (e) => busy(e.currentTarget, ask);
  $("question").onkeydown = (e) => e.key === "Enter" && $("btn-ask").click();
  $("btn-post").onclick = (e) => busy(e.currentTarget, sendPost);
  document.querySelectorAll("[data-kind]").forEach((b) => (b.onclick = (e) => busy(e.currentTarget, async () => { await report(b.dataset.kind); await refresh(); })));
  setInterval(() => state.mode === "live" && refresh().catch(() => {}), 60000);

  const s = await api("GET", "/api/status").catch(() => null);
  if (!s || !s.forecast_updated) await step(0);
  else renderStatus(s);
});
