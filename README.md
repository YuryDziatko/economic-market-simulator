# Economic Market Simulator

**Current release: Phase 6 — International trade and exchange rates.** See [PHASE6_TRADE.md](PHASE6_TRADE.md) for setup, new controls, trade accounting, limitations, and validation. The default trade regime is closed; select open/fixed or open/floating in the web dashboard. `Product_List.xlsx` is unchanged.

A Python agent-style economic simulation with households, companies, products, labor, government, market structure, product innovation, supply/demand adjustment, and monthly/annual macroeconomic reporting.

The current model includes:

- household income classes and target Gini;
- consumption baskets and price elasticity;
- product supply, demand, inventory, shortages and price adjustment;
- competitive, oligopoly and monopoly markets;
- intelligent firm entry/exit;
- monthly product innovation;
- demographic growth;
- employment, unemployment, wages and productivity;
- labor and capital household income;
- household saving by income class;
- retained business income and investment funding;
- productive capital, depreciation and capacity utilization;
- household and business taxes;
- transfers, government purchases, budget balance and public debt.

## Clean simulation API

The engine no longer reads scalar settings directly from Excel and no longer requires dozens of independent arguments.

All scalar settings live in one typed object:

```python
from econ_sim import SimulationConfig, run_simulation

config = SimulationConfig(
    simulation_years=10,
    num_households=1000,
    num_companies=1000,
    target_gini=0.30,
    tax_rate=0.20,
    annual_inflation=0.02,
)

result = run_simulation(config)
print(result.summary())
```

For normal PyCharm use, load the existing Excel control workbook:

```python
config = SimulationConfig.from_excel("data/Simulation_Settings.xlsx")
result = run_simulation(config)
```

For a scenario or future web form, override only the requested values:

```python
baseline = SimulationConfig.from_excel("data/Simulation_Settings.xlsx")

scenario = baseline.with_overrides(
    tax_rate=0.30,
    annual_inflation=0.04,
    demographic_growth=0.015,
)

result = run_simulation(scenario)
```

`SimulationConfig` is immutable: changing a scenario does not modify the baseline configuration.

## Why this architecture matters

There are now three separate layers:

```text
Excel / future web form / tests
            ↓
     SimulationConfig
            ↓
      run_simulation()
            ↓
       economic engine
            ↓
     SimulationResult
```

Excel remains useful for detailed structural tables such as household classes, consumption preferences, company-size mixes, quantity limits, employment-class settings and government demand weights. Scalar run settings come from `SimulationConfig`.

This makes a future FastAPI endpoint straightforward: deserialize user inputs, create/override `SimulationConfig`, call `run_simulation(config)`, and return `result.summary()` plus chart-series data.

## Main package structure

```text
econ_sim/
    __init__.py
    api.py               # public run_simulation() API + SimulationResult
    config.py            # typed SimulationConfig
    engine.py            # monthly simulation loop
    demand.py
    companies.py
    households.py
    labor.py
    government.py
    investment.py         # Phase 4A savings/investment/capital helpers
    firm_dynamics.py
    product_dynamics.py
    io.py                # Excel/table loaders and optional file outputs
    utils.py
```

## Running locally

Use Python 3.11+.

```bash
pip install -r requirements.txt
python main.py
```

`main.py` now contains very little orchestration: it loads `SimulationConfig`, calls `run_simulation()`, and prints the main KPIs.

## Results in memory

`run_simulation()` returns a `SimulationResult` object containing DataFrames such as:

- `monthly_macro`
- `yearly_summary`
- `household_income_monthly`
- `government_monthly`
- `product_monthly`
- `product_events`
- `company_events`
- `market_events`
- `products_final`

For web use, no files need to be written.

```python
result = run_simulation(config, save=False)
chart_data = result.yearly_summary
kpis = result.summary()
```

For local Excel/CSV output:

```python
result = run_simulation(config, save=True, output_dir="output")
```

## Tests

```bash
pytest -q
```

