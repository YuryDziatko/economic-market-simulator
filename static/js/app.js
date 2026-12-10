const integerFields = new Set(["simulation_years", "num_households", "num_companies"]);
const percentFields = new Set([
  "foreign_annual_growth", "foreign_annual_inflation", "foreign_interest_rate", "export_target_share", "import_base_share", "import_tariff_rate", "fx_max_monthly_change",
  "annual_money_growth",
  "tax_rate",
  "corporate_profit_tax_rate",
  "annual_inflation",
  "demographic_growth",
  "annual_labor_productivity_growth",
  "product_innovation_chance",
  "unemployment_transfer_rate",
  "government_consumption_share",
  "general_transfer_share",
  "debt_interest_rate",
  "interest_rate",
  "neutral_interest_rate",
  "annual_depreciation_rate",
  "initial_capacity_utilization",
  "profit_retention_rate",
  "max_monthly_capacity_growth",
  "max_investment_share_of_funds",
]);
const baselineFields = [
  "trade_mode", "initial_exchange_rate", "foreign_annual_growth", "foreign_annual_inflation", "foreign_interest_rate", "export_target_share", "import_base_share", "import_tariff_rate", "export_price_elasticity", "import_price_elasticity", "fx_trade_sensitivity", "fx_interest_sensitivity", "fx_inflation_sensitivity", "fx_ppp_reversion_speed", "fx_max_monthly_change",
  "money_mode", "annual_money_growth", "initial_money_velocity", "money_velocity_ceiling", "money_rate_sensitivity",
  "central_bank_mode",
  "simulation_years", "num_households", "num_companies", "target_gini",
  "tax_rate", "corporate_profit_tax_rate", "annual_inflation", "demographic_growth",
  "annual_labor_productivity_growth", "product_innovation_chance",
  "unemployment_transfer_rate", "government_consumption_share",
  "general_transfer_share", "debt_interest_rate",
  "interest_rate", "neutral_interest_rate", "annual_depreciation_rate",
  "capital_output_ratio", "initial_capacity_utilization", "profit_retention_rate",
  "investment_interest_sensitivity", "capital_efficiency",
  "max_monthly_capacity_growth", "max_investment_share_of_funds",
];
const scenarioPercentFields = new Set([
  "foreign_annual_growth", "foreign_annual_inflation", "foreign_interest_rate", "export_target_share", "import_base_share", "import_tariff_rate", "fx_max_monthly_change",
  "annual_money_growth",
  "tax_rate", "corporate_profit_tax_rate", "annual_inflation",
  "demographic_growth", "annual_labor_productivity_growth", "product_innovation_chance",
  "interest_rate", "profit_retention_rate",
]);

let defaults = null;
let currentMode = "single";
let lastRunRequest = null;
const charts = {};

const PRESET_STORAGE_KEY = "economic-market-simulator-presets-v1";
const BUILTIN_PRESETS = [
  { name: "Open economy — floating FX", overrides: { trade_mode: "floating" } },
  { name: "Open economy — fixed FX", overrides: { trade_mode: "fixed" } },
  { name: "Closed economy", overrides: { trade_mode: "closed" } },
  { name: "Foreign recession", overrides: { trade_mode: "floating", foreign_annual_growth: -0.05 } },
  { name: "20% import tariff", overrides: { trade_mode: "floating", import_tariff_rate: 0.20 } },
  { name: "Weaker starting currency", overrides: { trade_mode: "fixed", initial_exchange_rate: 1.2 } },
  { name: "Tight money — liquidity experiment", overrides: { money_mode: "liquidity", annual_money_growth: -0.05 } },
  { name: "Expanding money — liquidity experiment", overrides: { money_mode: "liquidity", annual_money_growth: 0.10 } },
  { name: "Automatic central bank — inflation", overrides: { central_bank_mode: "inflation_targeting" } },
  { name: "Automatic central bank — dual mandate", overrides: { central_bank_mode: "dual_mandate" } },
  { name: "Fixed / manual rate", overrides: { central_bank_mode: "fixed" } },
  { name: "Higher income tax", overrides: { tax_rate: 0.30 } },
  { name: "Lower income tax", overrides: { tax_rate: 0.10 } },
  { name: "Inflation shock", overrides: { annual_inflation: 0.08 } },
  { name: "Population boom", overrides: { demographic_growth: 0.03 } },
  { name: "Productivity boom", overrides: { annual_labor_productivity_growth: 0.04 } },
  { name: "Innovation boom", overrides: { product_innovation_chance: 0.05 } },
  { name: "High interest rates", overrides: { interest_rate: 0.08 } },
  { name: "Low interest rates", overrides: { interest_rate: 0.01 } },
  { name: "Demand-squeeze stress", overrides: { tax_rate: 0.35, corporate_profit_tax_rate: 0.30, product_innovation_chance: 0.0 } },
];

const moneyFormatter = new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD", maximumFractionDigits: 0,
});
const compactMoneyFormatter = new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 2,
});
const integerFormatter = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

function pct(value, digits = 2) {
  const n = Number(value);
  return Number.isFinite(n) ? `${(n * 100).toFixed(digits)}%` : "—";
}
function money(value) {
  const n = Number(value);
  return Number.isFinite(n) ? moneyFormatter.format(n) : "—";
}
function compactMoney(value) {
  const n = Number(value);
  return Number.isFinite(n) ? compactMoneyFormatter.format(n) : "—";
}
function integer(value) {
  const n = Number(value);
  return Number.isFinite(n) ? integerFormatter.format(n) : "—";
}
function decimal(value, digits = 3) {
  const n = Number(value);
  return Number.isFinite(n) ? n.toFixed(digits) : "—";
}
function signedPctPoint(value, digits = 2) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return `${n >= 0 ? "+" : ""}${n.toFixed(digits)} pp`;
}
function signedRelative(value, digits = 2) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return `${n >= 0 ? "+" : ""}${(n * 100).toFixed(digits)}%`;
}
function signedAbsolute(value, digits = 3) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return `${n >= 0 ? "+" : ""}${n.toFixed(digits)}`;
}


function numberFromInput(id) {
  const el = document.getElementById(id);
  if (!el || el.value === "") return null;
  const n = Number(el.value);
  return Number.isFinite(n) ? n : null;
}

