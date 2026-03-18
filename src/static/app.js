/**
 * Finance Tracker — Dashboard Application
 *
 * All user-supplied content (names, descriptions, etc.) is inserted via
 * textContent or setAttribute to prevent XSS. Structural HTML is built
 * programmatically with createElement / appendChild.
 *
 * Fetches from /api/v1/briefing (GET).
 * The briefing API returns camelCase keys via Pydantic alias_generator.
 *
 * Key camelCase mappings:
 *   change_pct      -> changePct
 *   signal_name     -> signalName
 *   captured_at     -> capturedAt
 *   fetched_at      -> fetchedAt
 *   previous_value  -> previousValue
 *   bank_name       -> bankName
 *   previous_rate   -> previousRate
 *   market_cap      -> marketCap
 *   btc_dominance   -> btcDominance
 *   peg_deviation   -> pegDeviation
 *   volume_24h      -> volume24h
 *
 * Briefing envelope shape:
 * {
 *   date, verdict, capturedAt, fetchedAt,
 *   summary: { headline, bullets, sentiment },
 *   markets: { indices, commodities, forex, crypto, stablecoins, sectors, globalCrypto },
 *   macro:   { indicators, centralBankRates, yieldCurve },
 *   risk:    { signals, verdict, overallSeverity }
 * }
 */

"use strict";

/* ============================================================
   CONFIG
   ============================================================ */
const CONFIG = {
  BRIEFING_URL:     "/api/v1/briefing",
  GENERATE_URL:     "/api/v1/briefing/generate",
  TRADE_URL:        "/api/v1/trade",
  REFRESH_INTERVAL: 15 * 60 * 1000,
};

/* ============================================================
   NUMBER FORMATTERS
   ============================================================ */

function formatPrice(num, prefix) {
  if (num == null || Number.isNaN(Number(num))) return "\u2014";
  var p = prefix != null ? prefix : "";
  const n = Number(num);
  if (Math.abs(n) >= 1) {
    return p + new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(n);
  }
  return p + new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 4,
    maximumFractionDigits: 6,
  }).format(n);
}

function formatPercent(num) {
  if (num == null || Number.isNaN(Number(num))) return "\u2014";
  const n = Number(num);
  const sign = n >= 0 ? "+" : "";
  return sign + new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(n) + "%";
}

function formatChange(num) {
  if (num == null || Number.isNaN(Number(num))) return "\u2014";
  const n = Number(num);
  const sign = n >= 0 ? "+" : "";
  if (Math.abs(n) >= 1) {
    return sign + new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(n);
  }
  return sign + new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 4,
    maximumFractionDigits: 6,
  }).format(n);
}

function formatLarge(num) {
  if (num == null || Number.isNaN(Number(num))) return "\u2014";
  const n = Number(num);
  if (n >= 1e12) return "$" + (n / 1e12).toFixed(2) + "T";
  if (n >= 1e9)  return "$" + (n / 1e9).toFixed(2) + "B";
  if (n >= 1e6)  return "$" + (n / 1e6).toFixed(2) + "M";
  return "$" + n.toFixed(0);
}

function formatMacroValue(value, unit) {
  if (value == null || Number.isNaN(Number(value))) return "\u2014";
  const n = Number(value);
  if (unit === "percent" || unit === "%") {
    return new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(n) + "%";
  }
  if (unit === "index") {
    return new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    }).format(n);
  }
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(n);
}

function formatTimestamp(isoString) {
  if (!isoString) return "\u2014";
  try {
    return new Date(isoString).toLocaleString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZoneName: "short",
    });
  } catch (_) {
    return String(isoString);
  }
}

function formatDate(dateStr) {
  if (!dateStr) return "\u2014";
  try {
    const parts = String(dateStr).substring(0, 10).split("-");
    const d = new Date(
      Number(parts[0]),
      Number(parts[1]) - 1,
      Number(parts[2])
    );
    return d.toLocaleDateString("en-US", {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric",
    });
  } catch (_) {
    return String(dateStr);
  }
}

/* ============================================================
   CLASS HELPERS
   ============================================================ */

function changeClass(num) {
  const n = Number(num);
  if (n > 0) return "pos";
  if (n < 0) return "neg";
  return "neu";
}

function severityClass(severity) {
  if (!severity) return "na";
  const s = String(severity).toLowerCase();
  return ["low", "medium", "high", "critical"].includes(s) ? s : "na";
}


/* ============================================================
   DOM HELPERS
   ============================================================ */

function el(id) {
  return document.getElementById(id);
}

