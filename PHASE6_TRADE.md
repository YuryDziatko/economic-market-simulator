# Phase 6 — International trade and exchange rates

Phase 6 extends Phase 5B. `data/Product_List.xlsx` is unchanged; 477 seed products remain protected. Trade eligibility is configured separately in `data/Simulation_Settings.xlsx` (`Trade_Settings`, all 175 division/category pairs). Original seed and variants use the same category weights. Closed mode is the default. Fixed mode holds the exchange rate; floating mode uses a bounded lagged rule responding to net exports/GDP, the rate differential, the inflation differential, and a relative-price anchor. The exchange rate is domestic currency per foreign unit; a higher rate means a weaker domestic currency.

## Run

```sh
python -m pip install -r requirements.txt
python -m uvicorn web_main:app --reload
```

Open http://127.0.0.1:8000/ and select **Open — floating exchange rate** in International trade. Use Compare scenario and the trade presets to compare closed, floating, fixed, foreign recession, weaker currency, or 20% tariff. UI percentages are entered as 20 for 20%; Python uses 0.20.

```python
from econ_sim import SimulationConfig, run_simulation
config = SimulationConfig.from_excel('data/Simulation_Settings.xlsx').with_overrides(
    simulation_years=20, trade_mode='floating', interest_rate=.03,
    central_bank_mode='inflation_targeting', demographic_growth=.005,
)
result = run_simulation(config)
print(result.summary())
print(result.trade_monthly.tail())
```

Existing `/api/simulate` and `/api/compare` accept all Phase 6 fields. Example JSON for `/api/simulate`: `{"overrides":{"simulation_years":10,"trade_mode":"floating","interest_rate":0.03},"include_monthly":true}`. Excel and CSV downloads include `trade_monthly`; comparison reports include yearly trade series. Local output includes product-level import and export columns in `product_monthly.csv`.

## Accounting and assumptions

- Foreign buyer creates export demand at a reference share of seed GDP; orders respond to foreign real growth and relative prices. Actual export sales are rationed with local buyers against domestic production plus inventory.
- Foreign supplier replaces part of household expenditure, with an import budget share responsive to landed relative prices. Import duties accrue to government; the household's total expenditure budget is not increased. Imports are not domestic production or domestic company revenues. The aggregate foreign supplier has unlimited supply. No imported intermediate inputs or business capital goods yet.
- `Exports` and `Imports` are nominal domestic-currency flows; imports exclude duties. `Imported_Consumption` includes duties. GDP at market prices equals domestic production plus duties, and separately equals C + private fixed investment + inventory investment + G + X - IM. Real accounting values quantities at starting prices and taxes; the base differs if the initial tariff or exchange rate changes. Existing production accounting is a simplified final-output model, not full value-added national accounts. Inventory write-offs are recorded separately as before.
- The consumer price index blends domestic prices with imported prices using fixed starting expenditure shares. Exchange-rate changes affect import inflation; the initial exchange rate and tariff are already in the base. Foreign prices start at seed-price parity at E=1. Initial tariff and exchange rate are fixed starting assumptions, not mid-run fiscal agent actions.
- The liquidity constraint applies to domestic buyers' planned purchases including imports, not the external buyer's export demand. Aggregate money supply still follows Phase 5B's exogenous rule. No reserve accounting, foreign asset/liability accounting, real capital flows, currency intervention, or complete balance of payments. A fixed exchange rate assumes the peg can be maintained. Foreign demand/supply and FX elasticities are stylized assumptions, not estimated parameters.
- Period 0 remains a closed seed calibration; opening to trade in month 1 creates a transition in Year 1 growth. The existing long-run growth/capacity calibration remains imperfect. Do not interpret simulation outputs as real-world forecasts.

## Validation (seed 42)

20 years, 1000 households and companies, 0.5% population growth, initial 3% policy rate, 2% inflation target, default taxes and settings. Annual flows are final-year values; FX is closing value.

| Metric | Closed, fixed rate | Floating, fixed rate | Floating, automatic inflation targeting |
|---|---:|---:|---:|
| Nominal GDP | $324.40M | $368.80M | $364.97M |
| Real GDP growth | -0.89% | -0.59% | -0.52% |
| CPI inflation | 2.38% | 3.16% | 3.08% |
| Unemployment | 6.87% | 5.65% | 5.75% |
| Capacity utilization | 58.47% | 60.82% | 60.72% |
| Debt/GDP | 17.03% | 8.69% | 10.52% |
| Exports | $0 | $40.62M | $40.44M |
| Imports | $0 | $23.80M | $23.99M |
| Net exports | $0 | $16.82M | $16.46M |
| Closing exchange rate | 1.000 | 1.075 | 1.068 |
| Deflation years | 0 | 0 | 0 |

Max absolute monthly GDP accounting discrepancies below $0.000001 in each run. Automatic bank made 79 decisions. Separate one-year fixed-FX experiments at E=0.8, 1, and 1.2 confirm the modeled competitiveness channel; 20% tariff produces about $2.19M in revenue and reduces imports from $15.03M to $10.94M. Foreign growth -5% instead of +2% reduces export sales from $17.09M to $16.49M. These are controlled experiments, not empirical predictions.

Test commands: `python -m pytest tests/test_trade.py -q` (6 passed), `python -m pytest tests/test_config.py tests/test_api_smoke.py tests/test_central_bank.py tests/test_monetary.py -q` (11 passed), `python -m pytest tests/test_policy_system.py tests/test_deterministic_agents.py tests/test_comparison.py -q` (11 passed). JavaScript syntax and HTML unique IDs checked; interactive browser rendering not tested. The full test suite was not run as a single command.