function collectInputWarnings() {
  const warnings = [];
  const pop = numberFromInput("demographic_growth");
  const inflation = numberFromInput("annual_inflation");
  const incomeTax = numberFromInput("tax_rate");
  const corpTax = numberFromInput("corporate_profit_tax_rate");
  const innovation = numberFromInput("product_innovation_chance");
  const productivity = numberFromInput("annual_labor_productivity_growth");
  const gini = numberFromInput("target_gini");
  const years = numberFromInput("simulation_years");
  const gov = numberFromInput("government_consumption_share");
  const transfers = numberFromInput("general_transfer_share");
  const interest = numberFromInput("interest_rate");
  const depreciation = numberFromInput("annual_depreciation_rate");
  const tariff = numberFromInput("import_tariff_rate");
  if (document.getElementById("trade_mode")?.value !== "closed" && tariff !== null && tariff >= 40) warnings.push("A tariff of 40% or more is a severe protectionist stress scenario; results depend on assumed substitution responses.");

  if (pop !== null && Math.abs(pop) >= 5) warnings.push(`Population growth of ${pop}% per year compounds very quickly and can dominate labor-market results.`);
  if (pop !== null && Math.abs(pop) >= 20) warnings.push("Population growth above ±20% is an extreme stress-test assumption rather than a typical demographic scenario.");
  if (inflation !== null && inflation >= 10) warnings.push(`An inflation target of ${inflation}% is a high-inflation scenario.`);
  if (inflation !== null && inflation < 0) warnings.push("A negative inflation target represents a deliberate deflation scenario.");
  if (incomeTax !== null && incomeTax > 50) warnings.push(`Household income tax of ${incomeTax}% is a high-tax stress scenario.`);
  if (corpTax !== null && corpTax > 50) warnings.push(`Corporate tax of ${corpTax}% is a high-tax stress scenario.`);
  if (innovation !== null && innovation >= 5) warnings.push(`${innovation}% monthly product innovation compounds rapidly because many products can create variants.`);
  if (productivity !== null && productivity >= 5) warnings.push(`${productivity}% annual labor-productivity growth can materially reduce labor needed per unit of output.`);
  if (gini !== null && gini >= 0.60) warnings.push(`A starting Gini of ${gini.toFixed(2)} represents very high income inequality.`);
  if (years !== null && years >= 25) warnings.push(`A ${years}-year simulation magnifies compounding assumptions; interpret long-horizon results cautiously.`);
  if (gov !== null && transfers !== null && gov + transfers > 100) warnings.push("Government purchases plus general transfers exceed 100% of gross tax revenue and must be reduced.");
  if (interest !== null && interest >= 15) warnings.push(`A policy interest rate of ${interest}% strongly suppresses desired investment in Phase 4A.`);
  if (depreciation !== null && depreciation >= 15) warnings.push(`Capital depreciation of ${depreciation}% per year is a severe capital-wear assumption.`);
  return warnings;
}

function renderInputWarnings() {
  const box = document.getElementById("inputWarnings");
  const warnings = collectInputWarnings();
  if (!box) return;
  if (warnings.length === 0) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  box.innerHTML = `<strong>Check these assumptions:</strong><ul>${warnings.map(w => `<li>${w}</li>`).join("")}</ul>`;
  box.classList.remove("hidden");
}

function badge(label, value, tone = "neutral") {
  return `<span class="status-badge ${tone}"><span class="status-dot"></span>${label}: ${value}</span>`;
}

function classifyGrowth(value) {
  if (!Number.isFinite(value)) return ["Growth", "—", "neutral"];
  if (value < 0) return ["Growth", `Recession ${pct(value)}`, "danger"];
  if (value < 0.01) return ["Growth", `Weak ${pct(value)}`, "warning"];
  if (value <= 0.035) return ["Growth", `Moderate ${pct(value)}`, "good"];
  return ["Growth", `Rapid ${pct(value)}`, "warning"];
}

function classifyInflation(value, target) {
  if (!Number.isFinite(value)) return ["Inflation", "—", "neutral"];
  if (value < 0) return ["Inflation", `Deflation ${pct(value)}`, "danger"];
  if (value >= 0.08) return ["Inflation", `Very high ${pct(value)}`, "danger"];
  if (value >= 0.05) return ["Inflation", `High ${pct(value)}`, "warning"];
  if (Number.isFinite(target) && Math.abs(value - target) <= 0.01) return ["Inflation", `Near target ${pct(value)}`, "good"];
  return ["Inflation", pct(value), "neutral"];
}

function classifyUnemployment(value) {
  if (!Number.isFinite(value)) return ["Unemployment", "—", "neutral"];
  if (value >= 0.15) return ["Unemployment", `Severe ${pct(value)}`, "danger"];
  if (value >= 0.10) return ["Unemployment", `High ${pct(value)}`, "danger"];
  if (value >= 0.06) return ["Unemployment", `Elevated ${pct(value)}`, "warning"];
  return ["Unemployment", `Low ${pct(value)}`, "good"];
}

function classifyDebt(value) {
  if (!Number.isFinite(value)) return ["Debt / GDP", "—", "neutral"];
  if (value >= 1.0) return ["Debt / GDP", `High ${pct(value)}`, "danger"];
  if (value >= 0.60) return ["Debt / GDP", `Elevated ${pct(value)}`, "warning"];
  return ["Debt / GDP", pct(value), "good"];
}

function classifyGini(value) {
  if (!Number.isFinite(value)) return ["Inequality", "—", "neutral"];
  if (value >= 0.50) return ["Inequality", `Very high ${decimal(value)}`, "danger"];
  if (value >= 0.40) return ["Inequality", `High ${decimal(value)}`, "warning"];
  return ["Inequality", decimal(value), "neutral"];
}

function renderStatusBadges(summary, targetInflation) {
  const items = [
    classifyGrowth(Number(summary.real_gdp_growth)),
    classifyInflation(Number(summary.inflation), Number(targetInflation)),
    classifyUnemployment(Number(summary.unemployment_rate)),
    classifyGini(Number(summary.income_gini)),
    classifyDebt(Number(summary.public_debt_to_gdp)),
  ];
  document.getElementById("statusBadges").innerHTML = items.map(x => badge(...x)).join("");
}

