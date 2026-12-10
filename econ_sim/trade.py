"""Phase 6: stylized aggregate foreign buyer and supplier.

Exchange rate E is domestic currency per foreign currency unit. The seed price
of each product is also its foreign-currency reference price at E=1. Imported
household substitutes are fulfilled at the landed price; exports compete with
local buyers for actual domestic output and inventory. No foreign agents are
counted in the domestic population, firms, or labor force.
"""
from __future__ import annotations

from math import exp, log
import numpy as np
import pandas as pd

from .config import SimulationConfig


# Category-level weights are assumptions, not empirical trade statistics.
# The workbook exposes all seed categories so these can be overridden without
# editing the original product database. Zero means no trade in that category.
TRADE_COLUMNS = ['Division', 'Category', 'Import Weight', 'Export Weight']


def default_trade_weights(products: pd.DataFrame) -> pd.DataFrame:
    categories = products[['Division', 'Category']].drop_duplicates().sort_values(['Division', 'Category'])
    rows = []
    for division, category in categories.itertuples(index=False, name=None):
        d, c = str(division).zfill(2), str(category).lower()
        w = 0.0
        if d == '01' and 'service' not in c:
            w = .8
        elif d in {'02', '03'}:
            w = .9
        elif d == '04' and c in {'maintenance materials', 'liquefied hydrocarbons', 'liquid fuels', 'solid fuels', 'other solid fuels'}:
            w = .7
        elif d == '05' and 'service' not in c:
            w = .85
        elif d == '06' and 'service' not in c:
            w = .75
        elif d == '07' and c in {'motor cars', 'used motor cars', 'motorcycles', 'bicycles', 'spare parts', 'tyres', 'fuels'}:
            w = .9 if c != 'used motor cars' else .5
        elif d == '08' and ('equipment' in c or c == 'printers/accessories'):
            w = .9
        elif d == '08' and c in {'content delivery services', 'streaming services', 'standard software', 'other software/cloud'}:
            w = .65
        elif d == '09' and c in {'av equipment', 'photo equipment', 'major durables', 'games and hobbies', 'sports equipment', 'camping equipment', 'books', 'stationery'}:
            w = .8
        rows.append([d, category, w, w])
    return pd.DataFrame(rows, columns=TRADE_COLUMNS)


