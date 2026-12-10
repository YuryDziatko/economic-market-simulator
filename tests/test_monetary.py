import numpy as np
import pytest
from econ_sim import SimulationConfig, run_simulation
from econ_sim.monetary import initial_money, advance_money, liquidity_scale
from fastapi.testclient import TestClient
from app.main import app


def config(**overrides):
    return SimulationConfig.from_excel('data/Simulation_Settings.xlsx').with_overrides(**{
        'simulation_years': 1, 'product_innovation_chance': 0., 'interest_rate': .03, **overrides})


def test_money_rule_and_validation():
    opening = initial_money(20e6, 1.5)
    assert opening == 160e6
    for _ in range(12):
        p = advance_money(opening, .04, 2.25, .03, .03, 2.)
        opening = p.closing
    assert opening == pytest.approx(166.4e6)
    assert advance_money(opening, 0., 2.25, .08, .03, 2.).turnover_limit < advance_money(opening, 0., 2.25, .03, .03, 2.).turnover_limit
    assert liquidity_scale(100., 50., 'accounting') == 1
    assert liquidity_scale(100., 50., 'liquidity') == .5
    for overrides in ({'money_mode':'bogus'}, {'annual_money_growth':-1}, {'initial_money_velocity':0}, {'money_velocity_ceiling':0}, {'money_rate_sensitivity':float('nan')}):
        with pytest.raises(ValueError): config(**overrides)


def test_stock_and_gdp_identity_and_accounting_mode_neutrality():
    a = run_simulation(config(annual_money_growth=.04))
    b = run_simulation(config(annual_money_growth=-.2))
    m = a.monthly_macro
    assert np.allclose(m.Money_Supply_End.iloc[:-1], m.Money_Supply_Begin.iloc[1:])
    assert np.allclose(m.Money_Supply_End, m.Money_Supply_Begin + m.Net_Money_Issuance)
    assert m.Money_Supply_End.iloc[-1] / m.Money_Supply_End.iloc[0] == pytest.approx(1.04)
    assert np.allclose(m.Average_Money_Supply*m.GDP_Velocity_Annualized,12*m.Nominal_GDP_Monthly)
    assert m.MV_PQ_Accounting_Gap.abs().max() < .001
    assert np.allclose(a.yearly_summary.Average_Money_Supply*a.yearly_summary.GDP_Velocity, a.yearly_summary.Nominal_GDP)
    assert (m.Liquidity_Demand_Scale == 1).all()
    for col in ['Nominal_GDP_Monthly','CPI_Index','Unemployment_Rate','Realized_Investment']:
        assert np.array_equal(m[col], b.monthly_macro[col])


def test_tight_money_reduces_purchases_without_breaking_gdp_or_investment_pool():
    a = run_simulation(config(money_mode='liquidity', money_velocity_ceiling=.75, annual_money_growth=-.1))
    b = run_simulation(config(money_mode='liquidity', money_velocity_ceiling=.75, annual_money_growth=.15))
    m = a.monthly_macro.iloc[1:]
    assert (m.Liquidity_Demand_Scale < 1).any()
    sales = m.Realized_Consumption_Sales+m.Government_Purchases+m.Realized_Investment
    assert (sales <= m.Liquidity_Spending_Limit+1e-5).all()
    assert m.Nominal_GDP_Accounting_Gap.abs().max() < .01
    assert np.allclose(m.Investment_Funding_Pool_End, a.monthly_macro.Investment_Funding_Pool_End.shift().iloc[1:]+m.New_Investment_Funds-m.Realized_Investment)
    assert a.yearly_summary.Realized_Consumption_Sales.iloc[-1] < b.yearly_summary.Realized_Consumption_Sales.iloc[-1]
    assert a.yearly_summary.Money_Supply_End.iloc[-1] < b.yearly_summary.Money_Supply_End.iloc[-1]


def test_api_monetary_fields_and_reports():
    client = TestClient(app)
    assert client.get('/api/config').json()['defaults']['money_mode']=='accounting'
    request={'overrides':{'simulation_years':1,'product_innovation_chance':0,'money_mode':'liquidity','annual_money_growth':.05},'include_monthly':True}
    r=client.post('/api/simulate',json=request)
    assert r.status_code==200, r.text
    assert r.json()['summary']['money_growth']==pytest.approx(.05)
    assert 'Money_Supply_End' in r.json()['monthly'][-1]
    assert 'moneyVelocityChart' in client.get('/').text
    assert client.post('/api/simulate',json={'overrides':{'annual_money_growth':-2}}).status_code==422
    from app.reports import simulation_csv_zip_bytes, simulation_xlsx_bytes
    from zipfile import ZipFile
    from io import BytesIO
    import pandas as pd
    result=run_simulation(config())
    with ZipFile(BytesIO(simulation_csv_zip_bytes(result))) as archive:
        assert 'Money_Supply_End' in archive.read('monthly_macro.csv').decode().splitlines()[0]
    xlsx=pd.read_excel(BytesIO(simulation_xlsx_bytes(result)),sheet_name='monthly_macro')
    assert 'GDP_Velocity_Annualized' in xlsx.columns
