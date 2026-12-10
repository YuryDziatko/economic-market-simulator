from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil

import numpy as np
import pandas as pd

from .companies import generate_companies, prepare_products
from .config import SimulationConfig
from .policy import PolicyAction, normalize_policy_schedule
from .agents import DeterministicPolicyAgent
from .engine import simulate
from .households import generate_households
from .io import load_products, load_settings, save_outputs
from .trade import default_trade_weights, TRADE_FLOW_COLUMNS


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"


@dataclass(slots=True)
class SimulationResult:
    """All important outputs from one run, independent of UI or file format."""

    config: SimulationConfig
    period0_gdp: float
    monthly_macro: pd.DataFrame
    yearly_summary: pd.DataFrame
    households: pd.DataFrame
    companies: pd.DataFrame
    production: pd.DataFrame
    products_seed: pd.DataFrame
    products_final: pd.DataFrame
    basket_calibration: pd.DataFrame
    company_events: pd.DataFrame
    market_events: pd.DataFrame
    product_monthly: pd.DataFrame
    product_events: pd.DataFrame
    household_income_monthly: pd.DataFrame
    government_monthly: pd.DataFrame
    policy_history: pd.DataFrame
    output_workbook: Path | None = None

    @property
    def final_year(self) -> dict:
        if self.yearly_summary.empty:
            return {}
        return self.yearly_summary.iloc[-1].to_dict()

    def summary(self) -> dict:
        """Small JSON-friendly KPI payload for a web/API response."""
        final = self.final_year
        return {
            "exchange_rate": float(final.get("Exchange_Rate_End", self.config.initial_exchange_rate)),
            "exports": float(final.get("Exports", 0.0)),
            "imports": float(final.get("Imports", 0.0)),
            "net_exports": float(final.get("Net_Exports", 0.0)),
            "trade_balance_to_gdp": float(final.get("Trade_Balance_to_GDP", 0.0)),
            "trade_openness": float(final.get("Trade_Openness", 0.0)),
            "import_tariff_revenue": float(final.get("Import_Tariff_Revenue", 0.0)),
            "import_consumption_share": float(final.get("Import_Consumption_Share", 0.0)),
            "import_price_index": float(final.get("Import_Price_Index_End", 100.0)),
            "money_supply": float(final.get("Money_Supply_End", 0.0)),
            "money_growth": float(final.get("Money_Growth_YoY", 0.0)),
            "money_velocity": float(final.get("GDP_Velocity", 0.0)),
            "net_money_issuance": float(final.get("Net_Money_Issuance", 0.0)),
            "liquidity_constrained_months": int(final.get("Liquidity_Constrained_Months", 0)),
            "period0_monthly_gdp": float(self.period0_gdp),
            "period0_annualized_gdp": float(self.period0_gdp * 12.0),
            "starting_households": int(self.config.num_households),
            "starting_companies": int(self.config.num_companies),
            "starting_products": int(len(self.products_seed)),
            "final_products": int(len(self.products_final)),
            "policy_interest_rate": float(final.get("Interest_Rate_End", self.config.interest_rate)),
            "final_year": int(final.get("Year", 0)) if final else 0,
            "nominal_gdp": float(final.get("Nominal_GDP", 0.0)) if final else 0.0,
            "real_gdp_growth": float(final.get("Real_GDP_Growth_YoY", 0.0)) if final else 0.0,
            "inflation": float(final.get("Inflation_YoY", 0.0)) if final else 0.0,
            "unemployment_rate": float(final.get("Unemployment_Rate_End", 0.0)) if final else 0.0,
            "income_gini": float(final.get("Income_Gini_End_Class_Average", 0.0)) if final else 0.0,
            "public_debt_to_gdp": float(final.get("Debt_to_GDP_End", 0.0)) if final else 0.0,
            "household_savings_rate": float(final.get("Household_Savings_Rate_End", 0.0)) if final else 0.0,
            "household_savings": float(final.get("Household_Savings", 0.0)) if final else 0.0,
            "realized_investment": float(final.get("Realized_Investment", 0.0)) if final else 0.0,
            "capital_stock": float(final.get("Capital_Stock_End", 0.0)) if final else 0.0,
            "capacity_utilization": float(final.get("Capacity_Utilization_End", 0.0)) if final else 0.0,
            "gdp_deflator_inflation": float(final.get("GDP_Deflator_Inflation_12M_End", 0.0)) if final else 0.0,
            "cpi_deflator_inflation_gap": float(final.get("CPI_Deflator_Inflation_Gap_End", 0.0)) if final else 0.0,
            "max_nominal_gdp_accounting_gap": float(final.get("Max_Abs_Nominal_GDP_Accounting_Gap", 0.0)) if final else 0.0,
            "products_retired_final_year": int(final.get("Products_Retired", 0)) if final else 0,
        }

    @property
    def monetary_monthly(self) -> pd.DataFrame:
        """Monthly money stock and aggregate-turnover diagnostics; not sector balance sheets."""
        columns = ["Period_Month", "Year", "Month_in_Year", "Nominal_GDP_Monthly",
            "Real_GDP_Monthly_Base_Prices", "GDP_Deflator_Index", "CPI_Index", "Policy_Interest_Rate",
            "Money_Supply_Begin", "Net_Money_Issuance", "Money_Supply_End", "Average_Money_Supply",
            "Money_Stock_Accounting_Gap", "GDP_Velocity_Annualized", "Sales_Turnover_Annualized",
            "MV_PQ_Accounting_Gap", "Liquidity_Spending_Limit", "Liquidity_Unconstrained_Purchases",
            "Liquidity_Demand_Scale", "Liquidity_Demand_Reduction"]
        return self.monthly_macro[columns].copy()

    @property
    def trade_monthly(self) -> pd.DataFrame:
        columns = ["Period_Month", "Year", "Month_in_Year", "Exchange_Rate_Begin", "Exchange_Rate_End",
                   "Exchange_Rate_Change_MoM", "Foreign_Price_Index", "Import_Price_Index", "Export_Price_Index",
                   *TRADE_FLOW_COLUMNS, "Trade_Balance_to_GDP", "Trade_Openness", "Import_Consumption_Share",
                   "Domestic_Output_Value", "Domestic_Output_Real", "Nominal_GDP_Monthly", "Real_GDP_Monthly_Base_Prices",
                   "Realized_Consumption_Sales", "Government_Purchases", "Realized_Investment", "Inventory_Investment_Nominal",
                   "Government_Purchases_Real", "Private_Investment_Real", "Inventory_Investment_Real",
                   "Nominal_GDP_Expenditure_Check", "Real_GDP_Expenditure_Check",
                   "Nominal_GDP_Accounting_Gap", "Real_GDP_Accounting_Gap"]
        return self.monthly_macro[columns].copy()

    def frames(self) -> dict[str, pd.DataFrame]:
        return {
            "yearly_summary": self.yearly_summary,
            "monetary_monthly": self.monetary_monthly,
            "trade_monthly": self.trade_monthly,
            "monthly_macro": self.monthly_macro,
            "households": self.households,
            "companies": self.companies,
            "products_seed": self.products_seed,
            "products_final": self.products_final,
            "product_events": self.product_events,
            "production": self.production,
            "basket_calibration": self.basket_calibration,
            "company_events": self.company_events,
            "market_events": self.market_events,
            "product_monthly": self.product_monthly,
            "household_income_monthly": self.household_income_monthly,
            "government_monthly": self.government_monthly,
            "policy_history": self.policy_history,
        }


