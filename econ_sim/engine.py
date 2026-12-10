from __future__ import annotations

from dataclasses import replace
from .central_bank import decide_rate, lagged_rate
from .monetary import initial_money, advance_money, liquidity_scale, monetary_metrics, MoneyPeriod
from .trade import (default_trade_weights, validate_trade_weights, product_trade_weights,
                    foreign_price_index, next_exchange_rate, import_spending_share,
                    export_quantity, trade_initial_metrics, TRADE_FLOW_COLUMNS)

import numpy as np
import pandas as pd

from .demand import calibrate_baseline_spending, monthly_class_product_demand
from .product_dynamics import launch_product_variants, retirement_candidates
from .labor import prepare_labor_market, labor_and_income_state, next_average_wage
from .government import (
    distribute_general_transfers,
    government_product_demand,
    fiscal_update,
    next_government_budgets,
)
from .config import SimulationConfig
from .policy import PolicyAction, PolicyDecision, PolicyState, apply_policy_action, normalize_policy_schedule
from .agents import DeterministicPolicyAgent, EconomicSnapshot
from .investment import (
    allocate_investment_goods_demand,
    desired_investment_budget,
    initialize_capital_state,
    investment_market_scores,
    update_capital_and_capacity,
)
from .firm_dynamics import (
    allocate_market_changes,
    classify_market,
    prior_year_market_metrics,
    score_markets,
)


