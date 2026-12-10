# Phase 5A — Central Bank and Monetary Policy

## Run locally

From this project directory:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn web_main:app --reload
```

Open http://127.0.0.1:8000/ and choose the central bank strategy under Policy and growth. The policy interest rate input is the **initial** rate; enter percentages as normal numbers (3 = 3%). Fixed/manual mode is the default, so previous runs remain reproducible. In Compare scenario mode select fixed as the baseline, then choose the automatic inflation-targeting or dual-mandate preset. Use the same initial interest rate and other settings. The single-run Monetary policy chart shows monthly nominal policy rates, lagged rates used in household and investment equations, CPI inflation, and the inflation target. The central bank decisions table records quarterly observations and decisions. Compare mode plots year-end policy rates.

## Monetary rules

`econ_sim/central_bank.py` contains the deterministic rule. Rates are annual decimal fractions in Python/JSON/Excel. The automatic bank reviews the previous completed month at the beginning of months 4, 7, 10, 13, etc. The early CPI observations annualize the change since period zero; from month 12 onward the engine uses trailing 12-month inflation. The rule's nominal target is:

`neutral_real + inflation + cb_inflation_response * (inflation - target) + output_weight * output_gap`

Here `neutral_real = neutral_interest_rate - annual_inflation`. The existing `neutral_interest_rate` is a nominal neutral rate at target inflation. For inflation targeting, output weight is zero. For dual mandate it is `cb_output_response`. Potential output is estimated using period-zero real output, current households relative to initial households, and cumulative labor productivity growth. This is a model proxy, not a measured real-world output gap. The rule target is clipped to 0–20%; the implemented rate moves by at most the configured quarterly step (default 0.5 pp; maximum configurable 0.75 pp). It never uses future months.

## Transmission

Automatic monetary policy uses delayed **nominal** rates in the Phase 4A savings and desired investment equations. Household saving reacts after 3 months and desired investment after 6 months by default. These are configurable delays, not estimates from real-world data. Fixed/manual mode preserves the legacy contemporaneous rate response, and without scheduled changes or government agents its rate stays fixed. Higher rates generally raise the saving-rate target and reduce desired expansion investment, all else equal. Actual consumption, investment, output and inflation are endogenous and may respond non-monotonically. No explicit consumer loans, bank deposits, money creation, or market borrowing spreads are introduced. This phase does not use a second inflation equation or force observed inflation to target. Existing sticky prices and inflation expectations remain in place. The central bank uses the existing policy-state machinery and logs decisions (including holds). Explicit scheduled rate actions are rejected in automatic mode. A government agent's rate proposal is omitted in automatic mode; its other valid fiscal changes still apply.

## API

POST `/api/simulate` with:

```json
{"overrides":{"simulation_years":10,"interest_rate":0.03,"annual_inflation":0.02,"central_bank_mode":"inflation_targeting"},"include_monthly":true}
```

The response includes `policy_history`, monthly policy/effective rates, and final policy interest rate. `/api/compare` accepts the same config fields. Existing reports export monthly policy rate data and single-run policy history. Comparison reports include a yearly interest-rate series. `General_Settings` contains the editable monetary inputs; the `Monetary_Policy` sheet documents them. All original product data are preserved byte-for-byte.

## Validation and limitations

`python -m pytest -q tests/test_central_bank.py` covers direction/bounds, quarterly timing, lag alignment, reproducibility, accounting, fixed-rate behavior, government-agent ownership and API. In the 20-year test (0.5% population growth, 3% starting rate, 2% target, seed 42), fixed and inflation-targeting modes completed. Average absolute annual CPI target error was 0.476 pp fixed vs 0.452 pp automatic; final inflation was 2.380% vs 2.452%; unemployment 6.871% vs 6.971%; final real GDP growth -0.894% vs -0.967%. Automatic mode made 79 decisions. Both runs reconciled nominal GDP to within $0.01 monthly. The combined long-run command timed out while running the third (dual mandate) case; dual mandate was verified in a shorter two-year integration test. These results are simulated, not forecasts. Long-term growth and capacity utilization still need calibration; monetary policy transmission is limited to the existing savings/investment channels, without banking.