function trendDirection(first, last, tolerance = 1e-9) {
  if (!Number.isFinite(first) || !Number.isFinite(last)) return "unknown";
  if (last > first + tolerance) return "rose";
  if (last < first - tolerance) return "fell";
  return "was broadly unchanged";
}

function renderSingleInterpretation(summary, yearly, config) {
  const final = yearly[yearly.length - 1] || {};
  const first = yearly[0] || {};
  const growth = Number(summary.real_gdp_growth);
  const inflation = Number(summary.inflation);
  const unemployment = Number(summary.unemployment_rate);
  const gini = Number(summary.income_gini);
  const debt = Number(summary.public_debt_to_gdp);
  const bullets = [];

  if (Number.isFinite(growth)) {
    bullets.push(growth < 0
      ? `The economy ended in <strong>recession</strong>, with real GDP ${pct(growth)} year over year.`
      : `Real output ended ${pct(growth)} above the prior year. This measures quantity/output growth after removing price changes.`);
  }
  if (Number.isFinite(inflation)) {
    const target = Number(config?.annual_inflation);
    const targetText = Number.isFinite(target) ? ` versus the ${pct(target)} background target` : "";
    bullets.push(inflation < 0
      ? `The final year had <strong>deflation</strong> of ${pct(inflation)}${targetText}, meaning simulated prices fell overall.`
      : `Inflation finished at ${pct(inflation)}${targetText}. Inflation and real GDP growth do not need to be similar because one measures prices and the other measures real output.`);
  }
  if (Number.isFinite(unemployment)) {
    if (unemployment >= 0.10) bullets.push(`<strong>Unemployment is high at ${pct(unemployment)}</strong>. In this model that means labor supply substantially exceeds employment demand generated by production; population and productivity assumptions can amplify this gap.`);
    else bullets.push(`Unemployment ended at ${pct(unemployment)}, indicating ${unemployment < .06 ? "a relatively tight" : "some slack in the"} simulated labor market.`);
  }
  if (Number.isFinite(gini)) bullets.push(`Income inequality ended at a Gini of ${decimal(gini)}; the class-average Gini ${trendDirection(Number(first.Income_Gini_End_Class_Average), Number(final.Income_Gini_End_Class_Average))} over the displayed period.`);
  if (Number.isFinite(debt)) bullets.push(`Public debt finished at ${pct(debt)} of nominal GDP. The debt ratio reflects accumulated fiscal deficits/surpluses plus debt interest.`);
  if (Number.isFinite(Number(summary.household_savings_rate))) bullets.push(`Households saved ${pct(Number(summary.household_savings_rate))} of disposable income in the final year; savings reduce current consumption but help fund productive investment.`);
  if (Number.isFinite(Number(summary.realized_investment))) bullets.push(`Private investment totaled ${compactMoney(Number(summary.realized_investment))} in the final year, building productive capital after depreciation.`);
  if (Number.isFinite(Number(summary.capacity_utilization))) bullets.push(`Productive capacity utilization ended at ${pct(Number(summary.capacity_utilization))}. Persistently high utilization encourages expansion investment; low utilization weakens it.`);

  if (Number.isFinite(Number(summary.money_supply))) {
    bullets.push(`The closing transaction-money stock was ${compactMoney(summary.money_supply)}, with ${pct(summary.money_growth)} annual growth. GDP velocity was ${decimal(summary.money_velocity)} turns per year, calculated from nominal GDP and average money stock.`);
    if (config?.money_mode === "accounting") bullets.push("Money is tracked for accounting only in this run; changes in money growth do not change demand, GDP or inflation.");
    else bullets.push(`The experimental liquidity ceiling constrained purchases in ${integer(summary.liquidity_constrained_months)} of the final 12 months. It limits spending rather than imposing a price level; it is not a banking or credit model.`);
  }
  if (config?.trade_mode !== "closed") {
    const change = Number(summary.exchange_rate) / Number(config.initial_exchange_rate) - 1;
    const direction = change > 1e-9 ? "depreciated" : change < -1e-9 ? "appreciated" : "was unchanged";
    bullets.push(`The domestic currency ${direction} (${pct(change)} change in domestic currency per foreign unit) from its initial rate. The final year exported ${compactMoney(summary.exports)} and imported ${compactMoney(summary.imports)}, giving net exports of ${compactMoney(summary.net_exports)} (${pct(summary.trade_balance_to_gdp)} of GDP).`);
    bullets.push(`Imported goods and services accounted for ${pct(summary.import_consumption_share)} of realized household expenditure, including tariffs. Government collected ${compactMoney(summary.import_tariff_revenue)} of import duties. Currency effects operate through relative prices and demand; this is not a full foreign-exchange or balance-of-payments model.`);
  }
  const startProducts = Number(summary.starting_products);
  const finalProducts = Number(summary.final_products);
  if (Number.isFinite(startProducts) && Number.isFinite(finalProducts) && finalProducts !== startProducts) {
    bullets.push(`Product variety changed from ${integer(startProducts)} to ${integer(finalProducts)} products as the monthly innovation mechanism created new variants.`);
  }

  document.getElementById("interpretation").innerHTML = `<p><strong>Model reading:</strong> these outcomes describe the internal simulation under your assumptions.</p><ul>${bullets.map(b => `<li>${b}</li>`).join("")}</ul>`;
}