/** Create an element, set className, optionally set textContent. */
function mkEl(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

/** Append multiple children to a parent. */
function append(parent) {
  const children = Array.prototype.slice.call(arguments, 1);
  children.forEach(function(child) {
    if (child != null) parent.appendChild(child);
  });
  return parent;
}

/** Replace all children of a container. */
function replaceChildren(container, newChild) {
  while (container.firstChild) container.removeChild(container.firstChild);
  if (newChild) container.appendChild(newChild);
}

/** Set text of element by ID. */
function setText(id, text) {
  const node = el(id);
  if (node) node.textContent = text;
}

/* ============================================================
   TABLE BUILDER HELPERS
   ============================================================ */

/**
 * Build a <tbody> row from an array of cell specs.
 * Each spec: { text, className }
 */
function buildRow(cells) {
  const tr = document.createElement("tr");
  cells.forEach(function(spec) {
    const td = document.createElement("td");
    if (spec.className) td.className = spec.className;
    if (spec.text != null) td.textContent = String(spec.text);
    if (spec.child) td.appendChild(spec.child);
    tr.appendChild(td);
  });
  return tr;
}

/** Build a no-data <tr> spanning colSpan columns. */
function noDataRow(colSpan, message) {
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = colSpan;
  td.className = "no-data";
  td.textContent = message || t("noData");
  tr.appendChild(td);
  return tr;
}

/* ============================================================
   RENDER: HEADER
   ============================================================ */

function renderHeader(briefing) {
  setText("header-date", tFormatDate(briefing.date));
  const capturedAt = briefing.capturedAt || briefing.captured_at || briefing.fetchedAt;
  setText("header-updated", t("lastUpdated") + " " + tFormatTimestamp(capturedAt));
  setText("footer-updated", t("lastUpdated") + " " + tFormatTimestamp(capturedAt));

  const verdict = String(briefing.verdict || "NEUTRAL").toUpperCase();
  const badge = el("verdict-badge");
  if (badge) {
    badge.textContent = tVerdict(verdict);
    badge.className = "verdict-badge";
    if (verdict === "RISK_ON")       badge.classList.add("risk-on");
    else if (verdict === "RISK_OFF") badge.classList.add("risk-off");
    else                             badge.classList.add("neutral");
    badge.setAttribute("aria-label", "Market verdict: " + verdict);
  }
  var hint = el("verdict-hint");
  if (hint) {
    hint.textContent = tVerdictHint(verdict);
  }
}

/* ============================================================
   RENDER: EXECUTIVE SUMMARY
   ============================================================ */

function renderSummary(briefing) {
  const container = el("summary-content");
  if (!container) return;

  const raw = briefing.summary || briefing.executive_summary;

  if (!raw) {
    replaceChildren(container, mkEl("p", "no-data", t("noSummary")));
    return;
  }

  const frag = document.createDocumentFragment();

  if (typeof raw === "string") {
    const p = mkEl("p", "summary-text", raw);
    frag.appendChild(p);
  } else {
    if (raw.headline) {
      frag.appendChild(mkEl("p", "summary-headline", raw.headline));
    }
    const bullets = raw.bullets || [];
    if (bullets.length > 0) {
      const ul = document.createElement("ul");
      ul.className = "summary-bullets";
      bullets.forEach(function(b) {
        ul.appendChild(mkEl("li", null, b));
      });
      frag.appendChild(ul);
    }
    if (raw.sentiment) {
      const p = document.createElement("p");
      p.className = "yield-status";
      p.style.marginTop = "6px";
      p.textContent = t("sentiment") + " ";
      const strong = mkEl("strong", null, raw.sentiment);
      p.appendChild(strong);
      frag.appendChild(p);
    }
  }

  replaceChildren(container, frag);
}

/* ============================================================
   RENDER: MARKET TABLES
   ============================================================ */


/**
 * Build name cell: name + symbol + optional hint.
 */
function nameCell(name, symbol) {
  const td = document.createElement("td");
  const nameDiv = mkEl("div", "name-col", name);
  td.appendChild(nameDiv);
  var hint = tHint(symbol);
  if (hint) {
    td.appendChild(mkEl("div", "symbol", hint));
  } else if (symbol && symbol !== name) {
    td.appendChild(mkEl("div", "symbol", symbol));
  }
  return td;
}

/* Unit labels for known symbols */
var SYMBOL_UNITS = {
  "GC=F": "$/oz", "SI=F": "$/oz", "PL=F": "$/oz", "PA=F": "$/oz",
  "CL=F": "$/bbl", "BZ=F": "$/bbl",
  "NG=F": "$/MMBtu",
  "HG=F": "$/lb",
  "^GSPC": "pts", "^DJI": "pts", "^IXIC": "pts", "^RUT": "pts",
};

/* Whether a symbol's price should show "$" prefix */
function pricePrefix(symbol, assetClass) {
  var s = String(symbol);
  // Forex rates are ratios, not dollar prices
  if (assetClass === "forex" || s.indexOf("=X") !== -1 || s === "DX-Y.NYB") return "";
  return "$";
}

/**
 * Build a <tbody> for a standard market table (name | price | pct).
 * @param {Array}  items
 * @param {boolean} showAbsChange - whether to include an absolute change column
 * @param {string}  assetClass - optional asset class hint for formatting
 */
function buildMarketTbody(items, showAbsChange, assetClass) {
  const tbody = document.createElement("tbody");
  const colCount = showAbsChange ? 4 : 3;

  if (!items || items.length === 0) {
    tbody.appendChild(noDataRow(colCount));
    return tbody;
  }

  items.forEach(function(item) {
    const name      = String(item.name || item.symbol || "\u2014");
    const symbol    = String(item.symbol || "");
    const price     = item.price;
    const changePct = item.changePct != null ? item.changePct : item.change_pct;
    var   changeAbs = item.changeAbs != null ? item.changeAbs
                    : item.change_abs != null ? item.change_abs : null;
    // Compute absolute change from price and previous_close if not provided
    if (changeAbs == null && price != null) {
      var prevClose = item.previousClose != null ? item.previousClose : item.previous_close;
      if (prevClose != null) changeAbs = price - prevClose;
    }
    const cls       = changeClass(changePct);

    const tr = document.createElement("tr");

    // Name column
    tr.appendChild(nameCell(name, symbol));

    // Price — with "$" prefix for non-forex assets
    var pfx = pricePrefix(symbol, assetClass);
    const tdPrice = document.createElement("td");
    tdPrice.className = "right num";
    tdPrice.textContent = formatPrice(price, pfx);
    tr.appendChild(tdPrice);

    // Absolute change (optional) — with unit suffix for commodities/indices
    if (showAbsChange) {
      var unit = SYMBOL_UNITS[symbol] || "";
      var absText = "\u2014";
      if (changeAbs != null) {
        absText = formatChange(changeAbs);
        if (unit && unit !== "pts") absText += " " + unit;
      }
      const tdAbs = document.createElement("td");
      tdAbs.className = "right num " + cls;
      tdAbs.textContent = absText;
      tr.appendChild(tdAbs);
    }

    // Percent change
    const tdPct = document.createElement("td");
    tdPct.className = "right num " + cls;
    tdPct.textContent = formatPercent(changePct);
    tr.appendChild(tdPct);

    tbody.appendChild(tr);
  });

  return tbody;
}

/** Replace tbody content of an existing table element. */
function replaceTableBody(tableEl, newTbody) {
  const old = tableEl.querySelector("tbody");
  if (old) tableEl.replaceChild(newTbody, old);
  else tableEl.appendChild(newTbody);
}

function renderIndices(markets) {
  const tbl = document.querySelector("#indices-content table");
  if (!tbl) return;
  const items = markets.indices || markets.equityIndices || [];
  replaceTableBody(tbl, buildMarketTbody(items, true, "equity_index"));
}

function renderCommodities(markets) {
  const tbl = document.querySelector('[aria-label="Commodity prices"]');
  if (!tbl) return;
  const items = markets.commodities || [];
  replaceTableBody(tbl, buildMarketTbody(items, true, "commodity"));
}

function renderForex(markets) {
  const tbl = document.querySelector('[aria-label="Foreign exchange rates"]');
  if (!tbl) return;
  const items = markets.forex || [];
  replaceTableBody(tbl, buildMarketTbody(items, false, "forex"));
}

var STABLECOIN_SYMBOLS = ["USDT", "USDC", "DAI", "FDUSD", "USDE", "BUSD", "TUSD", "FRAX"];

function renderCrypto(markets) {
  const tbl = document.querySelector('[aria-label="Cryptocurrency prices"]');
  if (tbl) {
    const allCrypto = markets.crypto || [];
    // Filter out stablecoins — they belong in the stablecoin section
    const items = allCrypto.filter(function(c) {
      var sym = String(c.symbol || "").toUpperCase();
      return STABLECOIN_SYMBOLS.indexOf(sym) === -1;
    });
    replaceTableBody(tbl, buildMarketTbody(items, false, "crypto"));
  }

  // Global crypto meta line
  const metaEl = el("crypto-meta");
  if (metaEl) {
    const gc = markets.globalCrypto || markets.global_crypto;
    if (gc) {
      const parts = [];
      const mcap   = gc.totalMarketCap || gc.total_market_cap;
      const btcDom = gc.btcDominance   || gc.btc_dominance;
      if (mcap)   parts.push(t("totalMarketCap") + " " + formatLarge(mcap));
      if (btcDom) parts.push(t("btcDominance") + " " + Number(btcDom).toFixed(1) + "%");
      metaEl.textContent = parts.join(" \u00b7 ");
    } else {
      metaEl.textContent = "";
    }
  }
}

function renderSectors(markets) {
  const col = el("sectors-col");
  if (!col) return;

  const sectors = (markets && markets.sectors) || [];
  while (col.firstChild) col.removeChild(col.firstChild);

  if (sectors.length === 0) return;

  col.appendChild(mkEl("h2", "section-label", t("sectors")));

  const tbl = document.createElement("table");
  tbl.className = "data-table";
  tbl.setAttribute("aria-label", "Sector performance");

  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  const th1 = mkEl("th", null, t("thSector"));
  const th2 = mkEl("th", "right", t("thChgPct"));
  headRow.appendChild(th1);
  headRow.appendChild(th2);
  thead.appendChild(headRow);
  tbl.appendChild(thead);

  const tbody = document.createElement("tbody");
  sectors.forEach(function(s) {
    const name      = String(s.name || s.symbol || "\u2014");
    const changePct = s.changePct != null ? s.changePct : s.change_pct;
    const cls       = changeClass(changePct);

    const tr  = document.createElement("tr");
    const td1 = mkEl("td", "name-col", name);
    const td2 = mkEl("td", "right num " + cls, formatPercent(changePct));
    tr.appendChild(td1);
    tr.appendChild(td2);
    tbody.appendChild(tr);
  });

  tbl.appendChild(tbody);
  col.appendChild(tbl);
}

function renderStablecoins(markets) {
  const col = el("stablecoin-col");
  if (!col) return;

  const items = (markets && (markets.stablecoins || markets.stablecoin)) || [];
  while (col.firstChild) col.removeChild(col.firstChild);

  if (items.length === 0) return;

  col.appendChild(mkEl("h2", "section-label", t("stablecoins")));

  const tbl = document.createElement("table");
  tbl.className = "data-table";
  tbl.setAttribute("aria-label", "Stablecoin peg status");

  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  headRow.appendChild(mkEl("th", null, t("thName")));
  headRow.appendChild(mkEl("th", "right", t("thPrice")));
  headRow.appendChild(mkEl("th", "right", t("thPeg")));
  thead.appendChild(headRow);
  tbl.appendChild(thead);

  const tbody = document.createElement("tbody");
  items.forEach(function(s) {
    const name  = String(s.name || s.symbol || "\u2014");
    const price = s.price;
    const dev   = s.pegDeviation != null ? s.pegDeviation
                : s.peg_deviation != null ? s.peg_deviation : null;

    const devAbs = dev != null ? Math.abs(Number(dev)) : null;
    let pegClass  = "peg-ok";
    let pegStatus = t("pegHealthy");
    if (devAbs != null) {
      if (devAbs >= 0.01)       { pegClass = "peg-off";  pegStatus = t("pegDepegged"); }
      else if (devAbs >= 0.005) { pegClass = "peg-warn"; pegStatus = t("pegStressed"); }
    }

    const tr  = document.createElement("tr");
    const td1 = mkEl("td", "name-col", name);
    const td2 = mkEl("td", "right num", formatPrice(price, "$"));
    const td3 = document.createElement("td");
    td3.className = "right";
    td3.style.fontSize = "12px";
    td3.textContent = pegStatus;
    td3.classList.add(pegClass);

    tr.appendChild(td1);
    tr.appendChild(td2);
    tr.appendChild(td3);
    tbody.appendChild(tr);
  });

  tbl.appendChild(tbody);
  col.appendChild(tbl);
}

/* ============================================================
   RENDER: RISK DASHBOARD
   ============================================================ */

function renderRisk(risk) {
  const grid = el("risk-grid");
  if (!grid) return;

  const signals = (risk && risk.signals) || [];
  while (grid.firstChild) grid.removeChild(grid.firstChild);

  if (signals.length === 0) {
    grid.appendChild(
      append(mkEl("div", "risk-card"), mkEl("p", "no-data", t("noRiskSignals")))
    );
    return;
  }

  signals.forEach(function(sig) {
    const rawName = sig.signalName || sig.signal_name || sig.name || "Unknown";
    const sigLabel = String(rawName)
      .replace(/_/g, " ")
      .replace(/\b\w/g, function(c) { return c.toUpperCase(); });

    const severity = sig.severity || "na";
    const sev      = severityClass(severity);
    const sevLbl   = tSeverity(severity);
    const desc     = String(sig.description || "");
    var context    = tRiskCtx(rawName);

    let displayValue = "\u2014";
    if (sig.value != null && !Number.isNaN(Number(sig.value))) {
      displayValue = new Intl.NumberFormat("en-US", {
        minimumFractionDigits: 0,
        maximumFractionDigits: 1,
      }).format(Number(sig.value));
    }

    const card = mkEl("div", "risk-card");

    // Header: dot + signal name
    const header = mkEl("div", "risk-card-header");
    const dot = mkEl("div", "risk-dot " + sev);
    dot.setAttribute("aria-hidden", "true");
    header.appendChild(dot);
    header.appendChild(mkEl("span", "risk-signal-name", sigLabel));
    card.appendChild(header);

    // Value
    card.appendChild(mkEl("div", "risk-value num", displayValue));

    // Severity tag
    card.appendChild(mkEl("span", "risk-severity-tag " + sev, sevLbl));

    // Description
    card.appendChild(mkEl("div", "risk-desc", desc));

    // Contextual explanation
    if (context) {
      card.appendChild(mkEl("div", "risk-context", context));
    }

    grid.appendChild(card);
  });
}

/* ============================================================
   RENDER: MACRO INDICATORS
   ============================================================ */

function renderMacro(macro) {
  const tbody = el("macro-body");
  if (!tbody) return;

  const indicators = (macro && (macro.indicators || macro.macroIndicators)) || [];
  while (tbody.firstChild) tbody.removeChild(tbody.firstChild);

  if (indicators.length === 0) {
    tbody.appendChild(noDataRow(3, t("noMacro")));
  } else {
    indicators.forEach(function(ind) {
      const name  = String(ind.name || ind.indicatorId || ind.indicator_id || "\u2014");
      const value = ind.value;
      const unit  = ind.unit || "percent";
      const prev  = ind.previousValue != null ? ind.previousValue
                  : ind.previous_value != null ? ind.previous_value : null;

      const tr = document.createElement("tr");

      const td1 = mkEl("td", null, name);

      const td2 = document.createElement("td");
      td2.style.textAlign = "right";
      td2.style.fontFamily = "'SF Mono','Menlo','Monaco',monospace";
      td2.style.fontVariantNumeric = "tabular-nums";
      td2.style.fontWeight = "600";
      td2.textContent = formatMacroValue(value, unit);

      const td3 = document.createElement("td");
      td3.className = "delta-cell";
      if (prev != null && value != null) {
        const delta = Number(value) - Number(prev);
        td3.textContent = delta === 0 ? "\u2014" : formatChange(delta);
        td3.classList.add(changeClass(delta));
      }

      tr.appendChild(td1);
      tr.appendChild(td2);
      tr.appendChild(td3);
      tbody.appendChild(tr);
    });
  }

  // Yield curve
  const yc = macro && (macro.yieldCurve || macro.yield_curve);
  const ycEl = el("yield-curve-status");
  if (ycEl) {
    if (yc) {
      const spread = yc.spread2y10y != null ? yc.spread2y10y
                   : yc.spread_2y10y != null ? yc.spread_2y10y
                   : yc.spread != null ? yc.spread : null;
      const status   = yc.status || (yc.inverted ? "inverted" : "normal");
      const inverted = yc.inverted === true || status === "inverted";
      let text = t("yieldCurve") + " " + status;
      if (spread != null) {
        text += " \u00b7 " + t("spread2y10y") + " " + Number(spread).toFixed(0) + " bps";
      }
      ycEl.textContent = text;
      ycEl.style.color = inverted ? "#dc2626" : "";
    } else {
      ycEl.textContent = "";
    }
  }
}

function renderCBRates(macro) {
  const tbody = el("cb-rates-body");
  if (!tbody) return;

  const rates = (macro && (macro.centralBankRates || macro.central_bank_rates)) || [];
  while (tbody.firstChild) tbody.removeChild(tbody.firstChild);

  if (rates.length === 0) {
    tbody.appendChild(noDataRow(3, t("noCBData")));
    return;
  }

  rates.forEach(function(cb) {
    const bank = String(cb.bankName || cb.bank_name || cb.country || "\u2014");
    const rate = cb.rate;
    const prev = cb.previousRate != null ? cb.previousRate
               : cb.previous_rate != null ? cb.previous_rate : null;

    const formatted = rate != null ? Number(rate).toFixed(2) + "%" : "\u2014";

    const tr = document.createElement("tr");

    const td1 = mkEl("td", null, bank);

    const td2 = document.createElement("td");
    td2.style.textAlign = "right";
    td2.style.fontFamily = "'SF Mono','Menlo','Monaco',monospace";
    td2.style.fontVariantNumeric = "tabular-nums";
    td2.style.fontWeight = "600";
    td2.textContent = formatted;

    const td3 = document.createElement("td");
    td3.className = "delta-cell";
    if (prev != null && rate != null) {
      const delta = Number(rate) - Number(prev);
      td3.textContent = delta === 0 ? "\u2014" : formatChange(delta);
      if (delta !== 0) td3.classList.add(changeClass(delta));
    }

    tr.appendChild(td1);
    tr.appendChild(td2);
    tr.appendChild(td3);
    tbody.appendChild(tr);
  });
}

/* ============================================================
   RENDER: ENERGY
   ============================================================ */

const UNIT_LABELS = {
  usd_per_barrel: "$/bbl",
  usd_per_mmbtu:  "$/MMBtu",
  usd_per_gallon: "$/gal",
};

function renderEnergy(energyItems) {
  const tbody = el("energy-body");
  if (!tbody) return;
  while (tbody.firstChild) tbody.removeChild(tbody.firstChild);

  if (!energyItems || energyItems.length === 0) {
    tbody.appendChild(noDataRow(3, t("noEnergy")));
    return;
  }

  energyItems.forEach(function(item) {
    const commodity = String(item.commodity || "");
    const name      = tCommodity(commodity) ||
                      commodity.replace(/_/g, " ").replace(/\b\w/g, function(c) { return c.toUpperCase(); }) ||
                      "\u2014";
    const price     = item.price;
    const changePct = item.changePct != null ? item.changePct : item.change_pct;
    const unit      = String(item.unit || "");
    const cls       = changeClass(changePct);
    const unitLabel = UNIT_LABELS[unit] || unit;

    const tr = document.createElement("tr");

    const td1 = document.createElement("td");
    td1.appendChild(mkEl("div", "name-col", name));
    if (unitLabel) td1.appendChild(mkEl("div", "symbol", unitLabel));

    const td2 = mkEl("td", "right num", formatPrice(price, "$"));
    const td3 = mkEl("td", "right num " + cls, formatPercent(changePct));

    tr.appendChild(td1);
    tr.appendChild(td2);
    tr.appendChild(td3);
    tbody.appendChild(tr);
  });
}

/* ============================================================
   RENDER: PREDICTION MARKETS
   ============================================================ */

function renderPredictions(items) {
  const list = el("predictions-list");
  if (!list) return;
  while (list.firstChild) list.removeChild(list.firstChild);

  if (!items || items.length === 0) {
    const li = document.createElement("li");
    li.className = "prediction-item";
    li.appendChild(mkEl("span", "no-data", t("noPredictions")));
    list.appendChild(li);
    return;
  }

  items.forEach(function(item) {
    const question    = String(item.question || "\u2014");
    const probability = item.probability != null ? Number(item.probability) : null;
    const category    = String(item.category || "");
    const volume      = item.volume24h || item.volume_24h || item.volume || null;

    const pct      = probability != null ? Math.round(probability * 100) : null;
    const barWidth = pct != null ? Math.min(pct, 100) : 0;
    const pctLabel = pct != null ? pct + "%" : "\u2014";

    const li = document.createElement("li");
    li.className = "prediction-item";

    // Left column: question + meta
    const leftDiv = document.createElement("div");
    leftDiv.appendChild(mkEl("div", "prediction-question", question));
    if (category) leftDiv.appendChild(mkEl("div", "prediction-volume", category));
    if (volume != null) leftDiv.appendChild(mkEl("div", "prediction-volume", "Vol: " + formatLarge(volume)));

    // Bar
    const barWrap = document.createElement("div");
    barWrap.className = "prediction-bar-wrap";
    barWrap.setAttribute("role", "progressbar");
    barWrap.setAttribute("aria-valuenow", String(barWidth));
    barWrap.setAttribute("aria-valuemin", "0");
    barWrap.setAttribute("aria-valuemax", "100");
    barWrap.setAttribute("aria-label", question + ": " + pctLabel);

    const barFill = mkEl("div", "prediction-bar-fill");
    barFill.style.width = barWidth + "%";
    barWrap.appendChild(barFill);

    // Percentage label
    const pctEl = mkEl("div", "prediction-pct num", pctLabel);

    li.appendChild(leftDiv);
    li.appendChild(barWrap);
    li.appendChild(pctEl);
    list.appendChild(li);
  });
}

/* ============================================================
   RENDER: MARKET INSIGHTS (correlation analysis)
   ============================================================ */

function _findItem(items, symbol) {
  if (!items) return null;
  for (var i = 0; i < items.length; i++) {
    if (items[i].symbol === symbol) return items[i];
  }
  return null;
}

function _chgDir(item) {
  if (!item) return 0;
  var c = item.changePct != null ? item.changePct : item.change_pct;
  if (c == null) return 0;
  return Number(c) > 0 ? 1 : (Number(c) < 0 ? -1 : 0);
}

function _buildInsightCard(dotClass, label, status, detail, context) {
  var card = mkEl("div", "insight-card");
  var header = mkEl("div", "insight-card-header");
  var dot = mkEl("div", "insight-dot " + dotClass);
  header.appendChild(dot);
  header.appendChild(mkEl("span", "insight-label", label));
  card.appendChild(header);
  card.appendChild(mkEl("div", "insight-status", status));
  if (detail) card.appendChild(mkEl("div", "insight-detail", detail));
  if (context) card.appendChild(mkEl("div", "insight-context", context));
  return card;
}

function renderInsights(briefing) {
  var grid = el("insights-grid");
  if (!grid) return;
  while (grid.firstChild) grid.removeChild(grid.firstChild);

  var markets = briefing.markets || {};
  var indices = markets.indices || [];
  var commodities = markets.commodities || [];
  var forex = markets.forex || [];
  var crypto = markets.crypto || [];

  var spx = _findItem(indices, "^GSPC");
  var gold = _findItem(commodities, "GC=F");
  var oil = _findItem(commodities, "CL=F");
  var dxy = _findItem(forex, "DX-Y.NYB");
  var btc = _findItem(crypto, "BTC") || _findItem(crypto, "bitcoin");
  var nasdaq = _findItem(indices, "^IXIC");

  // Find VIX from risk signals or commodities
  var vixValue = null;
  var riskSignals = (briefing.risk || {}).signals || [];
  for (var i = 0; i < riskSignals.length; i++) {
    var sn = riskSignals[i].signalName || riskSignals[i].signal_name;
    if (sn === "vix") { vixValue = riskSignals[i].value; break; }
  }

  // 1. DXY vs Gold
  if (dxy || gold) {
    var dDir = _chgDir(dxy), gDir = _chgDir(gold);
    var dotCls = "neutral", statusText, detailText = "";
    if (dDir !== 0 && gDir !== 0) {
      if (dDir > 0 && gDir > 0) {
        dotCls = "alert"; statusText = t("insightDxyGoldAlert");
      } else if (dDir < 0 && gDir < 0) {
        dotCls = "watch"; statusText = t("insightDxyGoldWatch");
      } else {
        dotCls = "normal"; statusText = t("insightDxyGoldNormal");
      }
    } else {
      statusText = t("insightDxyGoldNormal");
    }
    if (dxy) detailText += "DXY: " + formatPercent(_chgDir(dxy) ? (dxy.changePct != null ? dxy.changePct : dxy.change_pct) : 0);
    if (gold) detailText += "  Gold: " + formatPercent(gold.changePct != null ? gold.changePct : gold.change_pct);
    grid.appendChild(_buildInsightCard(dotCls, t("insightDxyGold"), statusText, detailText, t("insightDxyGoldCtx")));
  }

  // 2. S&P vs VIX
  if (spx) {
    var sDir = _chgDir(spx);
    var vDir = vixValue != null && vixValue > 20 ? 1 : -1;  // simplified
    var dotCls2 = "normal", statusText2;
    if (sDir < 0 && vixValue != null && vixValue < 18) {
      dotCls2 = "watch"; statusText2 = t("insightSpxVixAlert");
    } else if (sDir > 0 && vixValue != null && vixValue > 22) {
      dotCls2 = "watch"; statusText2 = t("insightSpxVixWatch");
    } else {
      dotCls2 = "normal"; statusText2 = t("insightSpxVixNormal");
    }
    var detail2 = "S&P 500: " + formatPercent(spx.changePct != null ? spx.changePct : spx.change_pct);
    if (vixValue != null) detail2 += "  VIX: " + Number(vixValue).toFixed(1);
    grid.appendChild(_buildInsightCard(dotCls2, t("insightSpxVix"), statusText2, detail2, t("insightSpxVixCtx")));
  }

  // 3. BTC vs NASDAQ
  if (btc && nasdaq) {
    var bDir = _chgDir(btc), nDir = _chgDir(nasdaq);
    var dotCls3 = "neutral", statusText3;
    if (bDir !== 0 && nDir !== 0 && bDir === nDir) {
      dotCls3 = "normal"; statusText3 = t("insightBtcNasdaqCorr");
    } else if (bDir !== 0 && nDir !== 0 && bDir !== nDir) {
      dotCls3 = "watch"; statusText3 = t("insightBtcNasdaqDiv");
    } else {
      dotCls3 = "neutral"; statusText3 = t("insightBtcNasdaqCorr");
    }
    var detail3 = "BTC: " + formatPercent(btc.changePct != null ? btc.changePct : btc.change_pct);
    detail3 += "  NASDAQ: " + formatPercent(nasdaq.changePct != null ? nasdaq.changePct : nasdaq.change_pct);
    grid.appendChild(_buildInsightCard(dotCls3, t("insightBtcNasdaq"), statusText3, detail3, t("insightBtcNasdaqCtx")));
  }

  // 4. Oil vs Dollar
  if (oil && dxy) {
    var oDir = _chgDir(oil), dDir2 = _chgDir(dxy);
    var dotCls4 = "neutral", statusText4;
    if (oDir > 0 && dDir2 > 0) {
      dotCls4 = "watch"; statusText4 = t("insightOilDollarBoth");
    } else {
      dotCls4 = "normal"; statusText4 = t("insightOilDollarNorm");
    }
    var detail4 = "WTI: " + formatPercent(oil.changePct != null ? oil.changePct : oil.change_pct);
    detail4 += "  DXY: " + formatPercent(dxy.changePct != null ? dxy.changePct : dxy.change_pct);
    grid.appendChild(_buildInsightCard(dotCls4, t("insightOilDollar"), statusText4, detail4, t("insightOilDollarCtx")));
  }

  // 5. S&P 52-week position
  if (spx && spx.price) {
    var high52 = spx.fiftyTwoWeekHigh || spx.fifty_two_week_high;
    if (high52) {
      var pctFromHigh = ((spx.price - high52) / high52) * 100;
      var dotCls5, statusText5;
      if (pctFromHigh > -3) {
        dotCls5 = "normal"; statusText5 = t("insightNearHigh");
      } else if (pctFromHigh > -5) {
        dotCls5 = "neutral"; statusText5 = t("insightPullback");
      } else if (pctFromHigh > -10) {
        dotCls5 = "watch"; statusText5 = t("insightPullback");
      } else if (pctFromHigh > -20) {
        dotCls5 = "alert"; statusText5 = t("insightCorrection");
      } else {
        dotCls5 = "alert"; statusText5 = t("insightBearMarket");
      }
      var detail5 = "S&P 500: $" + formatPrice(spx.price) + "  52w High: $" + formatPrice(high52) + " (" + pctFromHigh.toFixed(1) + "%)";
      grid.appendChild(_buildInsightCard(dotCls5, t("insightSpx52w"), statusText5, detail5, t("insightSpx52wCtx")));
    }
  }

  if (!grid.firstChild) {
    grid.appendChild(mkEl("div", "insight-card", t("noData")));
  }
}

/* ============================================================
   RENDER: READING GUIDE
   ============================================================ */

function renderReadingGuide() {
  var container = el("reading-guide-content");
  if (!container) return;
  while (container.firstChild) container.removeChild(container.firstChild);

  var tips = [
    { title: "tipMarketOrder", body: "tipMarketOrderBody" },
    { title: "tipRedFlags",    body: "tipRedFlagsBody" },
    { title: "tipGreenFlags",  body: "tipGreenFlagsBody" },
    { title: "tipDailyRoutine",body: "tipDailyRoutineBody" },
  ];

  tips.forEach(function(tip) {
    var div = mkEl("div", "reading-tip");
    div.appendChild(mkEl("div", "reading-tip-title", t(tip.title)));
    var bodyEl = mkEl("div", "reading-tip-body");
    // Preserve newlines
    var lines = t(tip.body).split("\n");
    lines.forEach(function(line, idx) {
      if (idx > 0) bodyEl.appendChild(document.createElement("br"));
      bodyEl.appendChild(document.createTextNode(line));
    });
    div.appendChild(bodyEl);
    container.appendChild(div);
  });
}

/* ============================================================
   MAIN RENDER PIPELINE
   ============================================================ */

function renderDashboard(briefing, tradeData) {
  renderHeader(briefing);
  renderSummary(briefing);

  const markets = briefing.markets || {};
  renderIndices(markets);
  renderCommodities(markets);
  renderCrypto(markets);
  renderForex(markets);
  renderSectors(markets);
  renderStablecoins(markets);

  const risk = briefing.risk || {};
  renderRisk(risk);

  renderInsights(briefing);
  renderReadingGuide();

  const macro = briefing.macro || {};
  renderMacro(macro);
  renderCBRates(macro);

  // Energy: briefing.trade.energy (spec) or tradeData.energy (trade API)
  const tradeSrc = briefing.trade || {};
  const energyItems =
    (tradeSrc.energy && tradeSrc.energy.length > 0 ? tradeSrc.energy : null) ||
    (tradeData && tradeData.energy && tradeData.energy.length > 0 ? tradeData.energy : null) ||
    [];
  renderEnergy(energyItems);

  // Predictions: briefing.trade.predictionMarkets | prediction_markets (spec) or tradeData.predictions (API)
  const predictionItems =
    (tradeSrc.predictionMarkets && tradeSrc.predictionMarkets.length > 0 ? tradeSrc.predictionMarkets : null) ||
    (tradeSrc.prediction_markets && tradeSrc.prediction_markets.length > 0 ? tradeSrc.prediction_markets : null) ||
    (tradeData && tradeData.predictions && tradeData.predictions.length > 0 ? tradeData.predictions : null) ||
    [];
  renderPredictions(predictionItems);
}

/* ============================================================
   STATUS BAR
   ============================================================ */

function setStatus(message, isError) {
  const bar = el("status-bar");
  if (!bar) return;
  bar.textContent = message;
  bar.className = isError ? "error" : "";
}

function clearStatus() {
  const bar = el("status-bar");
  if (bar) { bar.textContent = ""; bar.className = ""; }
}

/* ============================================================
   API CALLS
   ============================================================ */

async function fetchBriefing() {
  const res = await fetch(CONFIG.BRIEFING_URL, {
    headers: { "Accept": "application/json" },
  });
  if (!res.ok) {
    throw new Error("GET /api/v1/briefing returned HTTP " + res.status);
  }
  return res.json();
}

async function generateBriefing() {
  const res = await fetch(CONFIG.GENERATE_URL, {
    method: "POST",
    headers: { "Accept": "application/json" },
  });
  if (!res.ok) {
    throw new Error("POST /api/v1/briefing/generate returned HTTP " + res.status);
  }
  return res.json();
}

async function fetchTrade() {
  try {
    const res = await fetch(CONFIG.TRADE_URL, {
      headers: { "Accept": "application/json" },
    });
    if (!res.ok) return null;
    return res.json();
  } catch (_) {
    return null;
  }
}

/* ============================================================
   LOAD FLOW
   ============================================================ */

async function loadDashboard(forceGenerate) {
  const btn = el("btn-refresh");
  if (btn) btn.disabled = true;

  setStatus(t("loading"));

  try {
    let briefing;

    if (forceGenerate) {
      setStatus(t("generating"));
      briefing = await generateBriefing();
    } else {
      briefing = await fetchBriefing();

      // If no market data present, auto-generate
      const markets = briefing.markets || {};
      const hasMarkets = Object.values(markets).some(function(v) {
        return Array.isArray(v) && v.length > 0;
      });

      if (!hasMarkets) {
        setStatus(t("noBriefing"));
        briefing = await generateBriefing();
      }
    }

    const tradeData = await fetchTrade();
    window._lastBriefing = briefing;
    window._lastTradeData = tradeData;
    renderDashboard(briefing, tradeData);
    clearStatus();
  } catch (err) {
    console.error("[FinanceTracker]", err);
    setStatus(t("errorFetch") + (err && err.message ? err.message : ""), true);
  } finally {
    if (btn) btn.disabled = false;
  }
}

/* ============================================================
   AUTO-REFRESH
   ============================================================ */

var refreshTimer = null;

function scheduleRefresh() {
  if (refreshTimer) clearInterval(refreshTimer);
  refreshTimer = setInterval(function() {
    loadDashboard(false);
  }, CONFIG.REFRESH_INTERVAL);
}

/* ============================================================
   BOOT
   ============================================================ */

document.addEventListener("DOMContentLoaded", function() {
  const btn = el("btn-refresh");
  if (btn) {
    btn.addEventListener("click", function() {
      scheduleRefresh();
      loadDashboard(true);
    });
  }

  var langBtn = el("btn-lang");
  if (langBtn) {
    langBtn.addEventListener("click", function() {
      var newLang = I18N.currentLang === "ko" ? "en" : "ko";
      I18N.setLang(newLang);
      applyStaticTranslations();
      // Re-render the dashboard with the stored briefing data
      if (window._lastBriefing) {
        renderDashboard(window._lastBriefing, window._lastTradeData);
      }
    });
  }

  loadDashboard(false);
  applyStaticTranslations();
  scheduleRefresh();
});
