from app.services.health import metrics, weight_projection, bp_context

def test_bmi_and_bmr():
    result=metrics({"height_cm":178,"age":21,"sex":"male","goal":"maintain","activity_level":"moderate"},74)
    assert result["bmi"] == 23.4 and result["bmr"] > 1500 and result["tdee"] > result["bmr"]
def test_projection_is_scenario():
    result=weight_projection(80,-300,30)
    assert result["scenario_only"] and result["estimated_change_kg"] < 0
def test_bp_context_is_non_diagnostic():
    result=bp_context(150,95)
    assert result["level"] == "high" and "diagnose" in result["message"]
