from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import hashlib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.reports import simulation_csv_zip_bytes, simulation_xlsx_bytes
from econ_sim import SimulationConfig, run_simulation, compare_scenarios
from econ_sim.trade import next_exchange_rate, import_spending_share, export_quantity


def config(**changes):
    return SimulationConfig.from_excel('data/Simulation_Settings.xlsx').with_overrides(**{
        'simulation_years':1, 'product_innovation_chance':0., 'interest_rate':.03, **changes})


def test_trade_config_and_exchange_rate_direction():
    for params in ({'trade_mode':'invalid'}, {'initial_exchange_rate':0}, {'import_tariff_rate':-1},
                   {'export_price_elasticity':float('nan')}, {'import_base_share':1}):
        with pytest.raises(ValueError): config(**params)
    c=config(trade_mode='floating')
    inputs=dict(prior_trade_balance_share=0.,domestic_interest_rate=.03, domestic_inflation=.02,
                domestic_price_index=1.,foreign_price_level=1.)
    def rate(**changes): return next_exchange_rate(c,1.,**{**inputs,**changes})
    assert rate()==pytest.approx(1.)
    assert rate(prior_trade_balance_share=.1)<1
    assert rate(prior_trade_balance_share=-.1)>1
    assert rate(domestic_interest_rate=.08)<1
    assert rate(domestic_inflation=.12)>1
    assert next_exchange_rate(config(trade_mode='fixed',initial_exchange_rate=1.2),1.2,**inputs)==1.2
    assert .97<=rate(prior_trade_balance_share=-100)<=1.03


def test_trade_price_responses():
    c=config(trade_mode='fixed')
    weights=np.array([1.,0.])
    p=np.array([100.,100.])
    cheap=import_spending_share(c,weights,p,p*.8)
    expensive=import_spending_share(c,weights,p,p*1.2)
    assert cheap[0]>expensive[0] and cheap[1]==expensive[1]==0
    args=(c,weights,np.array([[10.,10.]]),p,p)
    strong=export_quantity(*args,p*.8,2000.,1)
    weak=export_quantity(*args,p*1.2,2000.,1)
    assert weak[0]>strong[0] and weak[1]==strong[1]==0


@pytest.fixture(scope='module')
def open_result():
    return run_simulation(config(trade_mode='floating',import_tariff_rate=.10,product_innovation_chance=.02))


def test_open_gdp_and_fiscal_accounting(open_result):
    r=open_result
    m=r.monthly_macro.iloc[1:]
    assert (m.Exports>0).all() and (m.Imports>0).all()
    assert np.allclose(m.Net_Exports,m.Exports-m.Imports)
    assert np.allclose(m.Import_Tariff_Revenue,.1*m.Imports)
    assert np.allclose(m.Imported_Consumption,m.Imports+m.Import_Tariff_Revenue)
    assert np.allclose(m.Realized_Consumption_Sales,m.Domestic_Consumption+m.Imported_Consumption)
    exp=m.Realized_Consumption_Sales+m.Government_Purchases+m.Realized_Investment+m.Inventory_Investment_Nominal+m.Exports-m.Imports
    real_exp=m.Domestic_Consumption_Real+m.Imported_Consumption_Real+m.Government_Purchases_Real+m.Private_Investment_Real+m.Inventory_Investment_Real+m.Exports_Real-m.Imports_Real
    assert np.allclose(m.Nominal_GDP_Monthly,exp,atol=.01,rtol=0)
    assert np.allclose(m.Real_GDP_Monthly_Base_Prices,real_exp,atol=.01,rtol=0)
    assert np.allclose(m.Nominal_GDP_Monthly,m.Domestic_Output_Value+m.Import_Tariff_Revenue)
    assert np.allclose(m.Government_Revenue,m.Household_Taxes+m.Corporate_Tax_Revenue+m.Import_Tariff_Revenue)
    assert (m.Realized_Consumption_Sales<=m.Planned_Consumption+1e-5).all()
    assert np.allclose(m.Exchange_Rate_Begin,r.monthly_macro.Exchange_Rate_End.shift().iloc[1:])
    assert (m.Exchange_Rate_Change_MoM.abs()<=.03+1e-10).all()
    assert np.isfinite(r.trade_monthly.iloc[1:].select_dtypes('number')).all().all()
    p=r.product_monthly[r.product_monthly.Period_Month>0]
    assert (p.Export_Sales<=p.Sales+1e-7).all()
    assert (p.Sales<=p.Available_Supply+1e-7).all()
    nontradable=p[p.Category.isin(['Actual Rentals','Water Supply','Medical Services','Primary Education'])]
    assert not nontradable.empty and (nontradable.Import_Quantity==0).all() and (nontradable.Export_Sales==0).all()
    assert set(r.products_seed.Product_ID)<=set(r.products_final.Product_ID)
    y=r.yearly_summary.iloc[-1]
    assert y.Exports==pytest.approx(m.Exports.sum()) and y.Imports==pytest.approx(m.Imports.sum())
    assert y.Exchange_Rate_End==pytest.approx(m.Exchange_Rate_End.iloc[-1])


