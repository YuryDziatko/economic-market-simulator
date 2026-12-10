from pathlib import Path
import numpy as np
import pytest
from econ_sim import SimulationConfig, run_simulation, PolicyAction, get_agent
from econ_sim.central_bank import decide_rate, lagged_rate
from fastapi.testclient import TestClient
from app.main import app


def cfg(**overrides):
    return SimulationConfig.from_excel('data/Simulation_Settings.xlsx').with_overrides(**{
        'simulation_years': 1, 'product_innovation_chance': 0., 'interest_rate': .03, **overrides})


def test_rule_direction_and_bounds():
    c = cfg(central_bank_mode='inflation_targeting')
    assert decide_rate(c,.03,.06,0).new_rate == pytest.approx(.035)
    assert decide_rate(c,.03,-.01,0).new_rate == pytest.approx(.025)
    assert decide_rate(c,.2,.99,0).new_rate == .2
    assert decide_rate(c,0,-.99,0).new_rate == 0
    assert decide_rate(c,.03,.02,0).new_rate == pytest.approx(.03)
    dual = c.with_overrides(central_bank_mode='dual_mandate')
    assert decide_rate(dual,.03,.02,-.1).new_rate < .03
    assert decide_rate(c,.03,.02,-.1).new_rate == pytest.approx(.03)
    assert lagged_rate([.03,.04,.05],2) == .03
    with pytest.raises(ValueError): c.with_overrides(central_bank_mode='invalid')
    with pytest.raises(ValueError): c.with_overrides(cb_max_quarterly_change=.02)


def test_automatic_quarterly_lags_and_reproducibility():
    c = cfg(central_bank_mode='inflation_targeting', interest_rate=.10)
    result = run_simulation(c)
    m = result.monthly_macro
    h = result.policy_history
    assert list(h.Period_Month) == [4,7,10]
    assert (h.Decision_Source == 'central_bank').all()
    assert np.allclose(h.Observed_inflation, [m.loc[m.Period_Month==t-1,'Inflation_12M'].iloc[0] for t in h.Period_Month])
    assert (abs(h.After_interest_rate-h.Before_interest_rate) <= c.cb_max_quarterly_change+1e-10).all()
    rates = m.Policy_Interest_Rate.to_numpy()
    assert np.allclose(m.Consumption_Effective_Rate, rates[np.maximum(0,np.arange(len(rates))-3)])
    assert np.allclose(m.Investment_Effective_Rate, rates[np.maximum(0,np.arange(len(rates))-6)])
    assert np.isfinite(m.Real_GDP_Monthly_Base_Prices).all()
    assert np.max(np.abs(m.Nominal_GDP_Accounting_Gap)) < .01
    again = run_simulation(c)
    assert again.monthly_macro.equals(m)
    assert again.policy_history.equals(h)
    fixed = run_simulation(c.with_overrides(central_bank_mode='fixed'))
    assert fixed.policy_history.empty
    assert np.allclose(fixed.monthly_macro.Policy_Interest_Rate,.1)
    with pytest.raises(ValueError, match='owns the interest rate'):
        run_simulation(c, policy_schedule={1:PolicyAction(interest_rate=.01)})


def test_automatic_bank_with_fiscal_agent():
    result = run_simulation(cfg(central_bank_mode='dual_mandate', simulation_years=2),policy_agent=get_agent('technocratic'))
    history=result.policy_history
    assert (history.Decision_Source=='central_bank').sum()==7
    fiscal=history[history.Decision_Source=='deterministic_agent']
    assert len(fiscal)==1
    assert np.allclose(fiscal.Before_interest_rate,fiscal.After_interest_rate)


def test_api_and_dashboard():
    client=TestClient(app)
    r=client.post('/api/simulate',json={'overrides':{'central_bank_mode':'inflation_targeting','simulation_years':1,'product_innovation_chance':0,'interest_rate':.08},'include_monthly':True})
    assert r.status_code==200, r.text
    data=r.json()
    assert len(data['policy_history'])==3
    assert 'Consumption_Effective_Rate' in data['monthly'][0]
    assert 'policy_interest_rate' in data['summary']
    assert 'central_bank_mode' in client.get('/').text
