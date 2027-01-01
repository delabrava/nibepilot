/* Fork 1.9.41.3: the air-air heat pump page. Read only: shows the mapped
   climate entity (mode, setpoint, fan mode, its own thermometer) next to
   BT50 and NibePilot's curve offset, and lists the logged changes.
   NibePilot never writes to the air-air heat pump in this version. */
(function () {
  "use strict";

  const NP = (window.NibePilot = window.NibePilot || {});

  const LOG_MAX_AGE_MS = 60 * 1000;
  let logRows = [];
  let logFetchedAt = 0;
  let logInFlight = false;

  const MODE_SV = { heat: "Värme", cool: "Kyla", off: "Av", auto: "Auto", heat_cool: "Auto", dry: "Avfuktning", fan_only: "Fläkt" };
  const MODE_EN = { heat: "Heat", cool: "Cool", off: "Off", auto: "Auto", heat_cool: "Auto", dry: "Dry", fan_only: "Fan only" };

  function isEn() {
    return NP.state && NP.state.lang === "en";
  }

  function num(v) {
    return v === null || v === undefined || v === "" || !Number.isFinite(Number(v)) ? null : Number(v);
  }

  function modeName(m) {
    if (!m) return "—";
    const map = isEn() ? MODE_EN : MODE_SV;
    return map[String(m).toLowerCase()] || String(m);
  }

  function degC(v, dec = 1) {
    return v === null ? "—" : `${v.toFixed(dec)} °C`;
  }

  function signedK(v) {
    return v === null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(1)} K`;
  }

  function fmtTime(ts) {
    return new Date(Number(ts) * 1000).toLocaleTimeString(isEn() ? "en-GB" : "sv-SE", { hour: "2-digit", minute: "2-digit", hour12: false });
  }

  function mappedEntity() {
    const ents = (NP.state && NP.state.config && NP.state.config.entities) || {};
    return String(ents.air_air_climate || "").trim();
  }

  // fork 1.9.56.4: mapped extra room sensors (e.g. the floor-heating zone),
  // shown next to BT50 so both zones can be compared.
  const EXTRA_ROOM_DEFAULT = { extra_room_1: ["Övervåning", "Upstairs"], extra_room_2: ["Källare / Sovrum", "Basement"] };
  NP.airAirExtraRooms = function airAirExtraRooms(cfg) {
    const c = cfg || (NP.state && NP.state.config) || {};
    const ents = c.entities || {};
    const hp = c.house_profile || {};
    const en = isEn();
    return ["extra_room_1", "extra_room_2"]
      .filter((k) => String(ents[k] || "").trim())
      .map((k) => {
        const own = String(hp[`${k}_label`] || "").trim();
        const def = EXTRA_ROOM_DEFAULT[k];
        return { key: k, label: own && !(en && own === def[0]) ? own : en ? def[1] : def[0] };
      });
  };

  // Number of setpoint changes in the last 24 h of history.
  NP.airAirSetpointChanges24h = function airAirSetpointChanges24h(hist, nowTs) {
    const rows = Array.isArray(hist) ? hist : [];
    const end = Number(nowTs || (rows.length ? rows[rows.length - 1].ts : 0));
    let prev = null;
    let n = 0;
    rows.forEach((p) => {
      if (Number(p.ts) < end - 86400) return;
      const sp = num(p.aa_setpoint);
      if (sp === null) return;
      if (prev !== null && sp !== prev) n += 1;
      prev = sp;
    });
    return n;
  };

  // Quiet-hours tile, only when its entity is mapped.
  function quietTile(tel, en) {
    const ents = (NP.state && NP.state.config && NP.state.config.entities) || {};
    if (!String(ents.air_air_quiet_entity || "").trim()) return [];
    const q = tel.aa_quiet;
    return [{
      label: en ? "Quiet hours" : "Tysta timmar",
      val: q === true ? (en ? "On" : "På") : q === false ? (en ? "Off" : "Av") : "—",
      cls: q === true ? "amber" : "",
    }];
  }

  // Fork 1.9.41.6: the suggested setpoint (step 2, never written).
  const REASON_SV = { cold: "för kallt", warm: "för varmt", heater: "elpatron", quiet: "tysta timmar", hold: "inom ±band", wait: "väntar", no_mean: "samlar medel" };
  const REASON_EN = { cold: "too cold", warm: "too warm", heater: "immersion heater", quiet: "quiet hours", hold: "within band", wait: "waiting", no_mean: "collecting average" };
  function adviceTile(en) {
    const ev = (NP.state && NP.state.evaluation && NP.state.evaluation.air_air) || {};
    if (!ev.enabled) return [];
    const sp = num(ev.suggested_setpoint);
    const reason = (en ? REASON_EN : REASON_SV)[ev.reason] || "";
    const wait = Number(ev.next_change_min || 0);
    const sub = ev.reason === "wait" && wait > 0 ? `${en ? "next change in" : "nästa ändring om"} ${wait} min` : reason;
    const actual = num((NP.state.telemetry || {}).aa_setpoint);
    const differs = sp !== null && actual !== null && sp !== actual;
    return [{
      label: en ? "Suggestion" : "Förslag",
      val: sp === null ? "—" : `${sp.toFixed(sp % 1 ? 1 : 0)} °C`,
      sub,
      cls: differs ? "amber" : "",
    }];
  }

  NP.renderAirAirView = function renderAirAirView() {
    const { state, escapeHtml, fmt } = NP;
    const strip = document.getElementById("airAirLiveStrip");
    if (!strip || !state.config) return;
    const tel = state.telemetry || {};
    const en = isEn();
    const eid = mappedEntity();
    const target = num((state.evaluation && state.evaluation.indoor && state.evaluation.indoor.target_s1) ?? (state.config.indoor && state.config.indoor.target_s1));
    const sp = num(tel.aa_setpoint);
    const running = tel.aa_mode && tel.aa_mode !== "off";
    const tiles = [
      { label: en ? "Indoor (BT50)" : "Inne (BT50)", val: fmt(tel.indoor_temp_s1, 2, " °C"), sub: target !== null ? `${en ? "Target" : "Mål"}: ${fmt(target, 1, " °C")}` : "", cls: "accent" },
      ...NP.airAirExtraRooms(state.config).map((r) => ({ label: r.label, val: fmt(tel[r.key], 1, " °C"), sub: en ? "Extra sensor" : "Extra givare" })),
      { label: en ? "Mode" : "Läge", val: modeName(tel.aa_mode), cls: running ? "green" : "" },
      { label: en ? "Setpoint" : "Börvärde", val: sp === null ? "—" : `${sp.toFixed(sp % 1 ? 1 : 0)} °C` },
      { label: en ? "Fan" : "Fläkt", val: tel.aa_fan_mode ? String(tel.aa_fan_mode) : "—" },
      ...quietTile(tel, en),
      ...adviceTile(en),
      { label: en ? "Own sensor" : "Egen givare", val: fmt(tel.aa_current_temp, 1, " °C"), sub: en ? "In the air-air unit" : "I luft-luftenheten" },
      { label: en ? "Changes 24 h" : "Ändringar 24 h", val: String(NP.airAirSetpointChanges24h(state.history || [])), sub: en ? "Setpoint" : "Börvärde" },
    ];
    strip.innerHTML = tiles
      .map(
        (it) => `
          <div class="live-mini-box">
            <div class="live-mini-label">${escapeHtml(it.label)}</div>
            <div class="live-mini-val ${escapeHtml(it.cls || "")}">${escapeHtml(it.val)}</div>
            ${it.sub ? `<div class="live-mini-sub">${escapeHtml(it.sub)}</div>` : ""}
          </div>`
      )
      .join("");
    if (NP.queueStripBalance) NP.queueStripBalance();

    const info = document.getElementById("airAirInfo");
    if (info) {
      info.innerHTML = eid
        ? `<div class="card-subtitle" style="margin-bottom: 10px;">${escapeHtml(en ? "Entity" : "Entitet")}: <code>${escapeHtml(eid)}</code> · ${escapeHtml(
            en ? "read only, your own automations still control it." : "läses bara, dina egna automationer styr den fortfarande."
          )}</div>`
        : `<div class="alert-item alert-info">${escapeHtml(
            en
              ? "No air-air heat pump selected. Pick its climate entity under System & Entities → Home Sensors."
              : "Ingen luft-luftvärmepump vald. Välj dess climate-entitet under System & Entiteter → Husets givare."
          )}</div>`;
    }

    renderLog();
    // Fetch the change log only while the page is open, at most once a minute.
    if (eid && state.activeTab === "airair" && Date.now() - logFetchedAt > LOG_MAX_AGE_MS && !logInFlight) {
      logInFlight = true;
      NP.api("air_air/log", "GET")
        .then((res) => {
          logRows = (res && Array.isArray(res.logs)) ? res.logs : [];
          logFetchedAt = Date.now();
          renderLog();
        })
        .catch(() => {})
        .finally(() => {
          logInFlight = false;
        });
    }
  };

  // Clear button (fork 1.9.41.5): removes only the air-air change log.
  async function clearLog() {
    if (!window.confirm(NP.t("airair_clear_confirm"))) return;
    const btn = document.getElementById("btnAirAirClearLog");
    if (btn) btn.disabled = true;
    try {
      await NP.api("air_air/log/clear", "POST", {});
      logRows = [];
      logFetchedAt = Date.now();
      if (NP.state && Array.isArray(NP.state.logs)) {
        NP.state.logs = NP.state.logs.filter((r) => String(r.category || "").toLowerCase() !== "air_air");
      }
      renderLog();
    } catch (e) {
      console.warn("Clearing the air-air log failed:", e);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function bindClearButton() {
    const btn = document.getElementById("btnAirAirClearLog");
    if (!btn || btn.dataset.bound) return;
    btn.dataset.bound = "1";
    btn.addEventListener("click", clearLog);
  }

  function renderLog() {
    bindClearButton();
    const { escapeHtml } = NP;
    const en = isEn();
    const logEl = document.getElementById("airAirLog");
    if (logEl) {
      const rows = logRows || [];
      logEl.innerHTML = rows.length
        ? `<div class="log-table-wrap"><table class="log-table"><tbody>${rows
            .map((r) => {
              const d = new Date(Number(r.ts) * 1000);
              const when = `${d.toLocaleDateString(en ? "en-GB" : "sv-SE", { day: "numeric", month: "short" })} ${fmtTime(r.ts)}`;
              const msg = String((en ? r.msg_en : r.msg_sv) || "").replace(/^\[(Simulering|Simulation)\]\s*/, "");
              return `<tr><td style="white-space: nowrap;">${escapeHtml(when)}</td><td class="log-msg">${escapeHtml(msg)}</td></tr>`;
            })
            .join("")}</tbody></table></div>`
        : `<div class="card-subtitle">${escapeHtml(en ? "No changes logged yet." : "Inga ändringar loggade ännu.")}</div>`;
    }
  }

  NP.drawAirAirChart = function drawAirAirChart() {
    const { state } = NP;
    const canvas = document.getElementById("airAirChartCanvas");
    if (!canvas || canvas.offsetParent === null) return;
    const hist = state.history || [];
    const en = isEn();
    const col = NP.chartColors();
    NP.paintLegendKeys(canvas.closest(".card"));
    const hasIndoor = hist.some((p) => num(p.indoor_temp_s1) !== null);
    if (hist.length < 2 || !hasIndoor) {
      const ctx = canvas.getContext("2d");
      const rect = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      canvas.width = rect.width * dpr;
      canvas.height = rect.height * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, rect.width, rect.height);
      ctx.fillStyle = col.muted;
      ctx.font = "13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(en ? "No indoor sensor data yet" : "Ingen data från innegivare ännu", rect.width / 2, rect.height / 2);
      return;
    }
    const target = Number(
      (state.evaluation && state.evaluation.indoor && state.evaluation.indoor.target_s1) ??
        (state.config && state.config.indoor && state.config.indoor.target_s1) ??
        21.0
    );
    const slot = NP.slotSeconds(hist);
    const pts = (key) => hist.map((p) => [Number(p.ts), num(p[key])]);
    const rooms = NP.airAirExtraRooms(state.config);
    const roomColors = [col.ret, col.outdoor];
    const legend = document.getElementById("airAirLegendRooms");
    if (legend) {
      const keys = ["ret", "outdoor"];
      legend.style.display = rooms.length ? "contents" : "none";
      legend.innerHTML = rooms
        .map((r, i) => `<span class="legend-item"><span class="legend-line" data-ck="${keys[i]}"></span>${NP.escapeHtml(r.label)} °C</span>`)
        .join("");
      if (NP.paintLegendKeys) NP.paintLegendKeys(legend);
    }
    const roomSeries = rooms.map((r, i) => ({ label: r.label, color: roomColors[i], width: 2, points: pts(r.key), valueFmt: (v) => `${v.toFixed(1)}°` }));
    const t0 = Number(hist[0].ts);
    const t1 = Number(hist[hist.length - 1].ts);
    NP.drawPanels(canvas, {
      t0,
      t1,
      xMode: Number(state.historyHours || 24) > 24 ? "weekday" : "time",
      panels: [
        {
          weight: 2.2,
          title: rooms.length ? (en ? "Indoor °C" : "Inne °C") : en ? "Indoor (BT50) °C" : "Inne (BT50) °C",
          unit: "°",
          minSpan: 2,
          series: [
            { label: en ? "Target" : "Mål", color: col.target, width: 1.6, dash: [5, 4], points: [[t0, target], [t1, target]], valueFmt: (v) => `${v.toFixed(1)}°` },
            { label: rooms.length ? "BT50" : en ? "Indoor" : "Inne", color: col.supply, width: 2.4, points: pts("indoor_temp_s1"), valueFmt: (v) => `${v.toFixed(1)}°` },
            ...roomSeries,
          ],
        },
        {
          weight: 1.2,
          title: en ? "Air-air setpoint °C" : "Luft-luft börvärde °C",
          unit: "°",
          minSpan: 3,
          series: [
            { label: en ? "Setpoint" : "Börv.", color: col.airAir, width: 2, type: "step", slot, points: pts("aa_setpoint"), valueFmt: (v) => `${v.toFixed(0)}°` },
            { label: en ? "Suggestion" : "Förslag", color: col.airAir, width: 1.6, dash: [5, 4], type: "step", slot, points: pts("aa_suggested"), valueFmt: (v) => `${v.toFixed(0)}°` },
          ],
        },
        {
          weight: 1,
          title: en ? "Curve offset (NibePilot) K" : "Kurvjustering (NibePilot) K",
          signed: true,
          includeZero: true,
          minSpan: 2,
          series: [{ label: en ? "Offset" : "Just.", color: col.offset, width: 2, type: "step", slot, points: pts("offset_s1"), valueFmt: (v) => signedK(v) }],
        },
      ],
      tooltipEl: document.getElementById("airAirChartTooltip"),
      tooltip: (ts) => {
        const p = hist[NP.nearestByTs(hist, ts)];
        if (!p) return null;
        return (
          `<strong>${NP.escapeHtml(fmtTime(p.ts))}</strong>` +
          NP.tipRow(col.supply, en ? "Indoor (BT50)" : "Inne (BT50)", degC(num(p.indoor_temp_s1))) +
          rooms.map((r, i) => NP.tipRow(roomColors[i], r.label, degC(num(p[r.key])))).join("") +
          NP.tipRow(col.target, en ? "Target" : "Mål", degC(target), true) +
          NP.tipRow(col.airAir, en ? "Air-air setpoint" : "Luft-luft börvärde", degC(num(p.aa_setpoint), 0)) +
          NP.tipRow(col.airAir, en ? "NibePilot's suggestion" : "NibePilots förslag", degC(num(p.aa_suggested), 0), true) +
          NP.tipRow(col.muted, en ? "Air-air own sensor" : "Luft-luft egen givare", degC(num(p.aa_current_temp))) +
          NP.tipRow(col.muted, en ? "Mode / fan" : "Läge / fläkt", `${modeName(p.aa_mode)} / ${p.aa_fan_mode || "—"}`) +
          NP.tipRow(col.offset, en ? "Curve offset" : "Kurvjustering", signedK(num(p.offset_s1)))
        );
      },
    });
  };
})();
