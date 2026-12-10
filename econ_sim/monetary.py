"""Aggregate transaction-money stock and liquidity constraint (not a banking model).

Net issuance is exogenous and is not a fiscal transfer or loan. Money is reused
across purchases; the turnover ceiling is behavioral, not an accounting identity.
"""
from dataclasses import dataclass
from math import exp

@dataclass(frozen=True)
class MoneyPeriod:
    opening: float
    issuance: float
    closing: float
    average: float
    turnover_limit: float


def initial_money(monthly_gdp: float, initial_velocity: float) -> float:
    return 12 * monthly_gdp / initial_velocity


def advance_money(opening: float, annual_growth: float, velocity_ceiling: float,
                  effective_rate: float, neutral_rate: float, sensitivity: float) -> MoneyPeriod:
    closing = opening * (1 + annual_growth) ** (1 / 12)
    average = (opening + closing) / 2
    # Annualized transaction turnover capacity falls when rates encourage holding money.
    # This is a stylized assumption, independent of observed GDP velocity.
    adjusted_velocity = velocity_ceiling * exp(-sensitivity * (effective_rate - neutral_rate))
    return MoneyPeriod(opening, closing - opening, closing, average, average * adjusted_velocity / 12)


def liquidity_scale(planned_purchases: float, limit: float, mode: str) -> float:
    return min(1., limit / planned_purchases) if mode == 'liquidity' and planned_purchases > 0 else 1.


def monetary_metrics(period: MoneyPeriod, nominal_gdp: float, real_gdp: float,
                     planned: float, sales: float, scale: float) -> dict:
    annual_nominal = 12 * nominal_gdp
    velocity = annual_nominal / period.average
    price_level = nominal_gdp / real_gdp if real_gdp > 0 else 0.
    return {
        'Money_Supply_Begin': period.opening,
        'Net_Money_Issuance': period.issuance,
        'Money_Supply_End': period.closing,
        'Average_Money_Supply': period.average,
        'Money_Stock_Accounting_Gap': period.closing - period.opening - period.issuance,
        'GDP_Velocity_Annualized': velocity,
        'Sales_Turnover_Annualized': 12 * sales / period.average,
        'MV_PQ_Accounting_Gap': period.average * velocity - 12 * price_level * real_gdp,
        'Liquidity_Spending_Limit': period.turnover_limit,
        'Liquidity_Unconstrained_Purchases': planned,
        'Liquidity_Demand_Scale': scale,
        'Liquidity_Demand_Reduction': planned * (1 - scale),
    }