def validate_trade_weights(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame[TRADE_COLUMNS].dropna(subset=['Division', 'Category']).copy()
    frame['Division'] = frame['Division'].astype(str).str.replace(r'\.0$', '', regex=True).str.zfill(2)
    frame['Category'] = frame['Category'].astype(str).str.strip()
    if frame.duplicated(['Division', 'Category']).any():
        raise ValueError('Trade_Settings must have unique Division/Category pairs')
    for col in TRADE_COLUMNS[2:]:
        frame[col] = pd.to_numeric(frame[col], errors='raise')
        if not np.isfinite(frame[col]).all() or not frame[col].between(0, 1).all():
            raise ValueError(f'Trade_Settings {col} must be between 0 and 1')
    return frame


def product_trade_weights(products: pd.DataFrame, settings: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    # Variants inherit the parent's category/division, so they automatically
    # inherit its tradability. No persistent arrays need to grow or shrink.
    keys = pd.MultiIndex.from_frame(products[['Division', 'Category']])
    lookup = settings.set_index(['Division', 'Category']).reindex(keys).fillna(0.0)
    return lookup['Import Weight'].to_numpy(float), lookup['Export Weight'].to_numpy(float)


def foreign_price_index(config: SimulationConfig, period_month: int) -> float:
    return (1.0 + config.foreign_annual_inflation) ** (period_month / 12.0)


def next_exchange_rate(config: SimulationConfig, opening: float, *, prior_trade_balance_share: float,
                       domestic_interest_rate: float, domestic_inflation: float,
                       domestic_price_index: float, foreign_price_level: float) -> float:
    """Lagged behavioral FX rule, not a full balance-of-payments market.

    Surpluses and higher domestic rates imply appreciation (lower E), while
    inflation differentials imply depreciation. A relative-PPP anchor and
    per-month move limit prevent implausibly abrupt adjustments. The fixed
    regime assumes the peg is maintained without modeling reserve transactions.
    """
    if config.trade_mode != 'floating':
        return config.initial_exchange_rate
    anchor = config.initial_exchange_rate * max(domestic_price_index, 1e-9) / max(foreign_price_level, 1e-9)
    annual_log_pressure = (
        -config.fx_trade_sensitivity * float(np.clip(prior_trade_balance_share, -1, 1))
        -config.fx_interest_sensitivity * (domestic_interest_rate - config.foreign_interest_rate)
        +config.fx_inflation_sensitivity * (domestic_inflation - config.foreign_annual_inflation)
        +config.fx_ppp_reversion_speed * log(anchor / opening)
    )
    # Limit actual monthly proportional change; use log1p for asymmetric logs.
    cap = config.fx_max_monthly_change
    move = float(np.clip(annual_log_pressure / 12.0, np.log1p(-cap), np.log1p(cap)))
    return float(np.clip(opening * exp(move), .1 * config.initial_exchange_rate, 10 * config.initial_exchange_rate))


def import_spending_share(config: SimulationConfig, weight: np.ndarray,
                          domestic_prices: np.ndarray, landed_prices: np.ndarray) -> np.ndarray:
    """Smooth expenditure substitution via relative-price odds.

    At parity, a fully tradable category's import budget share is import_base_share.
    Weight reduces that share. Zero weight or zero base share disables imports.
    """
    if config.trade_mode == 'closed':
        return np.zeros_like(domestic_prices, dtype=float)
    base = np.clip(config.import_base_share * weight, 0, .95)
    relative_cost = np.maximum(landed_prices / np.maximum(domestic_prices, 1e-9), 1e-6)
    odds = base / (1.0 - base) * np.power(relative_cost, -config.import_price_elasticity)
    return odds / (1.0 + odds)


def export_quantity(config: SimulationConfig, weight: np.ndarray, baseline_qty: np.ndarray,
                    base_prices: np.ndarray, domestic_prices: np.ndarray, foreign_border_prices: np.ndarray,
                    seed_monthly_gdp: float, period_month: int) -> np.ndarray:
    """Foreign real demand scales with income and relative export competitiveness."""
    if config.trade_mode == 'closed' or config.export_target_share == 0:
        return np.zeros_like(domestic_prices, dtype=float)
    values = np.maximum(baseline_qty.sum(axis=0), 0.0) * base_prices * weight
    if values.sum() <= 0:
        return np.zeros_like(domestic_prices, dtype=float)
    reference_qty = seed_monthly_gdp * config.export_target_share * values / values.sum() / np.maximum(base_prices, 1e-9)
    # Domestic price divided by E * foreign price is the foreign buyer's relative price.
    competitiveness = np.maximum(domestic_prices / np.maximum(foreign_border_prices, 1e-9), 1e-6)
    response = np.clip(np.power(competitiveness, -config.export_price_elasticity), .05, 20.)
    foreign_income = (1 + config.foreign_annual_growth) ** (period_month / 12.)
    return reference_qty * foreign_income * response


TRADE_FLOW_COLUMNS = (
    'Exports', 'Imports', 'Net_Exports', 'Import_Tariff_Revenue', 'Imported_Consumption',
    'Domestic_Consumption', 'Exports_Real', 'Imports_Real', 'Import_Tariff_Revenue_Real',
    'Imported_Consumption_Real', 'Domestic_Consumption_Real', 'Planned_Exports',
    'Unmet_Export_Demand_Value',
)


def trade_initial_metrics(config: SimulationConfig, seed_gdp: float) -> dict:
    return {
        **dict.fromkeys(TRADE_FLOW_COLUMNS, 0.0),
        'Domestic_Consumption': seed_gdp, 'Domestic_Consumption_Real': seed_gdp,
        'Exchange_Rate_Begin': config.initial_exchange_rate,
        'Exchange_Rate_End': config.initial_exchange_rate,
        'Exchange_Rate_Change_MoM': 0., 'Foreign_Price_Index': 100.,
        'Import_Price_Index': 100., 'Export_Price_Index': 100.,
        'Trade_Balance_to_GDP': 0., 'Trade_Openness': 0., 'Import_Consumption_Share': 0.,
        'Domestic_Output_Value': seed_gdp, 'Domestic_Output_Real': seed_gdp,
        'Government_Purchases_Real': 0., 'Private_Investment_Real': 0., 'Inventory_Investment_Real': 0.,
    }
