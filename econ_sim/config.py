from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, get_type_hints

import pandas as pd


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    """Typed scalar settings for one simulation run.

    The engine receives this object instead of reading Excel or accepting dozens
    of independent keyword arguments. Excel, a web form, tests, or a future API
    can all create the same configuration object.
    """

    # Core economy
    target_gini: float = 0.30
    tax_rate: float = 0.20
    interest_rate: float = 0.00
    annual_inflation: float = 0.02
    num_households: int = 1000
    num_companies: int = 1000
    simulation_years: int = 10
    random_seed: int = 42
    monthly_price_noise_std: float = 0.0025

    # Demography / firms / equilibrium
    demographic_growth: float = 0.01
    company_growth_sensitivity: float = 1.0
    allow_company_exits: bool = False
    price_adjustment_speed: float = 0.04
    price_adjustment_speed_up: float = 0.04
    price_adjustment_speed_down: float = 0.006
    price_cut_imbalance_threshold: float = 0.04
    inflation_expectation_anchor_weight: float = 0.80
    production_adjustment_speed: float = 0.25
    production_adjustment_speed_up: float = 0.25
    production_adjustment_speed_down: float = 0.08
    max_monthly_price_change: float = 0.03
    max_monthly_price_increase: float = 0.03
    max_monthly_price_decrease: float = 0.004
    max_monthly_production_change: float = 0.15
    max_monthly_production_increase: float = 0.15
    max_monthly_production_decrease: float = 0.05
    inventory_price_pressure_weight: float = 0.25
    goods_inventory_carryover_rate: float = 0.75
    initial_inventory_months: float = 0.0

    # Intelligent entry / exit
    entry_shortage_weight: float = 0.45
    entry_demand_growth_weight: float = 0.30
    entry_margin_weight: float = 0.25
    exit_surplus_weight: float = 0.40
    exit_demand_decline_weight: float = 0.30
    exit_loss_weight: float = 0.30
    max_entries_per_product: int = 5
    max_exits_per_product: int = 3
    entry_capacity_share: float = 0.15
    exit_capacity_share: float = 1.00
    min_entry_score: float = 0.05
    min_exit_score: float = 0.15

    # Product innovation
    product_innovation_chance: float = 0.02
    innovation_demand_share: float = 0.10
    innovation_output_share: float = 0.10
    innovation_price_min_multiplier: float = 0.85
    innovation_price_max_multiplier: float = 1.15
    innovation_elasticity_noise: float = 0.05
    innovation_initial_firms: int = 1
    max_new_products_per_month: int = 3
    new_products_can_innovate: bool = False
    product_retirement_enabled: bool = True
    product_retirement_min_age_months: int = 24
    product_retirement_low_demand_months: int = 12
    product_retirement_market_share_threshold: float = 0.00002
    max_product_retirements_per_month: int = 3

    # Labor market
    labor_force_participation: float = 0.65
    initial_unemployment_rate: float = 0.04
    labor_income_share_p0: float = 0.65
    labor_output_elasticity: float = 0.10
    annual_labor_productivity_growth: float = 0.015
    wage_adjustment_speed: float = 0.01
    wage_inflation_pass_through: float = 0.50
    wage_productivity_pass_through: float = 0.75
    max_monthly_wage_change: float = 0.05
    unemployment_transfer_rate: float = 0.30
    labor_wage_demand_elasticity: float = 0.35

    # Government
    corporate_profit_tax_rate: float = 0.20
    government_consumption_share: float = 0.80
    general_transfer_share: float = 0.20
    government_reserve_share: float = 0.00
    initial_public_debt: float = 0.0
    debt_interest_rate: float = 0.03
    max_government_demand_growth: float = 0.10

    # Phase 4A: household saving, investment and productive capital
    neutral_interest_rate: float = 0.03
    savings_rate_sensitivity: float = 0.50
    annual_depreciation_rate: float = 0.05
    capital_output_ratio: float = 2.50
    initial_capacity_utilization: float = 0.85
    profit_retention_rate: float = 0.40
    investment_interest_sensitivity: float = 2.00
    capital_efficiency: float = 0.10
    max_monthly_capacity_growth: float = 0.03
    max_investment_share_of_funds: float = 0.90
    underutilization_scrap_threshold: float = 0.65
    annual_underutilization_scrap_rate: float = 0.04

    # Phase 5A (fixed preserves legacy behavior)
    central_bank_mode: str = "fixed"
    cb_inflation_response: float = 0.50
    cb_output_response: float = 0.50
    cb_max_quarterly_change: float = 0.005
    cb_consumption_lag: int = 3
    cb_investment_lag: int = 6

    # Phase 5B: aggregate money stock; accounting mode preserves Phase 5A behavior.
    money_mode: str = "accounting"
    initial_money_velocity: float = 1.5
    annual_money_growth: float = 0.04
    money_velocity_ceiling: float = 2.25
    money_rate_sensitivity: float = 2.0

    # Phase 6: aggregate foreign sector. Closed preserves Phase 5B behavior.
    trade_mode: str = "closed"
    initial_exchange_rate: float = 1.0
    foreign_annual_growth: float = 0.02
    foreign_annual_inflation: float = 0.02
    foreign_interest_rate: float = 0.03
    export_target_share: float = 0.08
    import_base_share: float = 0.25
    export_price_elasticity: float = 1.2
    import_price_elasticity: float = 1.0
    import_tariff_rate: float = 0.0
    fx_trade_sensitivity: float = 0.8
    fx_interest_sensitivity: float = 0.5
    fx_inflation_sensitivity: float = 0.4
    fx_ppp_reversion_speed: float = 0.5
    fx_max_monthly_change: float = 0.03

    @classmethod
    def from_mapping(cls, values: dict[str, Any]) -> "SimulationConfig":
        """Create a config from a dict such as General_Settings key/value pairs."""
        hints = get_type_hints(cls)
        kwargs: dict[str, Any] = {}
        for name, expected_type in hints.items():
            if name not in values or pd.isna(values[name]):
                continue
            value = values[name]
            if expected_type is bool:
                if isinstance(value, str):
                    kwargs[name] = value.strip().lower() in {"1", "true", "yes", "y", "on"}
                else:
                    kwargs[name] = bool(int(value))
            elif expected_type is int:
                kwargs[name] = int(value)
            elif expected_type is float:
                kwargs[name] = float(value)
            else:
                kwargs[name] = value
        config = cls(**kwargs)
        config.validate()
        return config

    @classmethod
    def from_excel(cls, path: str | Path) -> "SimulationConfig":
        """Load only scalar settings from the Excel control workbook."""
        df = pd.read_excel(Path(path), sheet_name="General_Settings", header=2)
        df = df.dropna(subset=["Key"])
        values = dict(zip(df["Key"].astype(str), df["Value"]))
        return cls.from_mapping(values)

    def with_overrides(self, **changes: Any) -> "SimulationConfig":
        """Return a validated copy, useful for scenarios and web-form inputs."""
        config = replace(self, **changes)
        config.validate()
        return config

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def validate(self) -> None:
        if self.trade_mode not in {"closed", "fixed", "floating"}:
            raise ValueError("trade_mode must be closed, fixed or floating")
        for name, low, high in (
            ("initial_exchange_rate", 0.1, 10),
            ("foreign_annual_growth", -.20, .30), ("foreign_annual_inflation", -.20, .50),
            ("foreign_interest_rate", 0, .20), ("export_target_share", 0, 1),
            ("import_base_share", 0, .95), ("import_tariff_rate", 0, 1),
            ("export_price_elasticity", 0, 5), ("import_price_elasticity", 0, 5),
            ("fx_trade_sensitivity", 0, 5), ("fx_interest_sensitivity", 0, 5),
            ("fx_inflation_sensitivity", 0, 5), ("fx_ppp_reversion_speed", 0, 5),
            ("fx_max_monthly_change", .001, .20),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{name} must be numeric in [{low}, {high}]")
        if self.money_mode not in {"accounting", "liquidity"}:
            raise ValueError("money_mode must be accounting or liquidity")
        for name, low, high in (("initial_money_velocity", .1, 20), ("annual_money_growth", -.5, 1), ("money_velocity_ceiling", .1, 30), ("money_rate_sensitivity", 0, 20)):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{name} must be numeric in [{low}, {high}]")
        if self.central_bank_mode not in {"fixed", "inflation_targeting", "dual_mandate"}:
            raise ValueError("Invalid central_bank_mode")
        for name in ("cb_inflation_response", "cb_output_response"):
            if not 0 <= getattr(self, name) <= 5:
                raise ValueError(f"{name} must be in [0, 5]")
        if not 0 < self.cb_max_quarterly_change <= 0.0075:
            raise ValueError("cb_max_quarterly_change must be in (0, 0.0075]")
        for name in ("cb_consumption_lag", "cb_investment_lag"):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value <= 24:
                raise ValueError(f"{name} must be an integer in [0, 24]")
        if not 0 <= self.target_gini < 1:
            raise ValueError("target_gini must be between 0 and 1")
        if self.num_households <= 0:
            raise ValueError("num_households must be positive")
        if self.num_companies <= 0:
            raise ValueError("num_companies must be positive")
        if self.simulation_years <= 0:
            raise ValueError("simulation_years must be positive")
        if self.innovation_price_min_multiplier <= 0:
            raise ValueError("innovation_price_min_multiplier must be positive")
        if self.innovation_price_max_multiplier < self.innovation_price_min_multiplier:
            raise ValueError("innovation launch price max must be >= min")
        if self.capital_output_ratio <= 0:
            raise ValueError("capital_output_ratio must be positive")
        if self.capital_efficiency < 0:
            raise ValueError("capital_efficiency cannot be negative")
        if self.savings_rate_sensitivity < 0:
            raise ValueError("savings_rate_sensitivity cannot be negative")
        if self.investment_interest_sensitivity < 0:
            raise ValueError("investment_interest_sensitivity cannot be negative")
        if self.product_retirement_min_age_months < 1:
            raise ValueError("product_retirement_min_age_months must be >= 1")
        if self.product_retirement_low_demand_months < 1:
            raise ValueError("product_retirement_low_demand_months must be >= 1")
        if not 0 <= self.inflation_expectation_anchor_weight <= 1:
            raise ValueError("inflation_expectation_anchor_weight must be between 0 and 1")
        if self.production_adjustment_speed_up < 0 or self.production_adjustment_speed_down < 0:
            raise ValueError("production adjustment speeds cannot be negative")
        if not 0 <= self.inventory_price_pressure_weight <= 1:
            raise ValueError("inventory_price_pressure_weight must be between 0 and 1")
        if not 0 <= self.goods_inventory_carryover_rate <= 1:
            raise ValueError("goods_inventory_carryover_rate must be between 0 and 1")
        if self.max_monthly_production_increase < 0 or self.max_monthly_production_decrease < 0:
            raise ValueError("monthly production movement caps cannot be negative")
        if self.price_adjustment_speed_up < 0 or self.price_adjustment_speed_down < 0:
            raise ValueError("price adjustment speeds cannot be negative")
        if self.max_monthly_price_increase < 0 or self.max_monthly_price_decrease < 0:
            raise ValueError("monthly price movement caps cannot be negative")
        if not 0 <= self.underutilization_scrap_threshold <= 1:
            raise ValueError("underutilization_scrap_threshold must be between 0 and 1")
        if not 0 <= self.annual_underutilization_scrap_rate <= 1:
            raise ValueError("annual_underutilization_scrap_rate must be between 0 and 1")
        if self.max_product_retirements_per_month < 0:
            raise ValueError("max_product_retirements_per_month cannot be negative")
        if not 0 <= self.product_retirement_market_share_threshold <= 1:
            raise ValueError("product_retirement_market_share_threshold must be between 0 and 1")

        probability_fields = {
            "tax_rate": self.tax_rate,
            "product_innovation_chance": self.product_innovation_chance,
            "innovation_demand_share": self.innovation_demand_share,
            "innovation_output_share": self.innovation_output_share,
            "labor_force_participation": self.labor_force_participation,
            "initial_unemployment_rate": self.initial_unemployment_rate,
            "labor_income_share_p0": self.labor_income_share_p0,
            "unemployment_transfer_rate": self.unemployment_transfer_rate,
            "corporate_profit_tax_rate": self.corporate_profit_tax_rate,
            "annual_depreciation_rate": self.annual_depreciation_rate,
            "initial_capacity_utilization": self.initial_capacity_utilization,
            "profit_retention_rate": self.profit_retention_rate,
            "max_monthly_capacity_growth": self.max_monthly_capacity_growth,
            "max_investment_share_of_funds": self.max_investment_share_of_funds,
        }
        for name, value in probability_fields.items():
            if not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1")

        fiscal_total = (
            self.government_consumption_share
            + self.general_transfer_share
            + self.government_reserve_share
        )
        if abs(fiscal_total - 1.0) > 1e-6:
            raise ValueError(
                "government_consumption_share + general_transfer_share + "
                f"government_reserve_share must equal 1.0; got {fiscal_total:.6f}"
            )