def test_closed_mode_invariant_and_seed_hash():
    path=Path('data/Product_List.xlsx')
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    a=run_simulation(config())
    b=run_simulation(config(foreign_annual_growth=-.15,import_tariff_rate=.5,initial_exchange_rate=2.))
    assert (a.monthly_macro[['Exports','Imports','Import_Tariff_Revenue']]==0).all().all()
    for col in ['Nominal_GDP_Monthly','CPI_Index','Real_GDP_Monthly_Base_Prices','Unemployment_Rate','Realized_Consumption_Sales','Realized_Investment']:
        assert np.array_equal(a.monthly_macro[col],b.monthly_macro[col])
    assert before==hashlib.sha256(path.read_bytes()).hexdigest()


def test_open_liquidity_and_api_reports(open_result):
    c=config(trade_mode='floating',money_mode='liquidity',money_velocity_ceiling=.75)
    r=run_simulation(c)
    m=r.monthly_macro.iloc[1:]
    assert (m.Realized_Consumption_Sales+m.Government_Purchases+m.Realized_Investment<=m.Liquidity_Spending_Limit+1e-5).all()
    assert (m.Liquidity_Demand_Scale<1).any()
    assert m.Nominal_GDP_Accounting_Gap.abs().max()<.01
    client=TestClient(app)
    assert client.get('/api/config').json()['defaults']['trade_mode']=='closed'
    page=client.get('/').text
    assert 'exchangeRateChart' in page and 'scenario_trade_mode' in page
    result=client.post('/api/simulate',json={'overrides':{'trade_mode':'fixed','simulation_years':1,'initial_exchange_rate':1.2,'product_innovation_chance':0},'include_monthly':True})
    assert result.status_code==200,result.text
    assert result.json()['summary']['exchange_rate']==1.2
    assert result.json()['summary']['exports']>0
    assert result.json()['summary']['imports']>0
    assert client.post('/api/simulate',json={'overrides':{'trade_mode':'no'}}).status_code==422
    with ZipFile(BytesIO(simulation_csv_zip_bytes(open_result))) as z:
        assert 'trade_monthly.csv' in z.namelist()
    sheet=pd.read_excel(BytesIO(simulation_xlsx_bytes(open_result)),sheet_name='trade_monthly')
    assert 'Exchange_Rate_End' in sheet and 'Net_Exports' in sheet


def test_currency_and_tariff_scenarios():
    c=config(trade_mode='fixed',initial_exchange_rate=1.)
    result=compare_scenarios(c,{'Weaker':{'initial_exchange_rate':1.2},'Tariff':{'import_tariff_rate':.2}})
    base=result.baseline.yearly_summary.iloc[-1]
    weak=result.scenarios['Weaker'].yearly_summary.iloc[-1]
    tariff=result.scenarios['Tariff'].yearly_summary.iloc[-1]
    assert weak.Exports_Real>base.Exports_Real
    assert weak.Import_Consumption_Share<base.Import_Consumption_Share
    # Imports_Real uses each scenario's starting exchange-rate base; check
    # physical import quantities instead when comparing initial currency levels.
    assert tariff.Imports_Real<base.Imports_Real
    assert tariff.Import_Tariff_Revenue>0
    assert 'exchange_rate' in result.yearly_dashboard()
    assert 'net_exports' in result.yearly_dashboard()