function renderComparisonInterpretation(data, scenarioName) {
  const base = data.summaries.Baseline;
  const scenario = data.summaries[scenarioName];
  const rows = data.kpis.filter(row => row.Scenario === scenarioName);
  const byKey = Object.fromEntries(rows.map(row => [row.KPI, row]));
  const bullets = [];

  const gdp = byKey.real_gdp_growth;
  if (gdp) bullets.push(`Real GDP growth is ${signedPctPoint(gdp.Delta_Percentage_Points)} relative to baseline.`);
  const inf = byKey.inflation;
  if (inf) bullets.push(`Inflation is ${signedPctPoint(inf.Delta_Percentage_Points)} relative to baseline.`);
  const un = byKey.unemployment_rate;
  if (un) bullets.push(`Unemployment is ${signedPctPoint(un.Delta_Percentage_Points)} relative to baseline.`);
  const gi = byKey.income_gini;
  if (gi) bullets.push(`Income Gini changes by ${signedAbsolute(gi.Delta_Absolute)}; a negative value means the scenario is more equal than baseline.`);
  const dg = byKey.public_debt_to_gdp;
  if (dg) bullets.push(`Debt/GDP is ${signedPctPoint(dg.Delta_Percentage_Points)} relative to baseline.`);

  if (byKey.money_growth) bullets.push(`Money growth differs by ${signedPctPoint(byKey.money_growth.Delta_Percentage_Points)}; the liquidity ceiling constrained ${integer(scenario.liquidity_constrained_months)} months in the scenario's final year versus ${integer(base.liquidity_constrained_months)} in the baseline. Accounting-only mode does not alter spending.`);
  if (Number(base.trade_openness) > 0 || Number(scenario.trade_openness) > 0) {
    bullets.push(`Net exports changed from ${compactMoney(base.net_exports)} to ${compactMoney(scenario.net_exports)}; the end-of-period exchange rate moved from ${Number(base.exchange_rate).toFixed(3)} to ${Number(scenario.exchange_rate).toFixed(3)} domestic units per foreign unit. A higher quote means depreciation.`);
  }
  const direction = Number(scenario.nominal_gdp) >= Number(base.nominal_gdp) ? "larger" : "smaller";
  document.getElementById("interpretation").innerHTML = `<p><strong>${scenarioName}</strong> ends with a ${direction} nominal economy than the baseline. The bullets below isolate the main final-year differences while both runs use the same random seed.</p><ul>${bullets.map(b => `<li>${b}</li>`).join("")}</ul>`;
}


function getCustomPresets() {
  try {
    const parsed = JSON.parse(localStorage.getItem(PRESET_STORAGE_KEY) || "[]");
    return Array.isArray(parsed) ? parsed.filter(x => x && x.name && x.overrides) : [];
  } catch (_) {
    return [];
  }
}

function saveCustomPresets(presets) {
  localStorage.setItem(PRESET_STORAGE_KEY, JSON.stringify(presets));
}

function renderPresetOptions(selectedValue = "") {
  const select = document.getElementById("presetSelect");
  if (!select) return;
  const builtins = BUILTIN_PRESETS.map((preset, i) => `<option value="builtin:${i}">${preset.name}</option>`).join("");
  const custom = getCustomPresets();
  const customs = custom.length
    ? `<optgroup label="Saved in this browser">${custom.map((preset, i) => `<option value="custom:${i}">${preset.name}</option>`).join("")}</optgroup>`
    : "";
  select.innerHTML = `<option value="">Choose a preset…</option><optgroup label="Built-in">${builtins}</optgroup>${customs}`;
  if (selectedValue) select.value = selectedValue;
}

function selectedPreset() {
  const value = document.getElementById("presetSelect")?.value || "";
  if (!value) return null;
  const [kind, indexText] = value.split(":");
  const index = Number(indexText);
  if (kind === "builtin") return { ...BUILTIN_PRESETS[index], kind, index };
  const custom = getCustomPresets();
  if (kind === "custom" && custom[index]) return { ...custom[index], kind, index };
  return null;
}

function clearScenarioInputs() {
  document.querySelectorAll("#scenarioPanel input[type='number'], #scenarioPanel select[id^='scenario_']").forEach(el => { el.value = ""; });
}

function applyPreset() {
  const preset = selectedPreset();
  if (!preset) {
    setStatus("Choose a preset first.", true);
    return;
  }
  clearScenarioInputs();
  for (const [key, value] of Object.entries(preset.overrides)) {
    const el = document.getElementById(`scenario_${key}`);
    if (!el) continue;
    el.value = scenarioPercentFields.has(key) ? Number(value) * 100 : value;
  }
  document.getElementById("scenario_name").value = preset.name;
  setStatus(`Preset applied: ${preset.name}.`);
}

function saveCurrentPreset() {
  try {
    const name = document.getElementById("scenario_name").value.trim();
    if (!name) throw new Error("Enter a scenario name before saving a preset.");
    const overrides = readScenarioOverrides();
    const presets = getCustomPresets();
    const existing = presets.findIndex(p => p.name.toLowerCase() === name.toLowerCase());
    const saved = { name, overrides };
    if (existing >= 0) presets[existing] = saved;
    else presets.push(saved);
    saveCustomPresets(presets);
    const index = existing >= 0 ? existing : presets.length - 1;
    renderPresetOptions(`custom:${index}`);
    setStatus(`Saved “${name}” in this browser.`);
  } catch (error) {
    setStatus(error.message || String(error), true);
  }
}

function deleteCurrentPreset() {
  const preset = selectedPreset();
  if (!preset || preset.kind !== "custom") {
    setStatus("Only custom browser presets can be deleted.", true);
    return;
  }
  const presets = getCustomPresets();
  presets.splice(preset.index, 1);
  saveCustomPresets(presets);
  renderPresetOptions();
  setStatus(`Deleted custom preset “${preset.name}”.`);
}

function reportEndpoint(format) {
  if (!lastRunRequest) return null;
  const prefix = lastRunRequest.mode === "compare" ? "comparison" : "simulation";
  return `/api/reports/${prefix}.${format}`;
}

async function downloadLastReport(format) {
  if (!lastRunRequest) {
    setStatus("Run a simulation or comparison before downloading a report.", true);
    return;
  }
  const excelButton = document.getElementById("downloadExcelButton");
  const csvButton = document.getElementById("downloadCsvButton");
  excelButton.disabled = true;
  csvButton.disabled = true;
  setStatus(`Generating ${format === "xlsx" ? "Excel" : "CSV ZIP"} report…`);
  try {
    const response = await fetch(reportEndpoint(format), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(lastRunRequest.body),
    });
    if (!response.ok) {
      let detail = "Report generation failed";
      try { const data = await response.json(); detail = data.detail || detail; } catch (_) {}
      throw new Error(detail);
    }
    const blob = await response.blob();
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const filename = match ? match[1] : `economic_report.${format === "xlsx" ? "xlsx" : "zip"}`;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    setStatus(`Downloaded ${filename}.`);
  } catch (error) {
    setStatus(error.message || String(error), true);
  } finally {
    excelButton.disabled = false;
    csvButton.disabled = false;
  }
}

function setStatus(message, isError = false) {
  const status = document.getElementById("status");
  status.textContent = message;
  status.classList.toggle("error", isError);
}

