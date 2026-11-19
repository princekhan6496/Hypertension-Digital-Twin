from datetime import datetime, timedelta
from types import SimpleNamespace
from app.services.local_multisignal import multisignal_bp_forecast


def test_multisignal_requires_daily_manual_bp_history():
    result = multisignal_bp_forecast([], [], [], [], [], [], [])
    assert result["status"] == "insufficient_data"
    assert result["minimum_bp_days"] == 28


def test_multisignal_local_model_runs_with_35_day_fixture():
    start = datetime(2026, 1, 1, 7, 30)
    bp, weights, foods, activities, sleeps, stresses, adherence = [], [], [], [], [], [], []
    for day in range(35):
        dt = start + timedelta(days=day)
        bp.append(SimpleNamespace(measured_at=dt, systolic=132-(day//10)+(day%4), diastolic=84-(day//14)+(day%3)))
        weights.append(SimpleNamespace(measured_at=dt, weight_kg=80-day*0.02))
        foods.append(SimpleNamespace(logged_at=dt, sodium_mg=1700+(day%4)*100))
        activities.append(SimpleNamespace(logged_at=dt, minutes=25+(day%5)*5))
        sleeps.append(SimpleNamespace(logged_at=dt, hours=6.5+(day%3)*0.4))
        stresses.append(SimpleNamespace(logged_at=dt, level=4+(day%4)))
        adherence.append(SimpleNamespace(logged_at=dt, taken=(day%7 != 0)))
    result = multisignal_bp_forecast(bp, weights, foods, activities, sleeps, stresses, adherence)
    assert result["status"] == "exploratory_personalized_forecast"
    assert result["execution"] == "local_cpu_only"
    assert len(result["forecasts"]) == 3
    assert result["backtest"]["held_out_predictions"] >= 5


def test_multisignal_shap_and_interactive_scenario_are_returned():
    start = datetime(2026, 1, 1, 7, 30)
    bp, weights, foods, activities, sleeps, stresses, adherence = [], [], [], [], [], [], []
    for day in range(40):
        dt = start + timedelta(days=day)
        bp.append(SimpleNamespace(measured_at=dt, systolic=132-(day//10)+(day%4), diastolic=84-(day//14)+(day%3)))
        weights.append(SimpleNamespace(measured_at=dt, weight_kg=80-day*0.02))
        foods.append(SimpleNamespace(logged_at=dt, sodium_mg=1700+(day%4)*100))
        activities.append(SimpleNamespace(logged_at=dt, minutes=25+(day%5)*5))
        sleeps.append(SimpleNamespace(logged_at=dt, hours=6.5+(day%3)*0.4))
        stresses.append(SimpleNamespace(logged_at=dt, level=4+(day%4)))
        adherence.append(SimpleNamespace(logged_at=dt, taken=(day%7 != 0)))
    result=multisignal_bp_forecast(bp,weights,foods,activities,sleeps,stresses,adherence,scenario_changes={"sodium_mg":1200,"sleep_hours":8})
    assert result["interactive_scenario"]["changed_inputs"]["sodium_mg"]["scenario"] == 1200
    assert "baseline" in result["interactive_scenario"] and "scenario" in result["interactive_scenario"]
    assert result["explainability"]["is_shap"] is True


def test_windkessel_forward_model():
    from app.services.windkessel import simulate_windkessel
    result=simulate_windkessel(1.0,1.5,70,72)
    assert result["status"] == "theoretical_simulation"
    assert result["outputs"]["time_constant_seconds"] == 1.5
    assert result["outputs"]["cardiac_output_l_min"] == 5.04