The smoke test calls the same clean API that a future FastAPI endpoint will call.

## Next architecture step

The next recommended step is a **scenario comparison service** so the application can run a baseline and one or more changed parameter sets and return KPI differences and chart-ready series. After that, the same API can be placed behind FastAPI and Chart.js for deployment on Render.

## Step 2: baseline vs scenario comparison

The public API now includes `compare_scenarios()`:

```python
from econ_sim import SimulationConfig, compare_scenarios

baseline = SimulationConfig.from_excel("data/Simulation_Settings.xlsx")
comparison = compare_scenarios(
    baseline,
    {
        "High tax": {"tax_rate": 0.30},
        "Fast population growth": {"demographic_growth": 0.02},
    },
)

print(comparison.kpi_table())
```

The comparison object also provides API-ready JSON via `comparison.to_dict()` and aligned yearly chart data via `comparison.yearly_metric(...)` / `comparison.yearly_dashboard()`.

See `STEP2_SCENARIO_COMPARISON.md` for details.

---

# Step 3 — FastAPI Web Layer

The simulation can now be run through HTTP without putting economic logic inside the web application.

## Start the web server

```powershell
pip install -r requirements.txt
uvicorn web_main:app --reload
```

Then open:

- `http://127.0.0.1:8000/` — minimal browser interface
- `http://127.0.0.1:8000/docs` — interactive Swagger API documentation
- `http://127.0.0.1:8000/api/health` — health endpoint

## Public API

- `GET /api/config` — baseline settings
- `POST /api/simulate` — run one simulation with config overrides
- `POST /api/compare` — baseline vs one or more scenarios

The API returns JSON-ready KPI and yearly data. Detailed product/company tables remain internal for now so normal API responses do not become unnecessarily large.

See `STEP3_FASTAPI.md` for request examples and Render deployment notes.


## Step 4: Chart.js dashboard

The browser UI at `/` is now a real simulation dashboard. It includes:

- human-readable percentage inputs (`20` means 20%, not `0.20`),
- settings loaded from `/api/config`,
- single-run and baseline-vs-scenario modes,
- final-year KPI cards,
- Chart.js charts for real GDP, real GDP growth, inflation, unemployment, Gini, debt/GDP, and economic scale,
- a baseline/scenario comparison table,
- raw API output for debugging.

Run locally:

```bash
pip install -r requirements.txt
uvicorn web_main:app --reload
```

Then open `http://127.0.0.1:8000/`.

## Step 5 — UX and automatic interpretation

The dashboard now includes contextual parameter help, live warnings for extreme assumptions, economic-status badges, and a plain-English interpretation panel for both single runs and scenario comparisons. The interpretation describes model outputs; it is not a real-world economic forecast.

## Step 6 — Downloadable reports and saved scenario presets

The dashboard now supports reusable scenario presets and report downloads without requiring user accounts or a database.

### Presets

Built-in examples include higher/lower income tax, inflation shock, population boom, productivity boom, innovation boom, and a demand-squeeze stress test. In Compare mode, users can also save the current scenario in browser `localStorage`, apply it later, or delete it. Custom presets stay on that browser/device only.

### Downloadable reports

After a successful single simulation or comparison, the dashboard shows:

- **Download Excel** — formatted multi-sheet `.xlsx` report;
- **Download CSV ZIP** — core model outputs as CSV/JSON files in one `.zip`.

The report endpoints are stateless. They re-run the last submitted settings and build the report in memory, so they work on Render without persistent disk storage.

New endpoints:

- `POST /api/reports/simulation.xlsx`
- `POST /api/reports/simulation.zip`
- `POST /api/reports/comparison.xlsx`
- `POST /api/reports/comparison.zip`

Long `product_monthly` output is intentionally omitted from standard downloadable reports because product innovation can make it extremely large. It remains available internally in `SimulationResult` and in local `save=True` runs.


## Phase 4A — Savings, investment and productive capital