function setInputFromConfig(key, value) {
  const el = document.getElementById(key);
  if (!el || value === undefined || value === null) return;
  el.value = percentFields.has(key) ? Number(value) * 100 : value;
}

async function loadDefaults() {
  setStatus("Loading baseline settings…");
  try {
    const response = await fetch("/api/config");
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Could not load settings");
    defaults = data.defaults;
    baselineFields.forEach(key => setInputFromConfig(key, defaults[key]));
    renderPresetOptions();
    setStatus("Ready. Percentage fields use normal percent values (for example, 1 = 1%).");
    renderInputWarnings();
  } catch (error) {
    setStatus(error.message, true);
  }
}

function readBaselineOverrides() {
  const overrides = {};
  for (const key of baselineFields) {
    const el = document.getElementById(key);
    if (!el || el.value === "") continue;
    let value = ["central_bank_mode", "money_mode", "trade_mode"].includes(key) ? el.value : integerFields.has(key) ? parseInt(el.value, 10) : parseFloat(el.value);
    if (percentFields.has(key)) value /= 100;
    overrides[key] = value;
  }

  // The fiscal allocation shares must reconcile to 100%. Reserve is the unallocated share.
  if ("government_consumption_share" in overrides && "general_transfer_share" in overrides) {
    const allocated = overrides.government_consumption_share + overrides.general_transfer_share;
    if (allocated > 1.0000001) {
      throw new Error("Government purchases + general transfers cannot exceed 100% of gross tax revenue.");
    }
    overrides.government_reserve_share = Math.max(0, 1 - allocated);
  }
  return overrides;
}

function readScenarioOverrides() {
  const keys = [
    "trade_mode", "initial_exchange_rate", "foreign_annual_growth", "foreign_annual_inflation", "foreign_interest_rate", "export_target_share", "import_base_share", "import_tariff_rate", "export_price_elasticity", "import_price_elasticity", "fx_trade_sensitivity", "fx_interest_sensitivity", "fx_inflation_sensitivity", "fx_ppp_reversion_speed", "fx_max_monthly_change",
    "money_mode", "annual_money_growth", "initial_money_velocity", "money_velocity_ceiling", "money_rate_sensitivity",
    "central_bank_mode",
    "tax_rate", "corporate_profit_tax_rate", "annual_inflation",
    "demographic_growth", "annual_labor_productivity_growth", "product_innovation_chance",
    "interest_rate", "profit_retention_rate",
  ];
  const overrides = {};
  for (const key of keys) {
    const el = document.getElementById(`scenario_${key}`);
    if (!el || el.value.trim() === "") continue;
    let value = ["central_bank_mode", "money_mode", "trade_mode"].includes(key) ? el.value : parseFloat(el.value);
    if (scenarioPercentFields.has(key)) value /= 100;
    overrides[key] = value;
  }
  if (Object.keys(overrides).length === 0) {
    throw new Error("Enter at least one scenario value to compare.");
  }
  return overrides;
}

function setMode(mode) {
  currentMode = mode;
  document.querySelectorAll(".mode-button").forEach(button => {
    button.classList.toggle("active", button.dataset.mode === mode);
  });
  document.getElementById("scenarioPanel").classList.toggle("hidden", mode !== "compare");
  document.getElementById("runButton").textContent = mode === "compare" ? "Compare scenario" : "Run simulation";
  document.getElementById("comparisonTablePanel").classList.add("hidden");
  lastRunRequest = null;
  document.getElementById("reportActions")?.classList.add("hidden");
}

function destroyCharts() {
  for (const chart of Object.values(charts)) chart.destroy();
  for (const key of Object.keys(charts)) delete charts[key];
}

function chartBaseOptions({ percent = false, gini = false, currency = false, fractional = false, xLabel = "Year" } = {}) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { position: "bottom", labels: { usePointStyle: true, boxWidth: 8 } },
      tooltip: {
        callbacks: {
          label(context) {
            const label = context.dataset.label ? `${context.dataset.label}: ` : "";
            const v = context.parsed.y;
            if (currency) return label + compactMoney(v);
            if (percent) return label + pct(v);
            if (gini || fractional) return label + Number(v).toFixed(3);
            return label + integer(v);
          },
        },
      },
    },
    scales: {
      x: { grid: { display: false }, title: { display: true, text: xLabel } },
      y: {
        beginAtZero: false,
        grid: { color: "rgba(148,163,184,.16)" },
        ticks: {
          callback(value) {
            if (currency) return compactMoney(value);
            if (percent) return `${Number((Number(value) * 100).toFixed(2))}%`;
            if (gini || fractional) return Number(value).toFixed(2);
            return integer(value);
          },
        },
      },
    },
  };
}

function makeChart(id, config) {
  const canvas = document.getElementById(id);
  if (!canvas || typeof Chart === "undefined") return;
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart(canvas, config);
}

function singleSeriesChart(id, rows, key, label, options = {}) {
  makeChart(id, {
    type: "line",
    data: {
      labels: rows.map(r => `Year ${r.Year}`),
      datasets: [{
        label,
        data: rows.map(r => r[key]),
        tension: .25,
        pointRadius: 3,
        pointHoverRadius: 5,
        borderWidth: 2.5,
      }],
    },
    options: chartBaseOptions(options),
  });
}