def simulate(
    products: pd.DataFrame,
    households: pd.DataFrame,
    companies: pd.DataFrame,
    production: pd.DataFrame,
    classes: pd.DataFrame,
    basket_preferences: pd.DataFrame,
    employment_settings: pd.DataFrame,
    government_transfers: pd.DataFrame,
    government_demand: pd.DataFrame,
    savings_settings: pd.DataFrame,
    investment_demand: pd.DataFrame,
    config: SimulationConfig,
    rng: np.random.Generator,
    policy_schedule: dict[int, PolicyAction] | None = None,
    policy_agent: DeterministicPolicyAgent | None = None,
    trade_settings: pd.DataFrame | None = None,
):
    config.validate()
    trade_active = config.trade_mode != "closed"
    trade_settings = validate_trade_weights(trade_settings) if trade_settings is not None else default_trade_weights(products)
    exchange_rate = config.initial_exchange_rate
    policy_schedule = normalize_policy_schedule(policy_schedule, simulation_years=config.simulation_years)
    policy_state = PolicyState.from_config(config)
    policy_state.validate()
    policy_history_rows: list[dict] = []
    automatic_cb = config.central_bank_mode != "fixed"
    if automatic_cb and any(a.interest_rate != 0 for a in policy_schedule.values()):
        raise ValueError("Automatic central bank owns the interest rate; scheduled rate changes are not allowed")
    rate_history = [policy_state.interest_rate]


    # Local aliases keep the economic equations readable while SimulationConfig
    # remains the single source of truth for scalar run settings.
    years = config.simulation_years
    annual_inflation = config.annual_inflation
    price_noise = config.monthly_price_noise_std
    tax_rate = config.tax_rate
    demographic_growth = config.demographic_growth
    company_growth_sensitivity = config.company_growth_sensitivity
    allow_company_exits = config.allow_company_exits
    price_adjustment_speed = config.price_adjustment_speed
    price_adjustment_speed_up = config.price_adjustment_speed_up
    price_adjustment_speed_down = config.price_adjustment_speed_down
    price_cut_imbalance_threshold = config.price_cut_imbalance_threshold
    inflation_expectation_anchor_weight = config.inflation_expectation_anchor_weight
    production_adjustment_speed = config.production_adjustment_speed
    production_adjustment_speed_up = config.production_adjustment_speed_up
    production_adjustment_speed_down = config.production_adjustment_speed_down
    max_monthly_price_change = config.max_monthly_price_change
    max_monthly_price_increase = config.max_monthly_price_increase
    max_monthly_price_decrease = config.max_monthly_price_decrease
    max_monthly_production_change = config.max_monthly_production_change
    max_monthly_production_increase = config.max_monthly_production_increase
    max_monthly_production_decrease = config.max_monthly_production_decrease
    inventory_price_pressure_weight = config.inventory_price_pressure_weight
    goods_inventory_carryover_rate = config.goods_inventory_carryover_rate
    initial_inventory_months = config.initial_inventory_months
    entry_shortage_weight = config.entry_shortage_weight
    entry_demand_growth_weight = config.entry_demand_growth_weight
    entry_margin_weight = config.entry_margin_weight
    exit_surplus_weight = config.exit_surplus_weight
    exit_demand_decline_weight = config.exit_demand_decline_weight
    exit_loss_weight = config.exit_loss_weight
    max_entries_per_product = config.max_entries_per_product
    max_exits_per_product = config.max_exits_per_product
    entry_capacity_share = config.entry_capacity_share
    exit_capacity_share = config.exit_capacity_share
    min_entry_score = config.min_entry_score
    min_exit_score = config.min_exit_score
    product_innovation_chance = config.product_innovation_chance
    innovation_demand_share = config.innovation_demand_share
    innovation_output_share = config.innovation_output_share
    innovation_price_min_multiplier = config.innovation_price_min_multiplier
    innovation_price_max_multiplier = config.innovation_price_max_multiplier
    innovation_elasticity_noise = config.innovation_elasticity_noise
    innovation_initial_firms = config.innovation_initial_firms
    max_new_products_per_month = config.max_new_products_per_month
    new_products_can_innovate = config.new_products_can_innovate
    product_retirement_enabled = config.product_retirement_enabled
    product_retirement_min_age_months = config.product_retirement_min_age_months
    product_retirement_low_demand_months = config.product_retirement_low_demand_months
    product_retirement_market_share_threshold = config.product_retirement_market_share_threshold
    max_product_retirements_per_month = config.max_product_retirements_per_month
    labor_force_participation = config.labor_force_participation
    initial_unemployment_rate = config.initial_unemployment_rate
    labor_income_share_p0 = config.labor_income_share_p0
    labor_output_elasticity = config.labor_output_elasticity
    labor_wage_demand_elasticity = config.labor_wage_demand_elasticity
    annual_labor_productivity_growth = config.annual_labor_productivity_growth
    wage_adjustment_speed = config.wage_adjustment_speed
    wage_inflation_pass_through = config.wage_inflation_pass_through
    wage_productivity_pass_through = config.wage_productivity_pass_through
    max_monthly_wage_change = config.max_monthly_wage_change
    unemployment_transfer_rate = config.unemployment_transfer_rate
    corporate_profit_tax_rate = config.corporate_profit_tax_rate
    government_consumption_share = config.government_consumption_share
    general_transfer_share = config.general_transfer_share
    government_reserve_share = config.government_reserve_share
    initial_public_debt = config.initial_public_debt
    debt_interest_rate = config.debt_interest_rate
    max_government_demand_growth = config.max_government_demand_growth
    interest_rate = config.interest_rate
    neutral_interest_rate = config.neutral_interest_rate
    savings_rate_sensitivity = config.savings_rate_sensitivity
    annual_depreciation_rate = config.annual_depreciation_rate
    capital_output_ratio = config.capital_output_ratio
    initial_capacity_utilization = config.initial_capacity_utilization
    profit_retention_rate = config.profit_retention_rate
    investment_interest_sensitivity = config.investment_interest_sensitivity
    capital_efficiency = config.capital_efficiency
    max_monthly_capacity_growth = config.max_monthly_capacity_growth
    max_investment_share_of_funds = config.max_investment_share_of_funds
    underutilization_scrap_threshold = config.underutilization_scrap_threshold
    annual_underutilization_scrap_rate = config.annual_underutilization_scrap_rate

    months = int(years) * 12
    if months <= 0:
        raise ValueError("Simulation years must be positive")

    class_order = classes["Class"].astype(str).tolist()
    basket_calibration, baseline_spending, baseline_qty = calibrate_baseline_spending(
        products, households, basket_preferences, class_order
    )

    product_meta = products.copy().reset_index(drop=True)
    product_meta["Root_Product"] = product_meta["Product"].astype(str)
    product_meta["Parent_Product_ID"] = ""
    product_meta["Created_Period_Month"] = 0
    product_meta["Created_Year"] = 0
    product_meta["Created_Month"] = 0
    product_meta["Is_Innovation"] = False
    product_meta["Generation"] = 0
    product_meta["Launch_Price"] = product_meta["Base_Price"].astype(float)

    product_ids = product_meta["Product_ID"].astype(str).to_numpy()
    base_prices = products["Base_Price"].to_numpy(float)
    base_output = products["Quantity_P0"].to_numpy(float)
    elasticities = products["Elasticity_Abs"].to_numpy(float)

    current_prices = base_prices.copy()
    demand_ref_prices = base_prices.copy()
    real_base_prices = base_prices.copy()
    cpi_ref_prices = base_prices.copy()
    current_production = base_output.copy()
    inventory = base_output * float(initial_inventory_months)
    capital_stock, current_capacity = initialize_capital_state(
        base_prices,
        base_output,
        capital_output_ratio=capital_output_ratio,
        initial_capacity_utilization=initial_capacity_utilization,
    )
    prior_imbalance = np.zeros(len(base_output), dtype=float)
    prior_margin = np.zeros(len(base_output), dtype=float)
    product_low_demand_streak = np.zeros(len(base_output), dtype=int)

    # Firm counts are now endogenous. Market structure is reclassified from the
    # active number of producers after every annual entry/exit event.
    firm_counts = products["Number_of_Firms"].to_numpy(int).copy()
    market_structure = classify_market(firm_counts)

    initial_households = len(households)
    current_households = initial_households
    initial_companies = len(companies)
    current_companies = initial_companies

    base_gdp_monthly = float(np.sum(base_prices * base_output))
    if base_gdp_monthly <= 0:
        raise ValueError("Period-0 GDP is zero")
    cpi_weights = (base_prices * base_output) / base_gdp_monthly
    next_variant_number = 1

    base_class_budget = (
        households.groupby("Class", observed=True)["Consumption"].sum()
        .reindex(class_order)
        .fillna(0.0)
        .to_numpy(float)
    )

    labor_calibration = prepare_labor_market(
        households=households,
        classes=classes,
        employment_settings=employment_settings,
        labor_force_participation=labor_force_participation,
        initial_unemployment_rate=initial_unemployment_rate,
        labor_income_share_p0=labor_income_share_p0,
        base_gdp_monthly=base_gdp_monthly,
    )
    current_average_wage = float(labor_calibration["base_average_wage"])
    period0_labor, period0_class_income, _ = labor_and_income_state(
        year=0,
        period_month=0,
        month_in_year=0,
        current_households=current_households,
        classes=classes,
        labor_calibration=labor_calibration,
        labor_force_participation=labor_force_participation,
        annual_labor_productivity_growth=annual_labor_productivity_growth,
        labor_output_elasticity=labor_output_elasticity,
        labor_wage_demand_elasticity=labor_wage_demand_elasticity,
        price_level=1.0,
        base_real_output=base_gdp_monthly,
        planned_real_output=base_gdp_monthly,
        nominal_output=base_gdp_monthly,
        average_wage=current_average_wage,
        tax_rate=tax_rate,
        unemployment_transfer_rate=unemployment_transfer_rate,
        corporate_profit_tax_rate=corporate_profit_tax_rate,
        savings_settings=savings_settings,
        interest_rate=interest_rate,
        neutral_interest_rate=neutral_interest_rate,
        savings_rate_sensitivity=savings_rate_sensitivity,
        profit_retention_rate=profit_retention_rate,
        general_transfers_by_class=np.zeros(len(class_order), dtype=float),
    )

    accumulated_savings_by_class = np.zeros(len(class_order), dtype=float)
    period0_class_income["Accumulated_Savings"] = 0.0
    investment_funding_pool = 0.0

    fixed_cost_p0_total = float(companies["Fixed_Cost_P0"].sum())
    avg_fixed_cost_p0_per_company = fixed_cost_p0_total / max(initial_companies, 1)
    avg_variable_cost_ratio = (
        float(companies["Variable_Cost_P0"].sum()) / base_gdp_monthly
        if base_gdp_monthly > 0 else 0.0
    )

    # Phase 3 fiscal state. Period-0 taxes seed Month-1 government budgets.
    period0_household_tax = float(period0_labor["Household_Taxes"])
    period0_corporate_tax = float(period0_labor["Corporate_Tax_Proxy"])
    period0_gross_tax = period0_household_tax + period0_corporate_tax
    current_government_purchase_budget = period0_gross_tax * float(government_consumption_share)
    current_general_transfer_budget = period0_gross_tax * float(general_transfer_share)
    public_debt = max(float(initial_public_debt), 0.0)

    monthly_rows: list[dict] = []
    product_rows: list[dict] = []
    market_event_rows: list[dict] = []
    product_event_rows: list[dict] = []
    household_income_rows: list[dict] = period0_class_income.to_dict("records")
    government_rows: list[dict] = []
    company_events = [{
        "Year": 0,
        "Event": "Initial",
        "Companies_Before": initial_companies,
        "Requested_Change": 0,
        "Actual_Change": 0,
        "Companies_After": initial_companies,
        "Prior_Year_Real_GDP_Growth": 0.0,
    }]

    money_stock = initial_money(base_gdp_monthly, config.initial_money_velocity)
    initial_money_period = MoneyPeriod(money_stock, 0., money_stock, money_stock, money_stock * config.money_velocity_ceiling / 12)
    monthly_rows.append({
        **monetary_metrics(initial_money_period, base_gdp_monthly, base_gdp_monthly, base_gdp_monthly, base_gdp_monthly, 1.),
        **trade_initial_metrics(config, base_gdp_monthly),
        "Period_Month": 0,
        "Year": 0,
        "Month_in_Year": 0,
        "Household_Count": current_households,
        "Company_Count": current_companies,
        "Nominal_GDP_Monthly": base_gdp_monthly,
        "Nominal_GDP_Annualized": base_gdp_monthly * 12.0,
        "Nominal_GDP_Growth_MoM": 0.0,
        "Real_GDP_Monthly_Base_Prices": base_gdp_monthly,
        "Real_GDP_Growth_MoM": 0.0,
        "CPI_Index": 100.0,
        "Inflation_MoM": 0.0,
        "Inflation_12M": 0.0,
        "GDP_Deflator_Index": 100.0,
        "GDP_Deflator_Inflation_12M": 0.0,
        "CPI_Deflator_Inflation_Gap": 0.0,
        "Nominal_GDP_Expenditure_Check": base_gdp_monthly,
        "Real_GDP_Expenditure_Check": base_gdp_monthly,
        "Nominal_GDP_Accounting_Gap": 0.0,
        "Real_GDP_Accounting_Gap": 0.0,
        "Inventory_Investment_Nominal": 0.0,
        "Planned_Consumption": float(period0_labor["Household_Consumption_Budget"]),
        "Household_Savings": float(period0_labor["Household_Savings"]),
        "Household_Savings_Rate": float(period0_labor["Household_Savings"] / max(period0_labor["Household_Disposable_Income"], 1e-9)),
        "Accumulated_Household_Savings": 0.0,
        "Retained_Business_Income": float(period0_labor["Retained_Business_Income"]),
        "Investment_Funding_Pool_End": investment_funding_pool,
        "Desired_Investment": 0.0,
        "Planned_Investment": 0.0,
        "Realized_Investment": 0.0,
        "Unmet_Investment_Demand_Value": 0.0,
        "Capital_Stock_End": float(capital_stock.sum()),
        "Capital_Depreciation": 0.0,
        "Capacity_Utilization": float(np.sum(current_production) / max(np.sum(current_capacity), 1e-9)),
        "Realized_Consumption_Sales": base_gdp_monthly,
        "Unmet_Demand_Value": 0.0,
        "Inventory_Value": float(np.sum(inventory * base_prices)),
        "Shortage_Product_Share": 0.0,
        "Average_Imbalance": 0.0,
        "Producer_Profit": float(companies["Profit_P0"].sum()),
        "Median_Product_Price_Change": 0.0,
        "Monopoly_Products": int(np.sum(market_structure == "Monopoly")),
        "Oligopoly_Products": int(np.sum(market_structure == "Oligopoly")),
        "Competitive_Products": int(np.sum(market_structure == "Competitive")),
        "Product_Count": len(product_meta),
        "New_Products_This_Month": 0,
        "Retired_Products_This_Month": 0,
        "Labor_Force": period0_labor["Labor_Force"],
        "Employment": period0_labor["Employment"],
        "Unemployment": period0_labor["Unemployment"],
        "Employment_Rate": period0_labor["Employment_Rate"],
        "Unemployment_Rate": period0_labor["Unemployment_Rate"],
        "Average_Wage": period0_labor["Average_Wage"],
        "Wage_Growth_MoM": 0.0,
        "Labor_Income": period0_labor["Labor_Income"],
        "Capital_Income": period0_labor["Capital_Income"],
        "Household_Gross_Income": period0_labor["Household_Gross_Income"],
        "Household_Taxes": period0_labor["Household_Taxes"],
        "Household_Disposable_Income": period0_labor["Household_Disposable_Income"],
        "Household_Transfers": period0_labor["Transfers"],
        "Household_Unemployment_Transfers": period0_labor["Unemployment_Transfers"],
        "Household_General_Transfers": period0_labor["General_Transfers"],
        "Corporate_Tax_Revenue": period0_corporate_tax,
        "Government_Revenue": period0_gross_tax,
        "Government_Purchases": 0.0,
        "Government_Purchase_Budget": current_government_purchase_budget,
        "Government_Budget_Balance": period0_gross_tax - period0_labor["Unemployment_Transfers"],
        "Public_Debt_End": public_debt,
        "Income_Gini_Class_Average": period0_labor["Income_Gini_Class_Average"],
        "Labor_Productivity_Index": period0_labor["Labor_Productivity_Index"],
        "Real_Wage_Index": period0_labor["Real_Wage_Index"],
        "Labor_Wage_Demand_Factor": period0_labor["Labor_Wage_Demand_Factor"],
        "Labor_Constraint_Production_Factor": 1.0,
        "Policy_Income_Tax_Rate": policy_state.tax_rate,
        "Policy_Corporate_Tax_Rate": policy_state.corporate_profit_tax_rate,
        "Policy_Interest_Rate": policy_state.interest_rate,
        "Consumption_Effective_Rate": policy_state.interest_rate,
        "Investment_Effective_Rate": policy_state.interest_rate,
        "Policy_Government_Purchase_Share": policy_state.government_consumption_share,
        "Policy_General_Transfer_Share": policy_state.general_transfer_share,
        "Policy_Government_Reserve_Share": policy_state.government_reserve_share,
        "Policy_Unemployment_Benefit_Rate": policy_state.unemployment_transfer_rate,
        "Policy_Profit_Retention_Rate": policy_state.profit_retention_rate,
    })

    government_rows.append({
        "Period_Month": 0, "Year": 0, "Month_in_Year": 0,
        "Household_Tax_Revenue": period0_household_tax,
        "Corporate_Tax_Revenue": period0_corporate_tax,
        "Import_Tariff_Revenue": 0.0,
        "Government_Revenue": period0_gross_tax,
        "Unemployment_Benefits": float(period0_labor["Unemployment_Transfers"]),
        "General_Transfers": 0.0,
        "Government_Purchase_Budget": current_government_purchase_budget,
        "Government_Purchases": 0.0,
        "Debt_Interest": 0.0,
        "Government_Spending": float(period0_labor["Unemployment_Transfers"]),
        "Government_Budget_Balance": period0_gross_tax - float(period0_labor["Unemployment_Transfers"]),
        "Public_Debt_Begin": public_debt,
        "Public_Debt_End": public_debt,
    })

    cpi_history = [100.0]
    gdp_deflator_history = [100.0]
    prev_nominal_gdp = base_gdp_monthly
    prev_real_gdp = base_gdp_monthly
    prior_year_real_growth = 0.0
    annual_real_flows: dict[int, float] = {}

    for t in range(1, months + 1):
        year = (t - 1) // 12 + 1
        month_in_year = (t - 1) % 12 + 1

        # Policy decisions occur at the start of a simulated year. Explicit user
        # schedules take precedence. Otherwise a deterministic agent can observe
        # the completed prior year and propose one bounded PolicyAction.
        action = policy_schedule.get(year) if month_in_year == 1 else None
        decision_source = "schedule" if action is not None else None
        observation = None
        if month_in_year == 1 and action is None and policy_agent is not None and year > 1:
            prior_rows = [r for r in monthly_rows if int(r.get("Year", -1)) == year - 1]
            if prior_rows:
                last = prior_rows[-1]
                annual_nominal = float(sum(float(r.get("Nominal_GDP_Monthly", 0.0)) for r in prior_rows))
                annual_investment = float(sum(float(r.get("Realized_Investment", 0.0)) for r in prior_rows))
                annual_budget = float(sum(float(r.get("Government_Budget_Balance", 0.0)) for r in prior_rows))
                observation = EconomicSnapshot(
                    year=year - 1,
                    real_gdp_growth=float(prior_year_real_growth),
                    inflation=float(last.get("Inflation_12M", 0.0)),
                    inflation_target=float(config.annual_inflation),
                    unemployment_rate=float(last.get("Unemployment_Rate", 0.0)),
                    income_gini=float(last.get("Income_Gini_Class_Average", 0.0)),
                    debt_to_gdp=float(last.get("Public_Debt_End", 0.0)) / max(annual_nominal, 1e-9),
                    capacity_utilization=float(last.get("Capacity_Utilization", 0.0)),
                    household_savings_rate=float(last.get("Household_Savings_Rate", 0.0)),
                    investment_share_of_gdp=annual_investment / max(annual_nominal, 1e-9),
                    government_budget_balance_share=annual_budget / max(annual_nominal, 1e-9),
                )
                action = policy_agent.decide(observation, policy_state, config)
                decision_source = "deterministic_agent"

        if month_in_year == 1 and action is not None:
            if automatic_cb and action.interest_rate != 0:
                action = replace(action, interest_rate=0.0, reason=action.reason + " [Rate proposal omitted: central bank owns rates.]")
            before_policy = policy_state
            policy_state = apply_policy_action(policy_state, action)
            decision = PolicyDecision(year, before_policy, action, policy_state)
            record = decision.to_record()
            record["Period_Month"] = t
            record["Decision_Source"] = decision_source
            if policy_agent is not None and decision_source == "deterministic_agent":
                record["Agent_Key"] = policy_agent.key
                record["Agent_Name"] = policy_agent.name
            if observation is not None:
                for key, value in observation.to_dict().items():
                    record[f"Observed_{key}"] = value
            policy_history_rows.append(record)

            tax_rate = policy_state.tax_rate
            corporate_profit_tax_rate = policy_state.corporate_profit_tax_rate
            interest_rate = policy_state.interest_rate
            government_consumption_share = policy_state.government_consumption_share
            general_transfer_share = policy_state.general_transfer_share
            government_reserve_share = policy_state.government_reserve_share
            unemployment_transfer_rate = policy_state.unemployment_transfer_rate
            profit_retention_rate = policy_state.profit_retention_rate

            # Fiscal shares apply immediately to the most recently observed tax
            # revenue instead of waiting for an extra annual cycle.
            if government_rows:
                latest_tax_revenue = float(government_rows[-1].get("Government_Revenue", 0.0))
                current_government_purchase_budget = latest_tax_revenue * government_consumption_share
                current_general_transfer_budget = latest_tax_revenue * general_transfer_share

        # Quarterly decisions use completed observations only, first in month 4.
        if automatic_cb and t > 1 and (t-1) % 3 == 0:
            last = monthly_rows[-1]
            potential = base_gdp_monthly * (float(last["Household_Count"]) / config.num_households) * (1 + config.annual_labor_productivity_growth) ** ((t-1)/12)
            output_gap = float(last["Real_GDP_Monthly_Base_Prices"]) / max(potential, 1e-9) - 1
            rate_decision = decide_rate(config, policy_state.interest_rate, float(last["Inflation_12M"]), output_gap)
            before = policy_state
            action_cb = PolicyAction(interest_rate=rate_decision.new_rate - before.interest_rate, reason="Quarterly central bank rule: inflation and output gap")
            policy_state = apply_policy_action(before, action_cb)
            interest_rate = policy_state.interest_rate
            record = PolicyDecision(year, before, action_cb, policy_state).to_record()
            record.update(Period_Month=t, Decision_Source="central_bank", Observed_inflation=rate_decision.inflation, Observed_output_gap=output_gap, Target_Interest_Rate=rate_decision.target_rate)
            policy_history_rows.append(record)
        rate_history.append(interest_rate)
        consumption_rate = lagged_rate(rate_history, config.cb_consumption_lag) if automatic_cb else interest_rate
        investment_rate = lagged_rate(rate_history, config.cb_investment_lag) if automatic_cb else interest_rate

        # Annual demographic update and intelligent firm entry/exit at the start
        # of each year after Year 1. Total entry is still tied to real GDP growth;
        # product allocation is based on the prior year's microeconomic signals.
        if month_in_year == 1 and year > 1:
            current_households = int(round(
                initial_households * ((1.0 + demographic_growth) ** (year - 1))
            ))

            before = current_companies
            growth_signal = prior_year_real_growth * company_growth_sensitivity
            if growth_signal >= 0:
                requested_change = int(round(current_companies * growth_signal))
            elif allow_company_exits:
                requested_change = -min(
                    current_companies - 1,
                    int(round(current_companies * abs(growth_signal))),
                )
            else:
                requested_change = 0

            product_ids = product_meta["Product_ID"].astype(str).to_numpy()
            metrics = prior_year_market_metrics(
                product_rows, year - 1, product_ids
            )
            scored = score_markets(
                metrics,
                entry_shortage_weight,
                entry_demand_growth_weight,
                entry_margin_weight,
                exit_surplus_weight,
                exit_demand_decline_weight,
                exit_loss_weight,
            )
            market_delta = allocate_market_changes(
                requested_change,
                scored,
                firm_counts,
                product_ids,
                rng,
                max_entries_per_product=max_entries_per_product,
                max_exits_per_product=max_exits_per_product,
                min_entry_score=min_entry_score,
                min_exit_score=min_exit_score,
            )
            actual_change = int(market_delta.sum())

            # Entry/exit changes productive capacity. One entrant receives a share
            # of average incumbent capacity; one exit removes a share of it.
            for i, delta in enumerate(market_delta):
                if delta == 0:
                    continue
                old_firms = max(int(firm_counts[i]), 1)
                old_structure = str(market_structure[i])
                old_production = float(current_production[i])

                if delta > 0:
                    capacity_factor = 1.0 + entry_capacity_share * (delta / old_firms)
                else:
                    capacity_factor = max(
                        0.05,
                        1.0 - exit_capacity_share * (abs(delta) / old_firms),
                    )
                current_production[i] *= capacity_factor
                current_capacity[i] *= capacity_factor
                capital_stock[i] *= capacity_factor
                firm_counts[i] = max(1, firm_counts[i] + delta)

                new_structure = str(classify_market(np.array([firm_counts[i]]))[0])
                market_structure[i] = new_structure
                score_row = scored.loc[scored["Product_ID"] == product_ids[i]].iloc[0]
                market_event_rows.append({
                    "Year": year,
                    "Product_ID": product_ids[i],
                    "Event": "Entry" if delta > 0 else "Exit",
                    "Firm_Change": int(delta),
                    "Firms_Before": old_firms,
                    "Firms_After": int(firm_counts[i]),
                    "Market_Before": old_structure,
                    "Market_After": new_structure,
                    "Production_Before": old_production,
                    "Production_After": float(current_production[i]),
                    "Entry_Score": float(score_row["Entry_Score"]),
                    "Exit_Score": float(score_row["Exit_Score"]),
                    "Prior_Shortage_Rate": float(score_row["Shortage_Rate"]),
                    "Prior_Demand_Growth": float(score_row["Demand_Growth"]),
                    "Prior_Profit_Margin": float(score_row["Profit_Margin"]),
                    "Prior_Inventory_Months": float(score_row["Inventory_Months"]),
                })

            current_companies += actual_change
            company_events.append({
                "Year": year,
                "Event": "Entry" if actual_change > 0 else "Exit" if actual_change < 0 else "No change",
                "Companies_Before": before,
                "Requested_Change": requested_change,
                "Actual_Change": actual_change,
                "Companies_After": current_companies,
                "Prior_Year_Real_GDP_Growth": prior_year_real_growth,
            })

        # Monthly product innovation. New variants inherit their parent's category/unit,
        # but receive a new name and launch price. Demand, production, inventory and CPI
        # weight are split from the parent so product creation itself does not manufacture
        # demand, output, or inflation from nothing.
        (
            product_meta, baseline_qty, current_prices, demand_ref_prices,
            real_base_prices, cpi_ref_prices, cpi_weights, current_production,
            inventory, elasticities, firm_counts, market_structure,
            innovation_events, next_variant_number,
        ) = launch_product_variants(
            product_meta=product_meta,
            baseline_qty=baseline_qty,
            current_prices=current_prices,
            demand_ref_prices=demand_ref_prices,
            real_base_prices=real_base_prices,
            cpi_ref_prices=cpi_ref_prices,
            cpi_weights=cpi_weights,
            current_production=current_production,
            inventory=inventory,
            elasticities=elasticities,
            firm_counts=firm_counts,
            market_structure=market_structure,
            innovation_chance=product_innovation_chance,
            innovation_demand_share=innovation_demand_share,
            innovation_output_share=innovation_output_share,
            innovation_price_min_multiplier=innovation_price_min_multiplier,
            innovation_price_max_multiplier=innovation_price_max_multiplier,
            innovation_elasticity_noise=innovation_elasticity_noise,
            innovation_initial_firms=innovation_initial_firms,
            max_new_products_per_month=max_new_products_per_month,
            new_products_can_innovate=new_products_can_innovate,
            year=year,
            month_in_year=month_in_year,
            period_month=t,
            rng=rng,
            next_variant_number=next_variant_number,
        )
        if not innovation_events.empty:
            product_event_rows.extend(innovation_events.to_dict("records"))
            product_low_demand_streak = np.concatenate([
                product_low_demand_streak,
                np.zeros(len(innovation_events), dtype=int),
            ])
        new_products_this_month = len(innovation_events)
        product_ids = product_meta["Product_ID"].astype(str).to_numpy()

        if not innovation_events.empty:
            child_capital: list[float] = []
            child_capacity: list[float] = []
            child_prior_imbalance: list[float] = []
            child_prior_margin: list[float] = []
            for event in innovation_events.to_dict("records"):
                parent_id = str(event["Parent_Product_ID"])
                parent_idx = int(np.flatnonzero(product_ids == parent_id)[0])
                share = float(event["Output_Share_Transferred"])
                transferred_capital = float(capital_stock[parent_idx] * share)
                transferred_capacity = float(current_capacity[parent_idx] * share)
                capital_stock[parent_idx] *= (1.0 - share)
                current_capacity[parent_idx] *= (1.0 - share)
                child_capital.append(transferred_capital)
                child_capacity.append(transferred_capacity)
                child_prior_imbalance.append(float(prior_imbalance[parent_idx]))
                child_prior_margin.append(float(prior_margin[parent_idx]))
            capital_stock = np.concatenate([capital_stock, np.asarray(child_capital, dtype=float)])
            current_capacity = np.concatenate([current_capacity, np.asarray(child_capacity, dtype=float)])
            prior_imbalance = np.concatenate([prior_imbalance, np.asarray(child_prior_imbalance, dtype=float)])
            prior_margin = np.concatenate([prior_margin, np.asarray(child_prior_margin, dtype=float)])

        household_factor = current_households / initial_households
        general_transfers_by_class = distribute_general_transfers(
            current_general_transfer_budget, current_households, classes, government_transfers
        )

        # ---- Phase 2 labor market + Phase 3 transfers ----
        # First test whether the production plan can be staffed. If labor demand
        # exceeds the labor force, physical output is scaled before household
        # income and product demand are calculated.
        planned_real_pre_labor = float(np.sum(current_production * real_base_prices))
        planned_nominal_pre_labor = float(np.sum(current_production * current_prices))
        labor_probe, _, labor_factor = labor_and_income_state(
            year=year,
            period_month=t,
            month_in_year=month_in_year,
            current_households=current_households,
            classes=classes,
            labor_calibration=labor_calibration,
            labor_force_participation=labor_force_participation,
            annual_labor_productivity_growth=annual_labor_productivity_growth,
            labor_output_elasticity=labor_output_elasticity,
            labor_wage_demand_elasticity=labor_wage_demand_elasticity,
            price_level=cpi_history[-1] / 100.0,
            base_real_output=base_gdp_monthly,
            planned_real_output=planned_real_pre_labor,
            nominal_output=planned_nominal_pre_labor,
            average_wage=current_average_wage,
            tax_rate=tax_rate,
            unemployment_transfer_rate=unemployment_transfer_rate,
            corporate_profit_tax_rate=corporate_profit_tax_rate,
            savings_settings=savings_settings,
            interest_rate=consumption_rate,
            neutral_interest_rate=neutral_interest_rate,
            savings_rate_sensitivity=savings_rate_sensitivity,
            profit_retention_rate=profit_retention_rate,
            general_transfers_by_class=general_transfers_by_class,
        )
        desired_employment_signal = labor_probe["Desired_Employment_Pre_Constraint"]
        if labor_factor < 1.0:
            current_production = current_production * labor_factor

        planned_real_after_labor = float(np.sum(current_production * real_base_prices))
        planned_nominal_after_labor = float(np.sum(current_production * current_prices))
        labor_macro, class_income_df, _ = labor_and_income_state(
            year=year,
            period_month=t,
            month_in_year=month_in_year,
            current_households=current_households,
            classes=classes,
            labor_calibration=labor_calibration,
            labor_force_participation=labor_force_participation,
            annual_labor_productivity_growth=annual_labor_productivity_growth,
            labor_output_elasticity=labor_output_elasticity,
            labor_wage_demand_elasticity=labor_wage_demand_elasticity,
            price_level=cpi_history[-1] / 100.0,
            base_real_output=base_gdp_monthly,
            planned_real_output=planned_real_after_labor,
            nominal_output=planned_nominal_after_labor,
            average_wage=current_average_wage,
            tax_rate=tax_rate,
            unemployment_transfer_rate=unemployment_transfer_rate,
            corporate_profit_tax_rate=corporate_profit_tax_rate,
            savings_settings=savings_settings,
            interest_rate=consumption_rate,
            neutral_interest_rate=neutral_interest_rate,
            savings_rate_sensitivity=savings_rate_sensitivity,
            profit_retention_rate=profit_retention_rate,
            general_transfers_by_class=general_transfers_by_class,
        )
        labor_macro["Desired_Employment_Pre_Constraint"] = desired_employment_signal
        labor_macro["Labor_Constraint_Production_Factor"] = labor_factor

        monthly_class_savings = (
            class_income_df.set_index("Class")["Savings"]
            .reindex(class_order).fillna(0.0).to_numpy(float)
        )
        accumulated_savings_by_class += monthly_class_savings
        accumulated_map = dict(zip(class_order, accumulated_savings_by_class))
        class_income_df["Accumulated_Savings"] = class_income_df["Class"].map(accumulated_map).astype(float)
        household_income_rows.extend(class_income_df.to_dict("records"))

        # Savings and retained business income become financial resources available
        # for productive investment. The pool can carry unused funds forward.
        new_investment_funds = float(labor_macro["Household_Savings"] + labor_macro["Retained_Business_Income"])
        investment_funding_pool += new_investment_funds
        recipient_scores, capacity_utilization_by_product = investment_market_scores(
            current_production, current_capacity, prior_imbalance, prior_margin
        )
        desired_investment = desired_investment_budget(
            capital_stock,
            recipient_scores,
            annual_depreciation_rate=annual_depreciation_rate,
            interest_rate=investment_rate,
            neutral_interest_rate=neutral_interest_rate,
            interest_sensitivity=investment_interest_sensitivity,
        )
        planned_investment_budget = min(
            desired_investment,
            max(investment_funding_pool, 0.0) * max_investment_share_of_funds,
        )

        class_budgets = (
            class_income_df.set_index("Class")["Consumption_Budget"]
            .reindex(class_order).fillna(0.0).to_numpy(float)
        )

        demand_by_class, planned_spending = monthly_class_product_demand(
            baseline_qty=baseline_qty,
            current_prices=current_prices,
            base_prices=demand_ref_prices,
            elasticities=elasticities,
            class_budgets=class_budgets,
            household_factor=household_factor,
        )
        household_demand = demand_by_class.sum(axis=0)
        government_demand_qty, government_planned_spending = government_product_demand(
            purchase_budget=current_government_purchase_budget,
            product_meta=product_meta,
            current_prices=current_prices,
            current_production=current_production,
            government_demand=government_demand,
        )
        investment_demand_qty, investment_planned_spending = allocate_investment_goods_demand(
            planned_investment_budget,
            product_meta,
            current_prices,
            current_production,
            investment_demand,
        )
        # Phase 5B: monetary turnover limits final purchases, not production or prices.
        money_period = advance_money(money_stock, config.annual_money_growth,
            config.money_velocity_ceiling, consumption_rate, neutral_interest_rate,
            config.money_rate_sensitivity)
        money_stock = money_period.closing
        unconstrained_purchases = float(np.sum((household_demand + government_demand_qty + investment_demand_qty) * current_prices))
        money_scale = liquidity_scale(unconstrained_purchases, money_period.turnover_limit, config.money_mode)
        household_demand *= money_scale
        government_demand_qty *= money_scale
        investment_demand_qty *= money_scale
        planned_spending *= money_scale
        government_planned_spending *= money_scale
        investment_planned_spending *= money_scale
        # Foreign supply replaces part of existing household spending, rather than
        # adding to the household budget. Domestic liquidity is applied first;
        # the foreign buyer's separately financed exports do not consume this limit.
        exchange_opening = exchange_rate
        foreign_level = foreign_price_index(config, t) if trade_active else 1.0
        if trade_active:
            last = monthly_rows[-1]
            exchange_rate = next_exchange_rate(
                config, exchange_opening,
                prior_trade_balance_share=last["Trade_Balance_to_GDP"],
                domestic_interest_rate=policy_state.interest_rate,
                domestic_inflation=last["Inflation_12M"] if t > 1 else config.annual_inflation,
                domestic_price_index=last["GDP_Deflator_Index"] / 100.0,
                foreign_price_level=foreign_price_index(config, t - 1),
            )
            import_weight, export_weight = product_trade_weights(product_meta, trade_settings)
            border_prices = real_base_prices * foreign_level * exchange_rate
            landed_prices = border_prices * (1.0 + config.import_tariff_rate)
            import_share = import_spending_share(config, import_weight, current_prices, landed_prices)
            import_budget = household_demand * current_prices * import_share
            import_qty = import_budget / np.maximum(landed_prices, 1e-9)
            household_demand *= 1.0 - import_share
            export_demand = export_quantity(config, export_weight, baseline_qty, real_base_prices,
                current_prices, border_prices, base_gdp_monthly, t)
            # Fixed base-period import mix for CPI; all categories keep their
            # existing base expenditure weights, including innovation splits.
            cpi_import_share = import_spending_share(config, import_weight, real_base_prices,
                real_base_prices * config.initial_exchange_rate * (1.0 + config.import_tariff_rate))
        else:
            border_prices = landed_prices = real_base_prices
            import_qty = import_share = cpi_import_share = export_demand = np.zeros_like(current_prices)
        import_border_value = import_qty * border_prices
        import_tariff_value = import_border_value * config.import_tariff_rate if trade_active else np.zeros_like(current_prices)
        import_landed_value = import_border_value + import_tariff_value
        # Domestic final demand includes the external buyer, but not imports.
        demand = household_demand + government_demand_qty + investment_demand_qty
        if trade_active:
            demand = demand + export_demand

        inventory_start = inventory.copy()
        available = current_production + inventory_start
        sales = np.minimum(demand, available)
        inventory_end = np.maximum(available - sales, 0.0)
        unmet_qty = np.maximum(demand - available, 0.0)

        # All carried inventory is available for sales, but old stock has only a
        # partial effect on price-setting. This avoids an obsolete inventory pile
        # creating a permanent deflationary signal.
        price_effective_supply = current_production + inventory_start * inventory_price_pressure_weight
        denom = np.maximum(demand + price_effective_supply, 1e-9)
        imbalance = (demand - price_effective_supply) / denom

        sales_value = sales * current_prices
        household_demand_share = np.divide(
            household_demand, np.maximum(demand, 1e-9), out=np.zeros_like(demand), where=demand > 0
        )
        government_demand_share = np.divide(
            government_demand_qty, np.maximum(demand, 1e-9), out=np.zeros_like(demand), where=demand > 0
        )
        investment_demand_share = np.divide(
            investment_demand_qty, np.maximum(demand, 1e-9), out=np.zeros_like(demand), where=demand > 0
        )
        household_sales_value = sales_value * household_demand_share
        government_sales_value = sales_value * government_demand_share
        investment_sales_value = sales_value * investment_demand_share
        export_demand_share = np.divide(export_demand, np.maximum(demand, 1e-9),
                                        out=np.zeros_like(demand), where=demand > 0)
        export_sales_qty = sales * export_demand_share
        export_sales_value = sales_value * export_demand_share
        export_unmet_qty = unmet_qty * export_demand_share
        household_unmet_qty = unmet_qty * household_demand_share
        government_unmet_qty = unmet_qty * government_demand_share
        investment_unmet_qty = unmet_qty * investment_demand_share
        production_value = current_production * current_prices
        domestic_output_value = float(np.sum(production_value))
        domestic_output_real = float(np.sum(current_production * real_base_prices))
        imports_value = float(import_border_value.sum())
        tariff_revenue = float(import_tariff_value.sum())
        exports_value = float(export_sales_value.sum())
        net_exports = exports_value - imports_value
        # Imports are valued at the border; household spending is at the landed
        # price. Import duties are taxes on products, part of market-price GDP.
        # In real accounts, use base-period exchange rate, prices and tariff rate.
        import_base_prices = real_base_prices * config.initial_exchange_rate
        imports_real = float(np.sum(import_qty * import_base_prices))
        tariff_revenue_real = imports_real * config.import_tariff_rate if trade_active else 0.0
        exports_real = float(np.sum(export_sales_qty * real_base_prices))
        nominal_gdp = domestic_output_value + tariff_revenue
        real_gdp = domestic_output_real + tariff_revenue_real

        # Independent expenditure-side accounting check. Household, government and
        # capital-goods sales plus the change in inventories should reconcile to
        # production GDP (within floating-point tolerance).
        inventory_change_nominal = float(np.sum((inventory_end - inventory_start) * current_prices))
        inventory_change_real = float(np.sum((inventory_end - inventory_start) * real_base_prices))
        domestic_consumption = float(household_sales_value.sum())
        imported_consumption = float(import_landed_value.sum())
        domestic_consumption_real = float(np.sum(sales * household_demand_share * real_base_prices))
        imported_consumption_real = imports_real + tariff_revenue_real
        government_purchases_real = float(np.sum(sales * government_demand_share * real_base_prices))
        private_investment_real = float(np.sum(sales * investment_demand_share * real_base_prices))
        if trade_active:
            nominal_gdp_expenditure = (domestic_consumption + imported_consumption + float(government_sales_value.sum())
                + float(investment_sales_value.sum()) + inventory_change_nominal + exports_value - imports_value)
            real_gdp_expenditure = (domestic_consumption_real + imported_consumption_real + government_purchases_real
                + private_investment_real + inventory_change_real + exports_real - imports_real)
        else:
            # Keep the exact Phase 5B arithmetic in the closed-economy mode.
            nominal_gdp_expenditure = float(sales_value.sum()) + inventory_change_nominal
            real_gdp_expenditure = float(np.sum(sales * real_base_prices)) + inventory_change_real
        nominal_accounting_gap = nominal_gdp - nominal_gdp_expenditure
        real_accounting_gap = real_gdp - real_gdp_expenditure
        gdp_deflator = 100.0 * nominal_gdp / max(real_gdp, 1e-9)
        gdp_deflator_inflation_12m = (
            gdp_deflator / gdp_deflator_history[t - 12] - 1.0
            if t >= 12
            else (gdp_deflator / 100.0) ** (12.0 / t) - 1.0
        )
        price_relatives = np.divide(
            current_prices, cpi_ref_prices, out=np.ones_like(current_prices), where=cpi_ref_prices > 0
        )
        import_price_relative = foreign_level * exchange_rate / config.initial_exchange_rate
        # Tariff is fixed during a run and is already in the base landed price.
        # A currency depreciation or foreign inflation raises the import CPI component.
        if trade_active:
            price_relatives = ((1.0 - cpi_import_share) * price_relatives
                               + cpi_import_share * import_price_relative)
        cpi = float(100.0 * np.sum(cpi_weights * price_relatives))
        # Fixed seed-weight price index for tradable exports (foreign currency).
        if trade_active:
            export_index_weights = cpi_weights * export_weight
            export_price_index = (100.0 * float(np.sum(export_index_weights * current_prices / cpi_ref_prices))
                                  / float(export_index_weights.sum()) * config.initial_exchange_rate / exchange_rate
                                  if export_index_weights.sum() > 0 else 100.0)
        else:
            export_price_index = 100.0
        inflation_mom = cpi / cpi_history[-1] - 1.0
        inflation_12m = (
            cpi / cpi_history[t - 12] - 1.0
            if t >= 12
            else (cpi / 100.0) ** (12.0 / t) - 1.0
        )

        # Product-level cost/profit proxy is used for next year's firm decisions.
        product_variable_cost = production_value * avg_variable_cost_ratio
        # Companies can produce more than one product, so product-level firm counts
        # cannot be multiplied by average company fixed cost directly. Allocate the
        # economy-wide fixed-cost pool across products by active producer presence.
        total_fixed_cost = (
            fixed_cost_p0_total
            * (cpi / 100.0)
            * (current_companies / initial_companies)
        )
        product_fixed_cost = total_fixed_cost * (
            firm_counts.astype(float) / max(float(firm_counts.sum()), 1.0)
        )
        product_profit_proxy = sales_value - product_variable_cost - product_fixed_cost
        product_margin_proxy = np.divide(
            product_profit_proxy,
            np.maximum(sales_value, 1e-9),
        )

        variable_cost = float(product_variable_cost.sum())
        fixed_cost = float(total_fixed_cost)
        producer_profit = float(sales_value.sum() - variable_cost - fixed_cost)
        corporate_tax_revenue = float(labor_macro["Corporate_Tax_Proxy"])
        household_tax_revenue = float(labor_macro["Household_Taxes"])
        realized_government_purchases = float(government_sales_value.sum())
        fiscal = fiscal_update(
            household_tax_revenue=household_tax_revenue,
            corporate_tax_revenue=corporate_tax_revenue,
            unemployment_benefits=labor_macro["Unemployment_Transfers"],
            general_transfers=labor_macro["General_Transfers"],
            realized_government_purchases=realized_government_purchases,
            public_debt_begin=public_debt,
            annual_debt_interest_rate=debt_interest_rate,
            import_tariff_revenue=tariff_revenue,
        )
        public_debt = fiscal["Public_Debt_End"]

        planned_total = float(planned_spending.sum())
        realized_consumption = domestic_consumption + imported_consumption
        planned_government_purchases = float(government_planned_spending.sum())
        realized_investment = float(investment_sales_value.sum())
        planned_investment = float(investment_planned_spending.sum())
        investment_funding_pool = max(investment_funding_pool - realized_investment, 0.0)
        unmet_household_value = float(np.sum(household_unmet_qty * current_prices))
        unmet_government_value = float(np.sum(government_unmet_qty * current_prices))
        unmet_investment_value = float(np.sum(investment_unmet_qty * current_prices))
        unmet_export_value = float(np.sum(export_unmet_qty * current_prices))
        unmet_value = unmet_household_value + unmet_government_value + unmet_investment_value + unmet_export_value
        inventory_value = float(np.sum(inventory_end * current_prices))

        capital_stock, next_capacity, capital_depreciation, investment_by_recipient = update_capital_and_capacity(
            capital_stock,
            current_capacity,
            realized_investment,
            recipient_scores,
            annual_depreciation_rate=annual_depreciation_rate,
            capital_efficiency=capital_efficiency,
            max_monthly_capacity_growth=max_monthly_capacity_growth,
            capacity_utilization=capacity_utilization_by_product,
            underutilization_scrap_threshold=underutilization_scrap_threshold,
            annual_underutilization_scrap_rate=annual_underutilization_scrap_rate,
        )
        aggregate_capacity_utilization = float(
            np.sum(current_production) / max(np.sum(current_capacity), 1e-9)
        )

        monthly_rows.append({
            **monetary_metrics(money_period, nominal_gdp, real_gdp, unconstrained_purchases,
                               float(sales_value.sum()) + imported_consumption, money_scale),
            "Exchange_Rate_Begin": exchange_opening,
            "Exchange_Rate_End": exchange_rate,
            "Exchange_Rate_Change_MoM": exchange_rate / exchange_opening - 1.0,
            "Foreign_Price_Index": 100.0 * foreign_level,
            "Import_Price_Index": 100.0 * import_price_relative,
            "Export_Price_Index": export_price_index,
            "Exports": exports_value, "Imports": imports_value, "Net_Exports": net_exports,
            "Exports_Real": exports_real, "Imports_Real": imports_real,
            "Import_Tariff_Revenue": tariff_revenue, "Import_Tariff_Revenue_Real": tariff_revenue_real,
            "Imported_Consumption": imported_consumption, "Domestic_Consumption": domestic_consumption,
            "Imported_Consumption_Real": imported_consumption_real, "Domestic_Consumption_Real": domestic_consumption_real,
            "Domestic_Output_Value": domestic_output_value, "Domestic_Output_Real": domestic_output_real,
            "Government_Purchases_Real": government_purchases_real, "Private_Investment_Real": private_investment_real,
            "Inventory_Investment_Real": inventory_change_real,
            "Planned_Exports": float(np.sum(export_demand * current_prices)),
            "Unmet_Export_Demand_Value": unmet_export_value,
            "Trade_Balance_to_GDP": net_exports / max(nominal_gdp, 1e-9),
            "Trade_Openness": (exports_value + imports_value) / max(nominal_gdp, 1e-9),
            "Import_Consumption_Share": imported_consumption / max(realized_consumption, 1e-9),
            "Period_Month": t,
            "Year": year,
            "Month_in_Year": month_in_year,
            "Household_Count": current_households,
            "Company_Count": current_companies,
            "Nominal_GDP_Monthly": nominal_gdp,
            "Nominal_GDP_Annualized": nominal_gdp * 12.0,
            "Nominal_GDP_Growth_MoM": nominal_gdp / prev_nominal_gdp - 1.0,
            "Real_GDP_Monthly_Base_Prices": real_gdp,
            "Real_GDP_Growth_MoM": real_gdp / prev_real_gdp - 1.0,
            "CPI_Index": cpi,
            "Inflation_MoM": inflation_mom,
            "Inflation_12M": inflation_12m,
            "GDP_Deflator_Index": gdp_deflator,
            "GDP_Deflator_Inflation_12M": gdp_deflator_inflation_12m,
            "CPI_Deflator_Inflation_Gap": inflation_12m - gdp_deflator_inflation_12m,
            "Nominal_GDP_Expenditure_Check": nominal_gdp_expenditure,
            "Real_GDP_Expenditure_Check": real_gdp_expenditure,
            "Nominal_GDP_Accounting_Gap": nominal_accounting_gap,
            "Real_GDP_Accounting_Gap": real_accounting_gap,
            "Inventory_Investment_Nominal": inventory_change_nominal,
            "Planned_Consumption": planned_total,
            "Household_Savings": float(labor_macro["Household_Savings"]),
            "Household_Savings_Rate": float(labor_macro["Household_Savings"] / max(labor_macro["Household_Disposable_Income"], 1e-9)),
            "Accumulated_Household_Savings": float(accumulated_savings_by_class.sum()),
            "Retained_Business_Income": float(labor_macro["Retained_Business_Income"]),
            "New_Investment_Funds": new_investment_funds,
            "Investment_Funding_Pool_End": float(investment_funding_pool),
            "Desired_Investment": float(desired_investment),
            "Planned_Investment": planned_investment,
            "Realized_Investment": realized_investment,
            "Capital_Stock_End": float(capital_stock.sum()),
            "Capital_Depreciation": float(capital_depreciation),
            "Capacity_Utilization": aggregate_capacity_utilization,
            "Realized_Consumption_Sales": realized_consumption,
            "Planned_Government_Purchases": planned_government_purchases,
            "Government_Purchases": realized_government_purchases,
            "Unmet_Household_Demand_Value": unmet_household_value,
            "Unmet_Government_Demand_Value": unmet_government_value,
            "Unmet_Investment_Demand_Value": unmet_investment_value,
            "Unmet_Demand_Value": unmet_value,
            "Inventory_Value": inventory_value,
            "Shortage_Product_Share": float(np.mean(unmet_qty > np.maximum(0.01 * demand, 1e-9))),
            "Average_Imbalance": float(np.mean(imbalance)),
            "Producer_Profit": producer_profit,
            "Median_Product_Price_Change": 0.0,
            "Monopoly_Products": int(np.sum(market_structure == "Monopoly")),
            "Oligopoly_Products": int(np.sum(market_structure == "Oligopoly")),
            "Competitive_Products": int(np.sum(market_structure == "Competitive")),
            "Product_Count": len(product_meta),
            "New_Products_This_Month": int(new_products_this_month),
            "Retired_Products_This_Month": 0,
            "Labor_Force": labor_macro["Labor_Force"],
            "Employment": labor_macro["Employment"],
            "Unemployment": labor_macro["Unemployment"],
            "Employment_Rate": labor_macro["Employment_Rate"],
            "Unemployment_Rate": labor_macro["Unemployment_Rate"],
            "Average_Wage": labor_macro["Average_Wage"],
            "Wage_Growth_MoM": 0.0,
            "Labor_Income": labor_macro["Labor_Income"],
            "Capital_Income": labor_macro["Capital_Income"],
            "Household_Gross_Income": labor_macro["Household_Gross_Income"],
            "Household_Taxes": labor_macro["Household_Taxes"],
            "Household_Disposable_Income": labor_macro["Household_Disposable_Income"],
            "Household_Transfers": labor_macro["Transfers"],
            "Household_Unemployment_Transfers": labor_macro["Unemployment_Transfers"],
            "Household_General_Transfers": labor_macro["General_Transfers"],
            "Corporate_Tax_Revenue": corporate_tax_revenue,
            "Government_Revenue": fiscal["Government_Revenue"],
            "Government_Spending": fiscal["Government_Spending"],
            "Government_Budget_Balance": fiscal["Government_Budget_Balance"],
            "Debt_Interest": fiscal["Debt_Interest"],
            "Public_Debt_End": fiscal["Public_Debt_End"],
            "Income_Gini_Class_Average": labor_macro["Income_Gini_Class_Average"],
            "Labor_Productivity_Index": labor_macro["Labor_Productivity_Index"],
            "Real_Wage_Index": labor_macro["Real_Wage_Index"],
            "Labor_Wage_Demand_Factor": labor_macro["Labor_Wage_Demand_Factor"],
            "Labor_Constraint_Production_Factor": labor_macro["Labor_Constraint_Production_Factor"],
            "Policy_Income_Tax_Rate": policy_state.tax_rate,
            "Policy_Corporate_Tax_Rate": policy_state.corporate_profit_tax_rate,
            "Policy_Interest_Rate": policy_state.interest_rate,
            "Consumption_Effective_Rate": consumption_rate,
            "Investment_Effective_Rate": investment_rate,
            "Policy_Government_Purchase_Share": policy_state.government_consumption_share,
            "Policy_General_Transfer_Share": policy_state.general_transfer_share,
            "Policy_Government_Reserve_Share": policy_state.government_reserve_share,
            "Policy_Unemployment_Benefit_Rate": policy_state.unemployment_transfer_rate,
            "Policy_Profit_Retention_Rate": policy_state.profit_retention_rate,
        })

        meta_product = product_meta["Product"].to_numpy(object)
        meta_category = product_meta["Category"].to_numpy(object)
        meta_division = product_meta["Division"].to_numpy(object)
        meta_parent = product_meta["Parent_Product_ID"].to_numpy(object)
        meta_generation = product_meta["Generation"].to_numpy(int)
        meta_created_period = product_meta["Created_Period_Month"].to_numpy(int)

        for i, pid in enumerate(product_ids):
            product_rows.append({
                "Period_Month": t,
                "Year": year,
                "Month_in_Year": month_in_year,
                "Product_ID": pid,
                "Product": meta_product[i],
                "Category": meta_category[i],
                "Division": meta_division[i],
                "Parent_Product_ID": meta_parent[i],
                "Generation": int(meta_generation[i]),
                "Created_Period_Month": int(meta_created_period[i]),
                "Price": current_prices[i],
                "Household_Demand": household_demand[i],
                "Export_Demand": export_demand[i],
                "Export_Sales": export_sales_qty[i],
                "Export_Sales_Value": export_sales_value[i],
                "Import_Quantity": import_qty[i],
                "Import_Border_Value": import_border_value[i],
                "Import_Tariff_Value": import_tariff_value[i],
                "Import_Landed_Price": landed_prices[i] if trade_active else 0.0,
                "Import_Budget_Share": import_share[i],
                "Government_Demand": government_demand_qty[i],
                "Investment_Demand": investment_demand_qty[i],
                "Demand": demand[i],
                "Production": current_production[i],
                "Capacity": current_capacity[i],
                "Capacity_Utilization": capacity_utilization_by_product[i],
                "Capital_Stock_End": capital_stock[i],
                "Investment_Allocated": investment_by_recipient[i],
                "Inventory_Start": inventory_start[i],
                "Available_Supply": available[i],
                "Sales": sales[i],
                "Sales_Value": sales_value[i],
                "Inventory_End": inventory_end[i],
                "Unmet_Demand": unmet_qty[i],
                "Imbalance": imbalance[i],
                "Elasticity_Abs": elasticities[i],
                "Firm_Count": int(firm_counts[i]),
                "Market_Structure": market_structure[i],
                "Operating_Profit_Proxy": product_profit_proxy[i],
                "Profit_Margin_Proxy": product_margin_proxy[i],
            })

        government_rows.append({
            "Period_Month": t, "Year": year, "Month_in_Year": month_in_year,
            **fiscal,
            "Government_Purchase_Budget": current_government_purchase_budget,
            "Planned_Government_Purchases": planned_government_purchases,
            "Unmet_Government_Demand_Value": unmet_government_value,
        })

        next_purchase_budget, next_transfer_budget = next_government_budgets(
            gross_tax_revenue=fiscal["Government_Revenue"],
            current_purchase_budget=current_government_purchase_budget,
            government_consumption_share=government_consumption_share,
            general_transfer_share=general_transfer_share,
            max_government_demand_growth=max_government_demand_growth,
        )

        # Calibrated nominal-price dynamics. Firms are much more willing to raise
        # prices in shortages than to cut them in surpluses, and expectations remain
        # partially anchored to the long-run inflation target. Sustained deflation is
        # therefore possible, but it requires a sufficiently deep/long excess-supply gap.
        recent_inflation = inflation_12m if np.isfinite(inflation_12m) else annual_inflation
        expected_annual_inflation = (
            inflation_expectation_anchor_weight * annual_inflation
            + (1.0 - inflation_expectation_anchor_weight) * recent_inflation
        )
        background = expected_annual_inflation / 12.0
        noise = rng.normal(0.0, price_noise, len(current_prices))
        noise -= np.median(noise)
        market_price_pressure = np.where(
            imbalance >= 0.0,
            price_adjustment_speed_up * imbalance,
            price_adjustment_speed_down * np.minimum(imbalance + price_cut_imbalance_threshold, 0.0),
        )
        price_change = background + market_price_pressure + noise
        price_change = np.clip(
            price_change,
            -max_monthly_price_decrease,
            max_monthly_price_increase,
        )
        monthly_rows[-1]["Median_Product_Price_Change"] = float(np.median(price_change))
        next_prices = np.maximum(0.01, current_prices * (1.0 + price_change))

        next_wage, wage_change = next_average_wage(
            current_paid_wage=max(labor_macro["Average_Wage"], 0.01),
            labor_force=labor_macro["Labor_Force"],
            desired_employment_pre_constraint=labor_macro["Desired_Employment_Pre_Constraint"],
            target_unemployment_rate=labor_calibration["target_unemployment_rate"],
            inflation_mom=inflation_mom,
            wage_adjustment_speed=wage_adjustment_speed,
            wage_inflation_pass_through=wage_inflation_pass_through,
            wage_productivity_pass_through=wage_productivity_pass_through,
            annual_labor_productivity_growth=annual_labor_productivity_growth,
            max_monthly_wage_change=max_monthly_wage_change,
        )
        monthly_rows[-1]["Wage_Growth_MoM"] = wage_change

        # Recalculate response speed from the current endogenous market structure.
        market_speed = np.array([
            1.00 if m == "Competitive" else 0.75 if m == "Oligopoly" else 0.50
            for m in market_structure
        ])
        desired_ratio = np.divide(demand, np.maximum(current_production, 1e-9)) - 1.0
        production_speed = np.where(
            desired_ratio >= 0.0,
            production_adjustment_speed_up,
            production_adjustment_speed_down,
        )
        prod_change = production_speed * market_speed * desired_ratio
        prod_change = np.clip(
            prod_change,
            -max_monthly_production_decrease,
            max_monthly_production_increase,
        )
        next_production = np.maximum(0.0, current_production * (1.0 + prod_change))
        next_production = np.minimum(next_production, next_capacity)

        # Inventory calibration. Service-like output cannot be stored; physical
        # goods carry only part of unsold stock into the next month because of
        # spoilage, markdown clearance, obsolescence and write-offs. This is an
        # in-memory simulation rule and never modifies Product_List.xlsx.
        nonstorable_units = {
            "Hour", "Month", "Visit", "Ticket", "Year", "Trip", "Night",
            "Meal", "Download", "Day", "Course", "Credit", "Per Person",
            "Procedure", "Semester", "Test", "Top-up", "Total", "One-way",
            "4-hour", "8-week", "Per $100", "kWh", "Therm"
        }
        units_now = product_meta["Unit"].astype(str).to_numpy()
        inventory_carry = np.where(
            np.isin(units_now, list(nonstorable_units)),
            0.0,
            goods_inventory_carryover_rate,
        )
        inventory_writeoff_qty = inventory_end * (1.0 - inventory_carry)
        inventory_for_next = inventory_end * inventory_carry
        monthly_rows[-1]["Inventory_Writeoff_Value"] = float(np.sum(inventory_writeoff_qty * current_prices))

        # Product lifecycle: original Excel seed goods are permanent. Only variants
        # created inside the simulation can retire after sustained negligible demand.
        total_sales_for_share = max(float(sales_value.sum()), 1e-9)
        low_share = sales_value / total_sales_for_share <= product_retirement_market_share_threshold
        product_low_demand_streak = np.where(low_share, product_low_demand_streak + 1, 0)
        retired_this_month = 0
        if product_retirement_enabled:
            keep_mask, retirement_events = retirement_candidates(
                product_meta, sales_value, product_low_demand_streak,
                period_month=t,
                min_age_months=product_retirement_min_age_months,
                required_low_demand_months=product_retirement_low_demand_months,
                market_share_threshold=product_retirement_market_share_threshold,
                max_retirements_per_month=max_product_retirements_per_month,
            )
            retired_this_month = int((~keep_mask).sum())
            if retired_this_month:
                retirement_events["Year"] = year
                retirement_events["Month_in_Year"] = month_in_year
                product_event_rows.extend(retirement_events.to_dict("records"))
                monthly_rows[-1]["Retired_Products_This_Month"] = retired_this_month
                product_meta = product_meta.loc[keep_mask].reset_index(drop=True)
                baseline_qty = baseline_qty[:, keep_mask]
                next_prices = next_prices[keep_mask]
                demand_ref_prices = demand_ref_prices[keep_mask]
                real_base_prices = real_base_prices[keep_mask]
                cpi_ref_prices = cpi_ref_prices[keep_mask]
                cpi_weights = cpi_weights[keep_mask]
                if cpi_weights.sum() > 0:
                    cpi_weights = cpi_weights / cpi_weights.sum()
                next_production = next_production[keep_mask]
                inventory_end = inventory_end[keep_mask]
                inventory_for_next = inventory_for_next[keep_mask]
                elasticities = elasticities[keep_mask]
                firm_counts = firm_counts[keep_mask]
                market_structure = market_structure[keep_mask]
                capital_stock = capital_stock[keep_mask]
                next_capacity = next_capacity[keep_mask]
                imbalance = imbalance[keep_mask]
                product_margin_proxy = product_margin_proxy[keep_mask]
                product_low_demand_streak = product_low_demand_streak[keep_mask]

        inventory = inventory_for_next
        current_prices = next_prices
        current_production = next_production
        current_capacity = next_capacity
        prior_imbalance = imbalance.copy()
        prior_margin = product_margin_proxy.copy()
        current_average_wage = next_wage
        current_government_purchase_budget = next_purchase_budget
        current_general_transfer_budget = next_transfer_budget
        cpi_history.append(cpi)
        gdp_deflator_history.append(gdp_deflator)
        prev_nominal_gdp = nominal_gdp
        prev_real_gdp = real_gdp

        if month_in_year == 12:
            this_year_flow = float(sum(
                r["Real_GDP_Monthly_Base_Prices"]
                for r in monthly_rows
                if r["Year"] == year
            ))
            annual_real_flows[year] = this_year_flow
            prior_flow = (
                base_gdp_monthly * 12.0
                if year == 1
                else annual_real_flows[year - 1]
            )
            prior_year_real_growth = this_year_flow / prior_flow - 1.0

    monthly = pd.DataFrame(monthly_rows)
    product_monthly = pd.DataFrame(product_rows)
    company_events_df = pd.DataFrame(company_events)
    market_events_df = pd.DataFrame(market_event_rows)
    product_events_df = pd.DataFrame(product_event_rows)
    household_income_monthly = pd.DataFrame(household_income_rows)
    government_monthly = pd.DataFrame(government_rows)
    policy_history = pd.DataFrame(policy_history_rows)

    products_final = product_meta.copy()
    products_final["Current_Price"] = current_prices
    products_final["Demand_Reference_Price"] = demand_ref_prices
    products_final["Real_Base_Price"] = real_base_prices
    products_final["Current_Production"] = current_production
    products_final["Current_Capacity"] = current_capacity
    products_final["Capital_Stock_End"] = capital_stock
    products_final["Capacity_Utilization_End"] = np.divide(
        current_production, np.maximum(current_capacity, 1e-9),
        out=np.zeros_like(current_production), where=current_capacity > 0
    )
    products_final["Inventory_End"] = inventory
    products_final["Elasticity_Abs"] = elasticities
    products_final["Number_of_Firms"] = firm_counts
    products_final["Market_Structure"] = market_structure
    products_final["CPI_Weight"] = cpi_weights

    yearly_rows = []
    for year in range(1, years + 1):
        y = monthly[monthly["Year"] == year]
        nominal_flow = float(y["Nominal_GDP_Monthly"].sum())
        real_flow = float(y["Real_GDP_Monthly_Base_Prices"].sum())
        prev_nominal_flow = (
            base_gdp_monthly * 12.0
            if year == 1
            else float(monthly[monthly["Year"] == year - 1]["Nominal_GDP_Monthly"].sum())
        )
        prev_real_flow = (
            base_gdp_monthly * 12.0
            if year == 1
            else float(monthly[monthly["Year"] == year - 1]["Real_GDP_Monthly_Base_Prices"].sum())
        )
        end = y.iloc[-1]
        start_cpi = (
            100.0
            if year == 1
            else float(monthly[(monthly["Year"] == year - 1) & (monthly["Month_in_Year"] == 12)].iloc[-1]["CPI_Index"])
        )
        yearly_rows.append({
            "Year": year,
            "Nominal_GDP": nominal_flow,
            **{col: float(y[col].sum()) for col in TRADE_FLOW_COLUMNS},
            "Exchange_Rate_End": float(end["Exchange_Rate_End"]),
            "Exchange_Rate_Change_YoY": float(end["Exchange_Rate_End"] / y.iloc[0]["Exchange_Rate_Begin"] - 1.0),
            "Import_Price_Index_End": float(end["Import_Price_Index"]),
            "Export_Price_Index_End": float(end["Export_Price_Index"]),
            "Foreign_Price_Index_End": float(end["Foreign_Price_Index"]),
            "Trade_Balance_to_GDP": float(y["Net_Exports"].sum() / max(nominal_flow, 1e-9)),
            "Trade_Openness": float((y["Exports"].sum() + y["Imports"].sum()) / max(nominal_flow, 1e-9)),
            "Import_Consumption_Share": float(y["Imported_Consumption"].sum() / max(y["Realized_Consumption_Sales"].sum(), 1e-9)),
            "Domestic_Output_Value": float(y["Domestic_Output_Value"].sum()),
            "Domestic_Output_Real": float(y["Domestic_Output_Real"].sum()),
            "Government_Purchases_Real": float(y["Government_Purchases_Real"].sum()),
            "Private_Investment_Real": float(y["Private_Investment_Real"].sum()),
            "Inventory_Investment_Real": float(y["Inventory_Investment_Real"].sum()),
            "Inventory_Investment_Nominal": float(y["Inventory_Investment_Nominal"].sum()),
            "Money_Supply_End": float(end["Money_Supply_End"]),
            "Average_Money_Supply": float(y["Average_Money_Supply"].mean()),
            "Net_Money_Issuance": float(y["Net_Money_Issuance"].sum()),
            "Money_Growth_YoY": float(end["Money_Supply_End"] / y.iloc[0]["Money_Supply_Begin"] - 1),
            "GDP_Velocity": nominal_flow / float(y["Average_Money_Supply"].mean()),
            "Liquidity_Demand_Reduction": float(y["Liquidity_Demand_Reduction"].sum()),
            "Liquidity_Constrained_Months": int((y["Liquidity_Demand_Scale"] < 1 - 1e-10).sum()),
            "Max_Money_Stock_Gap": float(y["Money_Stock_Accounting_Gap"].abs().max()),
            "Max_MV_PQ_Gap": float(y["MV_PQ_Accounting_Gap"].abs().max()),
            "Nominal_GDP_Growth_YoY": nominal_flow / prev_nominal_flow - 1.0,
            "Real_GDP_Base_Prices": real_flow,
            "Real_GDP_Growth_YoY": real_flow / prev_real_flow - 1.0,
            "Inflation_YoY": float(end["CPI_Index"] / start_cpi - 1.0),
            "CPI_Index_End": float(end["CPI_Index"]),
            "GDP_Deflator_Index_End": float(end["GDP_Deflator_Index"]),
            "GDP_Deflator_Inflation_12M_End": float(end["GDP_Deflator_Inflation_12M"]),
            "CPI_Deflator_Inflation_Gap_End": float(end["CPI_Deflator_Inflation_Gap"]),
            "Max_Abs_Nominal_GDP_Accounting_Gap": float(y["Nominal_GDP_Accounting_Gap"].abs().max()),
            "Max_Abs_Real_GDP_Accounting_Gap": float(y["Real_GDP_Accounting_Gap"].abs().max()),
            "Household_Count_End": int(end["Household_Count"]),
            "Company_Count_End": int(end["Company_Count"]),
            "Planned_Consumption": float(y["Planned_Consumption"].sum()),
            "Realized_Consumption_Sales": float(y["Realized_Consumption_Sales"].sum()),
            "Household_Savings": float(y["Household_Savings"].sum()),
            "Household_Savings_Rate_End": float(end["Household_Savings_Rate"]),
            "Accumulated_Household_Savings_End": float(end["Accumulated_Household_Savings"]),
            "Retained_Business_Income": float(y["Retained_Business_Income"].sum()),
            "Desired_Investment": float(y["Desired_Investment"].sum()),
            "Planned_Investment": float(y["Planned_Investment"].sum()),
            "Realized_Investment": float(y["Realized_Investment"].sum()),
            "Investment_Funding_Pool_End": float(end["Investment_Funding_Pool_End"]),
            "Capital_Stock_End": float(end["Capital_Stock_End"]),
            "Capital_Depreciation": float(y["Capital_Depreciation"].sum()),
            "Capacity_Utilization_End": float(end["Capacity_Utilization"]),
            "Unmet_Investment_Demand_Value": float(y["Unmet_Investment_Demand_Value"].sum()),
            "Unmet_Demand_Value": float(y["Unmet_Demand_Value"].sum()),
            "Average_Shortage_Product_Share": float(y["Shortage_Product_Share"].mean()),
            "Producer_Profit": float(y["Producer_Profit"].sum()),
            "Monopoly_Products_End": int(end["Monopoly_Products"]),
            "Oligopoly_Products_End": int(end["Oligopoly_Products"]),
            "Competitive_Products_End": int(end["Competitive_Products"]),
            "Product_Count_End": int(end["Product_Count"]),
            "New_Products_Created": int(y["New_Products_This_Month"].sum()),
            "Products_Retired": int(y["Retired_Products_This_Month"].sum()),
            "Labor_Force_End": float(end["Labor_Force"]),
            "Employment_End": float(end["Employment"]),
            "Unemployment_Rate_End": float(end["Unemployment_Rate"]),
            "Average_Unemployment_Rate": float(y["Unemployment_Rate"].mean()),
            "Average_Wage_End": float(end["Average_Wage"]),
            "Average_Wage_Annual": float(end["Average_Wage"] * 12.0),
            "Labor_Income": float(y["Labor_Income"].sum()),
            "Capital_Income": float(y["Capital_Income"].sum()),
            "Household_Gross_Income": float(y["Household_Gross_Income"].sum()),
            "Household_Disposable_Income": float(y["Household_Disposable_Income"].sum()),
            "Household_Tax_Revenue": float(y["Household_Taxes"].sum()),
            "Corporate_Tax_Revenue": float(y["Corporate_Tax_Revenue"].sum()),
            "Government_Revenue": float(y["Government_Revenue"].sum()),
            "Government_Purchases": float(y["Government_Purchases"].sum()),
            "Government_Transfers": float(y["Household_Transfers"].sum()),
            "Government_Spending": float(y["Government_Spending"].sum()),
            "Government_Budget_Balance": float(y["Government_Budget_Balance"].sum()),
            "Public_Debt_End": float(end["Public_Debt_End"]),
            "Debt_to_GDP_End": float(end["Public_Debt_End"] / max(nominal_flow, 1e-9)),
            "Income_Gini_End_Class_Average": float(end["Income_Gini_Class_Average"]),
            "Labor_Productivity_Index_End": float(end["Labor_Productivity_Index"]),
            "Labor_Constraint_Months": int((y["Labor_Constraint_Production_Factor"] < 0.999999).sum()),
            "Income_Tax_Rate_End": float(end["Policy_Income_Tax_Rate"]),
            "Corporate_Tax_Rate_End": float(end["Policy_Corporate_Tax_Rate"]),
            "Interest_Rate_End": float(end["Policy_Interest_Rate"]),
            "Consumption_Effective_Rate_End": float(end["Consumption_Effective_Rate"]),
            "Investment_Effective_Rate_End": float(end["Investment_Effective_Rate"]),
            "Government_Purchase_Share_End": float(end["Policy_Government_Purchase_Share"]),
            "General_Transfer_Share_End": float(end["Policy_General_Transfer_Share"]),
            "Unemployment_Benefit_Rate_End": float(end["Policy_Unemployment_Benefit_Rate"]),
            "Profit_Retention_Rate_End": float(end["Policy_Profit_Retention_Rate"]),
        })

    return (
        monthly,
        pd.DataFrame(yearly_rows),
        basket_calibration,
        company_events_df,
        market_events_df,
        product_monthly,
        products_final,
        product_events_df,
        household_income_monthly,
        government_monthly,
        policy_history,
    )