def run_simulation(
    config: SimulationConfig,
    *,
    settings_path: str | Path | None = None,
    product_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    save: bool = False,
    policy_schedule: dict[int, PolicyAction] | None = None,
    policy_agent: DeterministicPolicyAgent | None = None,
) -> SimulationResult:
    """Run the complete economy from a typed config.

    This is the public engine API intended for PyCharm, tests, FastAPI, notebooks,
    and scenario comparison. Excel supplies structural tables by default, while
    scalar settings come exclusively from ``config``.
    """
    config.validate()
    policy_schedule = normalize_policy_schedule(policy_schedule, simulation_years=config.simulation_years)

    settings_path = Path(settings_path or (DEFAULT_DATA_DIR / "Simulation_Settings.xlsx"))
    product_path = Path(product_path or (DEFAULT_DATA_DIR / "Product_List.xlsx"))
    tables = load_settings(settings_path, validate_general=False)
    rng = np.random.default_rng(config.random_seed)

    products = load_products(product_path)
    products = prepare_products(products, tables["quantity"], tables["markets"], rng)
    period0_gdp = float(products["Revenue_P0"].sum())
    trade_settings = tables["trade_settings"]
    if trade_settings is None:
        trade_settings = default_trade_weights(products)

    households = generate_households(
        config.num_households,
        period0_gdp,
        config.target_gini,
        config.tax_rate,
        tables["classes"],
        rng,
    )
    companies, production = generate_companies(
        products,
        config.num_companies,
        tables["sizes"],
        tables["ownership"],
        rng,
    )

    company_revenue = float(companies["Revenue_P0"].sum())
    household_income = float(households["Gross_Monthly_Income"].sum())
    if not np.isclose(company_revenue, period0_gdp, atol=0.01):
        raise RuntimeError("Company revenue does not reconcile to GDP")
    if not np.isclose(household_income, period0_gdp, atol=0.01):
        raise RuntimeError("Household income does not reconcile to GDP")

    (
        monthly,
        yearly,
        basket_calibration,
        company_events,
        market_events,
        product_monthly,
        products_final,
        product_events,
        household_income_monthly,
        government_monthly,
        policy_history,
    ) = simulate(
        products=products,
        households=households,
        companies=companies,
        production=production,
        classes=tables["classes"],
        basket_preferences=tables["baskets"],
        employment_settings=tables["employment"],
        government_transfers=tables["government_transfers"],
        government_demand=tables["government_demand"],
        savings_settings=tables["savings_settings"],
        investment_demand=tables["investment_demand"],
        config=config,
        rng=rng,
        policy_schedule=policy_schedule,
        policy_agent=policy_agent,
        trade_settings=trade_settings,
    )

    result = SimulationResult(
        config=config,
        period0_gdp=period0_gdp,
        monthly_macro=monthly,
        yearly_summary=yearly,
        households=households,
        companies=companies,
        production=production,
        products_seed=products,
        products_final=products_final,
        basket_calibration=basket_calibration,
        company_events=company_events,
        market_events=market_events,
        product_monthly=product_monthly,
        product_events=product_events,
        household_income_monthly=household_income_monthly,
        government_monthly=government_monthly,
        policy_history=policy_history,
    )

    if save:
        target = Path(output_dir or (PROJECT_ROOT / "output"))
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(product_path, target / "Product_List_Seed_Copy.xlsx")
        result.output_workbook = save_outputs(target, **result.frames())

    return result