function renderSingleCharts(rows) {
  singleSeriesChart("exchangeRateChart", rows, "Exchange_Rate_End", "Exchange rate", { fractional: true });
  singleSeriesChart("exportsChart", rows, "Exports", "Exports", { currency: true });
  singleSeriesChart("importsChart", rows, "Imports", "Imports at border value", { currency: true });
  singleSeriesChart("tradeBalanceChart", rows, "Net_Exports", "Net exports", { currency: true });
  singleSeriesChart("tradeShareChart", rows, "Trade_Balance_to_GDP", "Net exports / GDP", { percent: true });
  singleSeriesChart("tariffChart", rows, "Import_Tariff_Revenue", "Tariff revenue", { currency: true });
  singleSeriesChart("importPricesChart", rows, "Import_Price_Index_End", "Import price index", { fractional: true });
  singleSeriesChart("importShareChart", rows, "Import_Consumption_Share", "Import share of consumption", { percent: true });
  singleSeriesChart("moneySupplyChart", rows, "Money_Supply_End", "Money supply", { currency: true });
  singleSeriesChart("moneyGrowthChart", rows, "Money_Growth_YoY", "Money growth", { percent: true });
  singleSeriesChart("moneyVelocityChart", rows, "GDP_Velocity", "GDP velocity (annual turns)", { fractional: true });
  singleSeriesChart("liquidityChart", rows, "Liquidity_Constrained_Months", "Months constrained");
  singleSeriesChart("gdpChart", rows, "Real_GDP_Base_Prices", "Real GDP", { currency: true });
  singleSeriesChart("gdpGrowthChart", rows, "Real_GDP_Growth_YoY", "Real GDP growth", { percent: true });
  singleSeriesChart("inflationChart", rows, "Inflation_YoY", "Inflation", { percent: true });
  singleSeriesChart("unemploymentChart", rows, "Unemployment_Rate_End", "Unemployment", { percent: true });
  singleSeriesChart("giniChart", rows, "Income_Gini_End_Class_Average", "Income Gini", { gini: true });
  singleSeriesChart("debtChart", rows, "Debt_to_GDP_End", "Debt / GDP", { percent: true });
  singleSeriesChart("savingsChart", rows, "Household_Savings_Rate_End", "Savings rate", { percent: true });
  singleSeriesChart("investmentChart", rows, "Realized_Investment", "Private investment", { currency: true });
  singleSeriesChart("capitalChart", rows, "Capital_Stock_End", "Capital stock", { currency: true });
  singleSeriesChart("capacityChart", rows, "Capacity_Utilization_End", "Capacity utilization", { percent: true });

  makeChart("scaleChart", {
    type: "line",
    data: {
      labels: rows.map(r => `Year ${r.Year}`),
      datasets: [
        { label: "Households", data: rows.map(r => r.Household_Count_End), tension: .25, borderWidth: 2.2 },
        { label: "Companies", data: rows.map(r => r.Company_Count_End), tension: .25, borderWidth: 2.2 },
        { label: "Products", data: rows.map(r => r.Product_Count_End), tension: .25, borderWidth: 2.2 },
      ],
    },
    options: chartBaseOptions(),
  });
}

function comparisonMetricChart(id, rows, options = {}) {
  if (!rows || rows.length === 0) return;
  const valueKeys = Object.keys(rows[0]).filter(k => k !== "Year");
  makeChart(id, {
    type: "line",
    data: {
      labels: rows.map(r => `Year ${r.Year}`),
      datasets: valueKeys.map(key => ({
        label: key,
        data: rows.map(r => r[key]),
        tension: .25,
        pointRadius: 3,
        pointHoverRadius: 5,
        borderWidth: 2.5,
      })),
    },
    options: chartBaseOptions(options),
  });
}

function renderComparisonCharts(yearly, summaries, scenarioName) {
  comparisonMetricChart("exchangeRateChart", yearly.exchange_rate, { fractional: true });
  comparisonMetricChart("exportsChart", yearly.exports, { currency: true });
  comparisonMetricChart("importsChart", yearly.imports, { currency: true });
  comparisonMetricChart("tradeBalanceChart", yearly.net_exports, { currency: true });
  comparisonMetricChart("tradeShareChart", yearly.trade_balance_to_gdp, { percent: true });
  comparisonMetricChart("tariffChart", yearly.import_tariff_revenue, { currency: true });
  comparisonMetricChart("importPricesChart", yearly.import_price_index, { fractional: true });
  comparisonMetricChart("importShareChart", yearly.import_consumption_share, { percent: true });
  comparisonMetricChart("moneySupplyChart", yearly.money_supply, { currency: true });
  comparisonMetricChart("moneyGrowthChart", yearly.money_growth, { percent: true });
  comparisonMetricChart("moneyVelocityChart", yearly.money_velocity, { fractional: true });
  comparisonMetricChart("liquidityChart", yearly.liquidity_months);
  comparisonMetricChart("gdpChart", yearly.gdp, { currency: true });
  comparisonMetricChart("gdpGrowthChart", yearly.gdp_growth, { percent: true });
  comparisonMetricChart("inflationChart", yearly.inflation, { percent: true });
  comparisonMetricChart("unemploymentChart", yearly.unemployment, { percent: true });
  comparisonMetricChart("giniChart", yearly.gini, { gini: true });
  comparisonMetricChart("debtChart", yearly.debt_to_gdp, { percent: true });
  comparisonMetricChart("savingsChart", yearly.savings_rate, { percent: true });
  comparisonMetricChart("investmentChart", yearly.investment, { currency: true });
  comparisonMetricChart("capitalChart", yearly.capital_stock, { currency: true });
  comparisonMetricChart("capacityChart", yearly.capacity_utilization, { percent: true });
  comparisonMetricChart("policyRateChart", yearly.interest_rate, { percent: true });

  const baseline = summaries.Baseline;
  const scenario = summaries[scenarioName];
  makeChart("scaleChart", {
    type: "bar",
    data: {
      labels: ["Households", "Companies", "Products"],
      datasets: [
        { label: "Baseline", data: [baseline.final_households, baseline.final_companies, baseline.final_products] },
        { label: scenarioName, data: [scenario.final_households, scenario.final_companies, scenario.final_products] },
      ],
    },
    options: {
      ...chartBaseOptions(),
      scales: {
        x: { grid: { display: false } },
        y: { beginAtZero: true, grid: { color: "rgba(148,163,184,.16)" } },
      },
    },
  });
}

function card(label, value, delta = "") {
  return `<div class="card"><div class="label">${label}</div><div class="value">${value}</div>${delta ? `<div class="delta">${delta}</div>` : ""}</div>`;
}

