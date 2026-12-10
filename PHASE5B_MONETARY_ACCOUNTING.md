# Phase 5B — aggregate money stock, velocity and transaction liquidity

## Goal and scope

Phase 5B adds an explicit, independently evolving aggregate stock of transaction money to Phase 5A. It does **not** represent actual M1/M2, commercial bank deposits, household cash balances, reserves, central-bank assets, credit creation, debt financing, or a complete stock-flow-consistent balance-sheet model. Those require a subsequent financial-sector phase. Net issuance/withdrawal is exogenous; it is not government revenue, household income, a loan, investment funding or GDP. The savings/investment pool remains the Phase 4A funding proxy and is not added to the money stock.

`Product_List.xlsx` is unchanged. SHA-256: `a87293ffb042e5dbfc9d8a17fe588f9904265bfcaae4a4a66f55b206295d5989`.

## Settings

| Key | Default | Meaning |
|---|---:|---|
| money_mode | accounting | Accounting only, or `liquidity` to enable the experimental purchase ceiling |
| initial_money_velocity | 1.5 | Annual GDP velocity at Period 0 |
| annual_money_growth | 0.04 | Exogenous annual net issuance (negative = withdrawal) |
| money_velocity_ceiling | 2.25 | Annual transaction turnover ceiling before rate adjustment |
| money_rate_sensitivity | 2.0 | Rate sensitivity of the experimental ceiling |

These are editable in `General_Settings` in `data/Simulation_Settings.xlsx` and through `SimulationConfig` and the web dashboard. In the web form, 4 means 4%; in Python/JSON/Excel the underlying fraction is 0.04. Initial velocity and transaction velocity ceiling are different concepts. The initial money stock is based on annualized Period-0 GDP, not a nominal balance inferred from household wealth.

## Monthly mechanics

1. Initialize M0 = 12 × monthly Period-0 GDP / initial_money_velocity.
2. Each month, apply net issuance ΔM = M_open × [(1+annual_money_growth)^(1/12) − 1]. M_close = M_open + ΔM. The average stock is (M_open+M_close)/2.
3. Phase 5A central bank sets policy rates as before. In liquidity mode only, the monthly transaction turnover ceiling is M_average × money_velocity_ceiling × exp[−money_rate_sensitivity × (lagged consumption rate − neutral rate)] / 12. This is a stylized behavioral assumption, not the observed GDP velocity. Rates are annual fractions. Fixed-rate/automatic central-bank ownership of rates is unchanged.
4. Compute planned household, government and investment purchases with the existing modules. In liquidity mode, scale all three demand components by min(1, ceiling / total planned purchases). The constraint is imposed before goods-market clearing. In accounting mode the scale is always 1. If the ceiling does not bind, additional money has no further effect on purchases. This is deliberate; money is not an automatic transfer to households.
5. Clear the market using existing quantities, inventories and prices. Sales are not subtracted from the money stock because purchases transfer money rather than extinguish it. The investment funding pool subtracts only realized investment; fiscal accounting uses realized purchases. Liquidity-blocked purchases are recorded separately from physical shortages. Household blocked consumption is an unspent budget, not explicitly credited to individual balances; there is no full financial ledger yet.
6. Continue the existing price adjustment and capacity mechanisms. Prices are never directly overwritten by MV=PQ.

## Equation of exchange

Monthly GDP velocity (annualized) = 12 × monthly nominal GDP / average money stock. P is the GDP deflator divided by 100, and annualized Q is 12 × real monthly GDP at base prices. Consequently M×V = P×Q by construction. It is an arithmetic consistency diagnostic, not an independent proof that the inflation model is correct. CPI inflation remains separate from GDP-deflator inflation. Actual sales turnover is also tracked separately because GDP includes inventory investment and therefore differs from transaction sales.

For annual results, velocity is annual nominal GDP divided by the mean of the 12 monthly average money stocks. The annual stock is the closing value, not the sum of monthly stocks. Annual net issuance is the sum of monthly flows. Money growth is closing divided by opening stock minus one.

## Output and dashboard

The existing endpoints accept the new configuration keys. No new endpoint is necessary:

```json
{"overrides":{"simulation_years":5,"money_mode":"liquidity","annual_money_growth":0.04,"initial_money_velocity":1.5,"money_velocity_ceiling":1.5,"interest_rate":0.03},"include_monthly":true}
```

`POST /api/simulate` returns new summary KPIs and yearly/monthly fields. `POST /api/compare` returns the new KPI and chart series. Agent and scheduled policy endpoints also return the monetary metrics via shared engine code. Money growth is a starting structural assumption, not a government-agent lever. In automatic rate mode the central bank still controls rates independently; net money issuance follows its separately configured fixed rule, not an endogenous policy decision.

`result.monetary_monthly` provides an aggregate stock and turnover ledger; Excel and CSV ZIP reports include the dedicated `monetary_monthly` sheet/file. The monthly GDP identity, liquidity reduction and stock accounting gaps also appear in `monthly_macro`.

The dashboard adds money-model selection, money growth, velocity parameters, money supply/velocity KPIs, money supply and growth charts, GDP velocity chart, and count of constrained months. Comparison presets include tight money and expanding money. Accounting mode is default to preserve earlier simulations. Select the liquidity mode explicitly to test the causal effect of a binding spending ceiling.

## Tested one-year example

Same Phase 5A starting settings, 3% fixed rate, seed 42, product innovation disabled. Tight and expanding experiments deliberately use a low transaction ceiling of 0.75 annual turns, so the constraint binds in every month. They are stress tests, not normal forecasts.

| Metric | Accounting (4% growth) | Tight (-10% growth) | Expanding (+15% growth) |
|---|---:|---:|---:|
| End money stock | $154.85M | $134.00M | $171.23M |
| GDP velocity | 1.541 | 1.321 | 1.188 |
| Household consumption sales | $142.19M | $70.70M | $79.92M |
| Real GDP growth | 3.41% | -16.16% | -14.85% |
| CPI inflation | 2.49% | -0.52% | -0.20% |
| Months constrained | 0 | 12 | 12 |

The expanding experiment relieves some of the deliberately imposed liquidity shortage but does not guarantee positive growth or inflation. These results are not a calibration target. An aggregate ceiling is not a substitute for actual deposits, loan originations, repayments, central-bank assets or fiscal financing. An independent bank-controlled money growth rule and sector balance sheets are follow-up work.

## Run and test

```powershell
python -m pip install -r requirements.txt
python -m uvicorn web_main:app --reload
python -m pytest tests/test_monetary.py -v
```

Four Phase 5B tests passed. They cover compounding, input validation, stock identity, GDP-based velocity, accounting-only neutrality, liquidity constraints, sales, investment-pool consistency, API, and report output. A combined longer regression command printed 14 passing tests before the execution time limit; a full long-horizon Phase 5B regression and interactive browser test have not been completed.

For a future banking implementation, replace the exogenous issuance proxy with a financial-sector ledger, distinguish reserves from deposits, account for every asset/liability counterpart, and model money creation/destruction from loan origination and repayment. Do not add the same savings both as transaction money and new credit.
