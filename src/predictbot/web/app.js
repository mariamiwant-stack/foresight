/* Дашборд PredictBot: опрос REST + живой поток WebSocket. */
(() => {
  const API = "/api/v1";
  const state = { equipment: [], selected: null, series: [], ws: null };

  const $ = (id) => document.getElementById(id);
  const fmt = (v, d = 2) => (v === null || v === undefined ? "—" : Number(v).toFixed(d).replace(".", ","));

  async function api(path) {
    const response = await fetch(API + path, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`${path}: ${response.status}`);
    return response.json();
  }

  function setConnection(text, live) {
    const el = $("conn-status");
    el.textContent = text;
    el.classList.toggle("live", !!live);
  }

  function renderKpis(items, model) {
    $("kpi-equipment").textContent = items.length;
    $("kpi-normal").textContent = items.filter((i) => i.state === 0).length;
    $("kpi-prefailure").textContent = items.filter((i) => i.state === 1).length;
    $("kpi-model").textContent = model ? model.version : "эвристика";
    $("kpi-accuracy").textContent = model && model.metrics && model.metrics.accuracy
      ? `точность ${fmt(model.metrics.accuracy * 100, 1)} %`
      : "модель не обучена";
  }

  function renderTable(items) {
    const body = document.querySelector("#equipment-table tbody");
    body.innerHTML = "";
    items.forEach((item) => {
      const tr = document.createElement("tr");
      const cls = item.state === 1 ? "bad" : "ok";
      const label = item.state === 1 ? "Предотказ" : "Норма";
      tr.innerHTML = `
        <td><strong>${item.code}</strong></td>
        <td>${item.robot_model || "—"}</td>
        <td>${item.workshop || "—"}</td>
        <td><span class="pill ${cls}">${label}</span></td>
        <td>${fmt(item.probability, 3)}</td>
        <td>${fmt(item.rul_hours, 1)}</td>
        <td>${(item.updated_at || "—").slice(0, 19).replace("T", " ")}</td>`;
      tr.addEventListener("click", () => selectEquipment(item.code));
      body.appendChild(tr);
    });
  }

  function renderEvents(events) {
    const list = $("events");
    list.innerHTML = "";
    events.slice(0, 40).forEach((event) => {
      const li = document.createElement("li");
      const time = (event.ts || "").slice(11, 19);
      li.innerHTML = `<span class="dot ${event.severity}"></span>
        <span class="time">${time}</span>
        <span>${event.message}</span>`;
      list.appendChild(li);
    });
  }

  function drawChart(series) {
    const svg = $("chart");
    svg.innerHTML = "";
    const values = series.map((p) => p.features.rms_z || 0);
    if (!values.length) {
      $("chart-note").textContent = "нет данных";
      return;
    }
    const w = 720, h = 260, pad = 28;
    const max = Math.max(0.6, ...values) * 1.15;
    const step = (w - pad * 2) / Math.max(1, values.length - 1);
    const points = values.map((v, i) => [pad + i * step, h - pad - (v / max) * (h - pad * 2)]);

    const grid = [0, 0.25, 0.5, 0.75, 1].map((k) => {
      const y = pad + k * (h - pad * 2);
      const label = (max * (1 - k)).toFixed(2).replace(".", ",");
      return `<line x1="${pad}" y1="${y}" x2="${w - pad}" y2="${y}" stroke="#e3e9ef"/>
              <text x="4" y="${y + 4}" font-size="10" fill="#5b6b7b">${label}</text>`;
    }).join("");

    const path = points.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
    const threshold = h - pad - (0.45 / max) * (h - pad * 2);

    svg.innerHTML = `${grid}
      <line x1="${pad}" y1="${threshold}" x2="${w - pad}" y2="${threshold}" stroke="#c0392b" stroke-dasharray="6 4"/>
      <path d="${path}" fill="none" stroke="#2f6fb0" stroke-width="2.4"/>`;

    $("chart-note").textContent = `${values.length} окон, последнее ${fmt(values[values.length - 1], 3)} g`;
  }

  async function selectEquipment(code) {
    state.selected = code;
    try {
      const [features, item] = await Promise.all([api(`/equipment/${code}/features?limit=120`), api(`/equipment/${code}`)]);
      state.series = features;
      drawChart(features);
      $("chart-note").textContent = `состояние: ${item.state === 1 ? "предотказ" : "норма"}, p=${fmt(item.probability, 3)}`;
    } catch (err) {
      console.warn(err);
    }
  }

  async function refresh() {
    try {
      const [items, events, model] = await Promise.all([
        api("/equipment"),
        api("/events?limit=40"),
        api("/models").catch(() => null),
      ]);
      state.equipment = items;
      renderKpis(items, model);
      renderTable(items);
      renderEvents(events);
      const code = state.selected || (items[0] && items[0].code);
      if (code) await selectEquipment(code);
    } catch (err) {
      setConnection("нет связи с API", false);
      console.error(err);
    }
  }

  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}${API}/stream`);
    state.ws = ws;

    ws.onopen = () => setConnection("поток активен", true);
    ws.onclose = () => {
      setConnection("переподключение…", false);
      setTimeout(connect, 3000);
    };
    ws.onmessage = (message) => {
      const payload = JSON.parse(message.data);
      if (payload.type === "hello") return;
      if (payload.type === "prediction") {
        const data = payload.data;
        const item = state.equipment.find((e) => e.code === data.code);
        if (item) {
          item.state = data.state;
          item.probability = data.probability;
          item.rul_hours = data.rul_hours;
          item.updated_at = data.updated_at;
          renderTable(state.equipment);
          renderKpis(state.equipment, null);
        }
        if (data.code === state.selected) {
          state.series.push({ ts: data.updated_at, features: data.features });
          state.series = state.series.slice(-120);
          drawChart(state.series);
        }
        if (payload.events && payload.events.length) {
          api("/events?limit=40").then(renderEvents).catch(() => {});
        }
      }
    };
  }

  $("refresh").addEventListener("click", refresh);
  refresh();
  connect();
  setInterval(refresh, 15000);
})();