function renderSingleCards(summary, yearly) {
  const final = yearly[yearly.length - 1] || {};
  const cards = [
    card("Nominal GDP", compactMoney(summary.nominal_gdp)),
    card("Real GDP growth", pct(summary.real_gdp_growth)),
    card("Inflation", pct(summary.inflation)),
    card("Policy interest rate", pct(summary.policy_interest_rate)),
    card("Unemployment", pct(summary.unemployment_rate)),
    card("Income Gini", decimal(summary.income_gini)),
    card("Debt / GDP", pct(summary.public_debt_to_gdp)),
    card("Households", integer(final.Household_Count_End ?? summary.starting_households)),
    card("Companies", integer(final.Company_Count_End ?? summary.starting_companies)),
    card("Products", integer(summary.final_products)),
    card("Average annual wage", compactMoney(final.Average_Wage_Annual)),
    card("Government balance", compactMoney(final.Government_Budget_Balance)),
    card("Public debt", compactMoney(final.Public_Debt_End)),
    card("Savings rate", pct(summary.household_savings_rate)),
    card("Private investment", compactMoney(summary.realized_investment)),
    card("Capital stock", compactMoney(summary.capital_stock)),
    card("Capacity utilization", pct(summary.capacity_utilization)),
    card("Exchange rate", Number(summary.exchange_rate).toFixed(3)),
    card("Exports", compactMoney(summary.exports)),
    card("Imports", compactMoney(summary.imports)),
    card("Net exports", compactMoney(summary.net_exports)),
    card("Trade balance / GDP", pct(summary.trade_balance_to_gdp)),
    card("Trade openness", pct(summary.trade_openness)),
    card("Tariff revenue", compactMoney(summary.import_tariff_revenue)),
    card("Imported share of consumption", pct(summary.import_consumption_share)),
    card("Money supply", compactMoney(summary.money_supply)),
    card("Money growth", pct(summary.money_growth)),
    card("GDP velocity", decimal(summary.money_velocity)),
    card("Liquidity-constrained months", integer(summary.liquidity_constrained_months)),
  ];
  document.getElementById("cards").innerHTML = cards.join("");
}

function renderComparisonCards(data) {
  const scenarioName = data.scenario_names[0];
  const summary = data.summaries[scenarioName];
  const rows = data.kpis.filter(row => row.Scenario === scenarioName);
  const byKey = Object.fromEntries(rows.map(row => [row.KPI, row]));

  function deltaFor(key) {
    const row = byKey[key];
    if (!row) return "";
    if (row.Delta_Type === "pp") return `${signedPctPoint(row.Delta_Percentage_Points)} vs baseline`;
    if (row.Delta_Type === "percent") return `${signedRelative(row.Delta_Relative)} vs baseline`;
    return `${signedAbsolute(row.Delta_Absolute)} vs baseline`;
  }

  const cards = [
    card("Nominal GDP", compactMoney(summary.nominal_gdp), deltaFor("nominal_gdp")),
    card("Real GDP growth", pct(summary.real_gdp_growth), deltaFor("real_gdp_growth")),
    card("Inflation", pct(summary.inflation), deltaFor("inflation")),
    card("Policy interest rate", pct(summary.policy_interest_rate), deltaFor("policy_interest_rate")),
    card("Unemployment", pct(summary.unemployment_rate), deltaFor("unemployment_rate")),
    card("Income Gini", decimal(summary.income_gini), deltaFor("income_gini")),
    card("Debt / GDP", pct(summary.public_debt_to_gdp), deltaFor("public_debt_to_gdp")),
    card("Households", integer(summary.final_households), deltaFor("final_households")),
    card("Companies", integer(summary.final_companies), deltaFor("final_companies")),
    card("Products", integer(summary.final_products), deltaFor("final_products")),
    card("Average annual wage", compactMoney(summary.average_wage_annual), deltaFor("average_wage_annual")),
    card("Government balance", compactMoney(summary.government_budget_balance), deltaFor("government_budget_balance")),
    card("Public debt", compactMoney(summary.public_debt), deltaFor("public_debt")),
    card("Savings rate", pct(summary.household_savings_rate), deltaFor("household_savings_rate")),
    card("Private investment", compactMoney(summary.realized_investment), deltaFor("realized_investment")),
    card("Capital stock", compactMoney(summary.capital_stock), deltaFor("capital_stock")),
    card("Capacity utilization", pct(summary.capacity_utilization), deltaFor("capacity_utilization")),
    card("Exchange rate", Number(summary.exchange_rate).toFixed(3), deltaFor("exchange_rate")),
    card("Exports", compactMoney(summary.exports), deltaFor("exports")),
    card("Imports", compactMoney(summary.imports), deltaFor("imports")),
    card("Net exports", compactMoney(summary.net_exports), deltaFor("net_exports")),
    card("Trade balance / GDP", pct(summary.trade_balance_to_gdp), deltaFor("trade_balance_to_gdp")),
    card("Trade openness", pct(summary.trade_openness), deltaFor("trade_openness")),
    card("Tariff revenue", compactMoney(summary.import_tariff_revenue), deltaFor("import_tariff_revenue")),
    card("Imported share of consumption", pct(summary.import_consumption_share), deltaFor("import_consumption_share")),
    card("Money supply", compactMoney(summary.money_supply), deltaFor("money_supply")),
    card("Money growth", pct(summary.money_growth), deltaFor("money_growth")),
    card("GDP velocity", decimal(summary.money_velocity), deltaFor("money_velocity")),
    card("Liquidity-constrained months", integer(summary.liquidity_constrained_months), deltaFor("liquidity_constrained_months")),
  ];
  document.getElementById("cards").innerHTML = cards.join("");
}

function formatKpiValue(unit, value) {
  if (unit === "currency") return compactMoney(value);
  if (unit === "percent") return pct(value);
  if (unit === "count") return integer(value);
  if (unit === "decimal") return decimal(value);
  return Number(value).toLocaleString("en-US", { maximumFractionDigits: 3 });
}

function renderComparisonTable(data) {
  const scenarioName = data.scenario_names[0];
  const scenarioRows = data.kpis.filter(row => row.Scenario === scenarioName);
  const header = `<thead><tr><th>Metric</th><th>Baseline</th><th>${scenarioName}</th><th>Change</th></tr></thead>`;
  const body = scenarioRows.map(row => {
    let delta;
    if (row.Delta_Type === "pp") delta = signedPctPoint(row.Delta_Percentage_Points);
    else if (row.Delta_Type === "percent") delta = signedRelative(row.Delta_Relative);
    else delta = signedAbsolute(row.Delta_Absolute);
    return `<tr><td>${row.Label}</td><td>${formatKpiValue(row.Unit, row.Baseline_Value)}</td><td>${formatKpiValue(row.Unit, row.Scenario_Value)}</td><td>${delta}</td></tr>`;
  }).join("");
  document.getElementById("comparisonTable").innerHTML = header + `<tbody>${body}</tbody>`;
  document.getElementById("comparisonTablePanel").classList.remove("hidden");
}