Phase 4A closes the household-saving / business-investment loop. Household disposable income is now split between consumption and saving using class-specific saving rates from `Savings_Settings`. Saving rates respond to the gap between the policy interest rate and the neutral rate. A configurable share of post-tax business income is retained inside firms instead of being paid to households.

Household savings plus retained business income form a carried-forward investment funding pool. Firms choose desired investment from depreciation needs, capacity utilization, prior shortages, prior margins, and the interest-rate environment. Realized investment purchases existing goods/services using the `Investment_Demand` COICOP weights, while the resulting productive capital is allocated to recipient markets using investment-attractiveness scores.

Productive capital follows the monthly identity:

```text
Capital(t) = Capital(t-1) + Realized Investment(t) - Depreciation(t)
```

Capacity responds to capital changes and limits future production. Product innovation splits parent capital/capacity instead of creating productive assets from nothing, and annual firm entry/exit changes capital/capacity with the market.

New dashboard/report metrics include household saving rate, household savings, private investment, productive capital stock, depreciation, investment funding pool, and capacity utilization. See `PHASE4A_SAVINGS_INVESTMENT_CAPITAL.md`.

## Controlled Policy System

The simulator now has a policy layer designed for future AI government agents. `PolicyState` contains the small set of economic-policy variables that may change during a run, while structural/calibration parameters remain fixed. `PolicyAction` expresses bounded annual deltas, and `run_simulation(..., policy_schedule=...)` applies them at the start of the requested year and records a policy history.

Useful endpoints:

- `GET /api/policy/limits`
- `POST /api/policy/simulate`

See `POLICY_SYSTEM.md` and `examples/policy_schedule.py`.

## Deterministic policy agents

The policy layer now includes five reproducible annual strategies: `technocratic`, `market_liberal`, `social_democratic`, `state_directed`, and `hybrid`. Agents observe the completed prior year and choose a bounded `PolicyAction` for the next year. They never modify structural parameters directly.

Use `GET /api/policy/agents` to inspect the catalog and `POST /api/policy/agents/simulate` to run one. See `DETERMINISTIC_POLICY_AGENTS.md` for details.

## Model Stabilization Phase

The current build includes a long-horizon stabilization layer:

- original `data/Product_List.xlsx` seed goods are permanent and never edited by the simulation;
- new product launches are capped by default and simulation-created variants cannot recursively innovate;
- weak simulated variants can retire after sustained negligible demand;
- labor demand is anchored to current labor force and potential output growth;
- GDP is independently reconciled from the expenditure side;
- CPI inflation and GDP-deflator inflation are both reported for validation;
- price adjustment defaults are damped to reduce runaway deflation/inflation.

See `MODEL_STABILIZATION.md` for details.

## Calibrated sticky-price baseline

The current model includes asymmetric nominal price adjustment, inflation expectations, inventory clearance/write-offs, slower production contraction, calibrated labor feedback, and excess-capacity scrapping. See `MODEL_CALIBRATION.md`. The original `data/Product_List.xlsx` remains unchanged and is used only as the permanent seed goods database.

## Phase 5A — Central bank

See [PHASE5A_CENTRAL_BANK.md](PHASE5A_CENTRAL_BANK.md) for the monetary policy modes, quarterly decisions, lagged transmission, dashboard and test instructions.

## Phase 5B: monetary accounting and transaction liquidity

See [PHASE5B_MONETARY_ACCOUNTING.md](PHASE5B_MONETARY_ACCOUNTING.md) for the money stock, GDP velocity, two operating modes, new dashboard controls and report fields, limitations and tested examples. Accounting-only mode is the default and preserves Phase 5A demand behavior. The optional liquidity ceiling is experimental; the project does not yet simulate bank balance sheets or sector cash balances.

```python
config = SimulationConfig.from_excel("data/Simulation_Settings.xlsx").with_overrides(
    money_mode="liquidity", annual_money_growth=0.04, money_velocity_ceiling=1.5,
    simulation_years=5, interest_rate=0.03,
)
result = run_simulation(config)
print(result.monetary_monthly.tail())
```
