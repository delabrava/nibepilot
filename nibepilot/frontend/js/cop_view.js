/* Fork 1.9.41.2: COP card on the Overview. Bars compare the air-side COP
   with the COP from the pump's own energy counters, per hour / day / month. */
(function () {
  "use strict";

  const NP = (window.NibePilot = window.NibePilot || {});

  const PERIODS = ["24h", "week", "month", "year"];
  // Refetch a period at most this often (ms) while the Overview is open.
  const MAX_AGE_MS = 5 * 60 * 1000;

  const cache = {}; // period -> { at, data }
  let current = "24h";
  let inFlight = null;

  function isNum(v) {
    return v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
  }

  function copColors() {
    const col = NP.chartColors();
    return { air: col.outdoor, energy: col.offset, text: col.text, muted: col.muted, grid: col.grid, cross: col.cross };
  }

  // True when the card has something to show: an F730/F750 with the
  // air-side inputs or the four counters mapped.
  function cardWanted(st) {
    return st.cop_air_mapped === true || st.cop_counters_mapped === true;
  }

  function monthLabel(key) {
    const [y, m] = String(key).split("-").map(Number);
    const loc = NP.state && NP.state.lang === "en" ? "en-GB" : "sv-SE";
    return new Date(y, (m || 1) - 1, 1).toLocaleDateString(loc, { month: "short" }).replace(".", "");
  }

  function dayLabel(key, period) {
    const d = new Date(`${key}T12:00:00`);
    const loc = NP.state && NP.state.lang === "en" ? "en-GB" : "sv-SE";
    if (period === "week") return d.toLocaleDateString(loc, { weekday: "short" }).replace(".", "");
    return String(d.getDate());
  }

  function barLabel(bar, period) {
    if (period === "24h") return bar.label;
    if (period === "year") return monthLabel(bar.key);
    return dayLabel(bar.key, period);
  }

  function barTitle(bar, period) {
    if (period === "24h") return `${bar.key.slice(0, 10)} ${bar.label}:00–${String((Number(bar.label) + 1) % 24).padStart(2, "0")}:00`;
    if (period === "year") return `${monthLabel(bar.key)} ${bar.key.slice(0, 4)}`;
    return bar.key;
  }

  // Summary line under the tabs: the whole period for both measures.
  NP.copTotalsHtml = function copTotalsHtml(data) {
    const { t, fmt, escapeHtml } = NP;
    const c = copColors();
    const tot = (data && data.total) || {};
    const box = (color, labelKey, part, extra) => {
      const p = part || {};
      const val = isNum(p.cop) ? fmt(p.cop, 2) : t("win_not_measured");
      const sub =
        isNum(p.heat_kwh) && isNum(p.elec_kwh)
          ? t("cop_heat_elec")
              .replace("{heat}", fmt(p.heat_kwh, Number(p.heat_kwh) >= 100 ? 0 : 1))
              .replace("{elec}", fmt(p.elec_kwh, Number(p.elec_kwh) >= 100 ? 0 : 1))
          : t("win_no_data");
      return `
        <div class="kpi-box cop-total-box">
          <div class="kpi-label"><span class="legend-swatch" style="background:${color}"></span>${escapeHtml(t(labelKey))}</div>
          <div class="kpi-value" style="font-size: 20px;">${escapeHtml(val)}</div>
          <div class="kpi-sub">${escapeHtml(sub)}</div>
          ${extra ? `<div class="kpi-sub">${escapeHtml(extra)}</div>` : ""}
        </div>`;
    };
    const en = tot.energy || {};
    let split = "";
    if (en.heating || en.hot_water) {
      const part = (p) => (p && isNum(p.cop) ? fmt(p.cop, 1) : "—");
      split = t("cop_split").replace("{heat}", part(en.heating)).replace("{hw}", part(en.hot_water));
    }
    let diff = "";
    if (isNum((tot.air || {}).cop) && isNum(en.cop) && Number(en.cop) > 0) {
      const pct = ((Number(tot.air.cop) - Number(en.cop)) / Number(en.cop)) * 100;
      diff = t("cop_diff").replace("{pct}", `${pct >= 0 ? "+" : ""}${pct.toFixed(0)} %`);
    }
    return `<div class="cop-totals">${box(c.air, "cop_method_air", tot.air, diff)}${box(c.energy, "cop_method_energy", en, split)}</div>`;
  };

  // Grouped bars: air side left, counters right, one group per bucket.
  NP.drawCopChart = function drawCopChart(data, period) {
    const canvas = document.getElementById("copCanvas");
    if (!canvas || canvas.offsetParent === null) return;
    const { t, fmt, escapeHtml } = NP;
    const c = copColors();
    const bars = (data && data.bars) || [];
    const host = canvas.parentElement;
    const rect = host.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(280, rect.width);
    const h = Math.max(180, rect.height);
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);

    const vals = [];
    bars.forEach((b) => {
      if (isNum(b.air && b.air.cop)) vals.push(Number(b.air.cop));
      if (isNum(b.energy && b.energy.cop)) vals.push(Number(b.energy.cop));
    });
    const tip = document.getElementById("copTooltip");
    if (!vals.length) {
      if (tip) tip.style.display = "none";
      canvas.onpointermove = null;
      ctx.fillStyle = c.muted;
      ctx.font = "13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(t("cop_chart_empty"), w / 2, h / 2);
      return;
    }
    const maxV = Math.max(4, Math.ceil(Math.max(...vals) + 0.5));
    const step = maxV > 6 ? 2 : 1;
    const pad = { l: 30, r: 8, t: 10, b: 24 };
    const cw = w - pad.l - pad.r;
    const ch = h - pad.t - pad.b;
    const y = (v) => pad.t + ch - (Math.min(v, maxV) / maxV) * ch;

    ctx.font = "11px sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let v = 0; v <= maxV; v += step) {
      ctx.strokeStyle = c.grid;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(pad.l, Math.round(y(v)) + 0.5);
      ctx.lineTo(w - pad.r, Math.round(y(v)) + 0.5);
      ctx.stroke();
      ctx.fillStyle = c.muted;
      ctx.fillText(String(v), pad.l - 6, y(v));
    }

    const n = bars.length;
    const slot = cw / n;
    const gap = Math.max(1, slot * 0.18);
    const bw = Math.max(1.5, (slot - gap) / 2);
    const drawBar = (x, v, color) => {
      if (!isNum(v)) return;
      const top = y(Number(v));
      ctx.fillStyle = color;
      const r = Math.min(3, bw / 2);
      const bh = pad.t + ch - top;
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, top, bw, bh, [r, r, 0, 0]);
      else ctx.rect(x, top, bw, bh);
      ctx.fill();
    };
    bars.forEach((b, i) => {
      const x0 = pad.l + i * slot + gap / 2;
      drawBar(x0, b.air && b.air.cop, c.air);
      drawBar(x0 + bw, b.energy && b.energy.cop, c.energy);
    });

    // x labels: as many as fit.
    ctx.fillStyle = c.muted;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(cw / 34))));
    bars.forEach((b, i) => {
      if ((n - 1 - i) % every !== 0) return;
      ctx.fillText(barLabel(b, period), pad.l + i * slot + slot / 2, pad.t + ch + 6);
    });

    canvas.onpointermove = (ev) => {
      if (!tip) return;
      const r = canvas.getBoundingClientRect();
      const px = ev.clientX - r.left;
      const i = Math.floor((px - pad.l) / slot);
      if (i < 0 || i >= n) {
        tip.style.display = "none";
        return;
      }
      const b = bars[i];
      const row = (color, labelKey, p) => {
        const v = p && isNum(p.cop) ? fmt(p.cop, 2) : "—";
        const kwh =
          p && isNum(p.heat_kwh) && isNum(p.elec_kwh) ? ` · ${fmt(p.heat_kwh, 1)} / ${fmt(p.elec_kwh, 1)} kWh` : "";
        return NP.tipRow(color, t(labelKey), `${v}${kwh}`);
      };
      tip.innerHTML =
        `<strong>${escapeHtml(barTitle(b, period))}</strong>` +
        row(c.air, "cop_method_air", b.air) +
        row(c.energy, "cop_method_energy", b.energy);
      tip.style.display = "block";
      const tw = tip.offsetWidth || 180;
      tip.style.left = `${Math.min(Math.max(0, px + 12), w - tw)}px`;
      tip.style.top = "8px";
    };
    canvas.onpointerleave = () => {
      if (tip) tip.style.display = "none";
    };
  };

  function paint() {
    const entry = cache[current];
    const totals = document.getElementById("copTotals");
    if (totals) totals.innerHTML = entry ? NP.copTotalsHtml(entry.data) : "";
    NP.drawCopChart(entry ? entry.data : null, current);
  }

  async function load(period, force) {
    const entry = cache[period];
    if (!force && entry && Date.now() - entry.at < MAX_AGE_MS) return;
    if (inFlight) return;
    inFlight = NP.api(`cop/history?period=${period}`)
      .then((data) => {
        cache[period] = { at: Date.now(), data };
      })
      .catch(() => {})
      .finally(() => {
        inFlight = null;
      });
    await inFlight;
  }

  NP.renderCopCard = async function renderCopCard() {
    const card = document.getElementById("copCard");
    if (!card) return;
    const st = (NP.state && NP.state.stats24h) || {};
    const show = cardWanted(st);
    card.style.display = show ? "" : "none";
    if (!show) return;
    document.querySelectorAll("#copPeriodSegmented .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.copPeriod === current);
    });
    NP.paintLegendKeys(card);
    paint();
    await load(current, false);
    paint();
  };

  document.addEventListener("click", (ev) => {
    const btn = ev.target.closest && ev.target.closest("[data-cop-period]");
    if (!btn) return;
    const p = btn.dataset.copPeriod;
    if (!PERIODS.includes(p)) return;
    current = p;
    NP.renderCopCard();
  });

  window.addEventListener("resize", () => {
    if (cache[current]) NP.drawCopChart(cache[current].data, current);
  });
})();