function renderMonetaryPolicy(data) {
  const rows = (data.monthly || []).filter(r => r.Period_Month > 0);
  const series = [
    ["Policy rate", "Policy_Interest_Rate", "#2563eb"],
    ["Inflation (annualized / trailing 12 months)", "Inflation_12M", "#d97706"],
    ["Consumption effective rate", "Consumption_Effective_Rate", "#059669"],
    ["Investment effective rate", "Investment_Effective_Rate", "#7c3aed"],
  ];
  makeChart("policyRateChart", {
    type: "line", data: { labels: rows.map(r => `M${r.Period_Month}`),
      datasets: [...series.map(([label,key,color]) => ({label, data: rows.map(r => r[key]), borderColor:color, pointRadius:0, borderWidth:2})),
        {label:"Inflation target", data:rows.map(() => data.config.annual_inflation), borderColor:"#64748b", borderDash:[5,4], pointRadius:0}] },
    options: chartBaseOptions({percent:true, xLabel:"Simulation month"}),
  });
  const decisions = (data.policy_history || []).filter(r => r.Decision_Source === "central_bank");
  const panel = document.getElementById("monetaryHistoryPanel");
  panel.classList.toggle("hidden", decisions.length === 0);
  document.getElementById("monetaryHistoryTable").innerHTML = `<thead><tr><th>Year / quarter</th><th>Observed inflation</th><th>Output gap</th><th>Rule target</th><th>Previous rate</th><th>New rate</th></tr></thead><tbody>${decisions.map(r => `<tr><td>${r.Year} / Q${Math.floor((r.Period_Month-1)%12/3)+1}</td><td>${pct(r.Observed_inflation)}</td><td>${pct(r.Observed_output_gap)}</td><td>${pct(r.Target_Interest_Rate)}</td><td>${pct(r.Before_interest_rate)}</td><td>${pct(r.After_interest_rate)}</td></tr>`).join("")}</tbody>`;
}

async function runSingle(overrides) {
  const response = await fetch("/api/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ overrides, include_monthly: true }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Simulation failed");
  lastRunRequest = { mode: "single", body: { overrides, include_monthly: false } };

  renderSingleCards(data.summary, data.yearly);
  renderSingleCharts(data.yearly);
  renderMonetaryPolicy(data);
  renderStatusBadges(data.summary, data.config?.annual_inflation);
  renderSingleInterpretation(data.summary, data.yearly, data.config);
  document.getElementById("resultTitle").textContent = "Final-year snapshot";
  document.getElementById("resultSubtitle").textContent = `Year ${data.summary.final_year} outcome from a ${overrides.simulation_years}-year simulation.`;
  document.getElementById("comparisonTablePanel").classList.add("hidden");
  return data;
}

async function runComparison(baselineOverrides) {
  const scenarioName = document.getElementById("scenario_name").value.trim() || "Alternative policy";
  const scenarioOverrides = readScenarioOverrides();
  const requestBody = {
    baseline_name: "Baseline",
    baseline_overrides: baselineOverrides,
    scenarios: { [scenarioName]: scenarioOverrides },
  };
  const response = await fetch("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(requestBody),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Scenario comparison failed");
  lastRunRequest = { mode: "compare", body: requestBody };

  renderComparisonCards(data);
  renderComparisonCharts(data.yearly, data.summaries, scenarioName);
  document.getElementById("monetaryHistoryPanel").classList.add("hidden");
  renderComparisonTable(data);
  renderStatusBadges(data.summaries[scenarioName], scenarioOverrides?.annual_inflation ?? baselineOverrides?.annual_inflation ?? defaults?.annual_inflation);
  renderComparisonInterpretation(data, scenarioName);
  document.getElementById("resultTitle").textContent = `${scenarioName} vs baseline`;
  document.getElementById("resultSubtitle").textContent = "Both simulations use the same random seed, so the differences primarily reflect the settings you changed.";
  return data;
}

async function runDashboard() {
  const button = document.getElementById("runButton");
  const reset = document.getElementById("resetButton");
  const output = document.getElementById("output");
  button.disabled = true;
  reset.disabled = true;
  setStatus(currentMode === "compare" ? "Running baseline and scenario…" : "Running simulation…");

  try {
    if (typeof Chart === "undefined") {
      throw new Error("Chart.js did not load. Check your internet connection and reload the page.");
    }
    const overrides = readBaselineOverrides();
    const data = currentMode === "compare" ? await runComparison(overrides) : await runSingle(overrides);
    output.textContent = JSON.stringify(data, null, 2);
    document.getElementById("results").classList.remove("hidden");
    document.getElementById("reportActions").classList.remove("hidden");
    setStatus("Simulation complete.");
    document.getElementById("results").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    setStatus(error.message || String(error), true);
    output.textContent = error.stack || String(error);
  } finally {
    button.disabled = false;
    reset.disabled = false;
  }
}

function resetDefaults() {
  if (!defaults) return;
  baselineFields.forEach(key => setInputFromConfig(key, defaults[key]));
  document.querySelectorAll("#scenarioPanel input[type='number'], #scenarioPanel select[id^='scenario_']").forEach(el => { el.value = ""; });
  document.getElementById("scenario_name").value = "Alternative policy";
  lastRunRequest = null;
  document.getElementById("reportActions")?.classList.add("hidden");
  setStatus("Baseline settings restored.");
  renderInputWarnings();
}

document.querySelectorAll(".mode-button").forEach(button => {
  button.addEventListener("click", () => setMode(button.dataset.mode));
});
document.getElementById("runButton").addEventListener("click", runDashboard);
document.getElementById("resetButton").addEventListener("click", resetDefaults);
document.getElementById("applyPresetButton").addEventListener("click", applyPreset);
document.getElementById("savePresetButton").addEventListener("click", saveCurrentPreset);
document.getElementById("deletePresetButton").addEventListener("click", deleteCurrentPreset);
document.getElementById("downloadExcelButton").addEventListener("click", () => downloadLastReport("xlsx"));
document.getElementById("downloadCsvButton").addEventListener("click", () => downloadLastReport("zip"));
document.querySelectorAll(".controls-panel input").forEach(el => {
  el.addEventListener("input", renderInputWarnings);
  el.addEventListener("change", renderInputWarnings);
});

loadDefaults();
