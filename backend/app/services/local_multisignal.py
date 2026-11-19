"""Local, CPU-light, patient-specific BP forecasting research baseline.

Uses scikit-learn Ridge regression; no network calls, external APIs or device access.
This is an exploratory personal trend model, NOT a clinically validated predictor.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import date, datetime, timedelta
from math import sqrt
from statistics import mean, median

FEATURES = ["prior_systolic", "prior_diastolic", "bp7_systolic", "bp7_diastolic",
            "sodium_mg", "activity_minutes", "sleep_hours", "stress_level",
            "weight_kg", "medication_adherence"]


def _day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()


def _group(rows, date_attr, value_fn):
    out = defaultdict(list)
    for row in rows:
        out[_day(getattr(row, date_attr))].append(value_fn(row))
    return out


def _daily_panel(bp_rows, weight_rows, food_rows, activity_rows, sleep_rows, stress_rows, adherence_rows):
    bp = _group(bp_rows, "measured_at", lambda x: (float(x.systolic), float(x.diastolic)))
    weights = _group(weight_rows, "measured_at", lambda x: float(x.weight_kg))
    sodium = _group(food_rows, "logged_at", lambda x: float(x.sodium_mg or 0))
    activity = _group(activity_rows, "logged_at", lambda x: float(x.minutes))
    sleep = _group(sleep_rows, "logged_at", lambda x: float(x.hours))
    stress = _group(stress_rows, "logged_at", lambda x: float(x.level))
    adherence = _group(adherence_rows, "logged_at", lambda x: 1.0 if x.taken else 0.0)
    if not bp:
        return []
    start, end = min(bp), max(bp)
    days = []
    last_bp = None
    bp_history = []
    d = start
    while d <= end:
        bp_values = bp.get(d, [])
        if bp_values:
            last_bp = (mean(x[0] for x in bp_values), mean(x[1] for x in bp_values))
            bp_history.append(last_bp)
        # Do not carry stale weight observations forward as if they were measured daily.
        w = mean(weights[d]) if weights.get(d) else None
        # Food/activity/sleep/stress/adherence are explicitly missing when not logged.
        days.append({
            "date": d,
            "systolic": last_bp[0] if last_bp else None,
            "diastolic": last_bp[1] if last_bp else None,
            "has_bp": bool(bp_values),
            "prior_systolic": bp_history[-1][0] if bp_history else None,
            "prior_diastolic": bp_history[-1][1] if bp_history else None,
            "bp7_systolic": mean(x[0] for x in bp_history[-7:]) if bp_history else None,
            "bp7_diastolic": mean(x[1] for x in bp_history[-7:]) if bp_history else None,
            "sodium_mg": sum(sodium[d]) if sodium.get(d) else None,
            "activity_minutes": sum(activity[d]) if activity.get(d) else None,
            "sleep_hours": mean(sleep[d]) if sleep.get(d) else None,
            "stress_level": mean(stress[d]) if stress.get(d) else None,
            "weight_kg": w,
            "medication_adherence": mean(adherence[d]) if adherence.get(d) else None,
        })
        d += timedelta(days=1)
    return days


def multisignal_bp_forecast(bp_rows, weight_rows, food_rows, activity_rows,
                            sleep_rows, stress_rows, adherence_rows,
                            horizons=(7, 14, 30), scenario_changes=None):
    """Fit an expanding-window local Ridge model for next-day BP averages.

    Requires >=28 distinct BP days across >=28 days. Covariates are imputed by
    a training-fold median, never from future records. Backtest is chronological.
    """
    panel = _daily_panel(bp_rows, weight_rows, food_rows, activity_rows,
                         sleep_rows, stress_rows, adherence_rows)
    observed = [x for x in panel if x["has_bp"]]
    if len(observed) < 28 or (observed[-1]["date"] - observed[0]["date"]).days < 27:
        return {"status": "insufficient_data", "model": "local_ridge_multisignal_v1",
                "bp_days": len(observed), "minimum_bp_days": 28,
                "reason": "Enter at least 28 separate days of manual BP readings before a personalized multi-signal forecast is attempted.",
                "forecasts": [], "feature_coverage": {}}
    coverage = {}
    for feature in FEATURES[4:]:
        coverage[feature] = sum(x[feature] is not None for x in panel) / max(1, len(panel))
    # Only include lifestyle variables with enough observed coverage; no zeros are invented.
    active_features = FEATURES[:4] + [f for f in FEATURES[4:] if coverage[f] >= 0.60]
    samples = []
    for i in range(len(panel) - 1):
        current, nxt = panel[i], panel[i + 1]
        if not nxt["has_bp"] or current["prior_systolic"] is None:
            continue
        samples.append((current, nxt))
    if len(samples) < 22:
        return {"status": "insufficient_data", "model": "local_ridge_multisignal_v1",
                "bp_days": len(observed), "minimum_bp_days": 28,
                "reason": "Not enough consecutive next-day BP targets are available for chronological validation.",
                "forecasts": [], "feature_coverage": coverage}
    try:
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import Ridge
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        return {"status": "dependency_missing", "model": "local_ridge_multisignal_v1",
                "reason": "Install local scikit-learn dependency from backend/requirements.txt.",
                "forecasts": [], "feature_coverage": coverage}

    def matrix(items):
        return [[item[0][f] for f in active_features] for item in items]
    def targets(items, key):
        return [item[1][key] for item in items]
    # Chronological walk-forward evaluation: each prediction sees earlier days only.
    split = max(15, int(len(samples) * 0.65))
    errors_s, errors_d = [], []
    for idx in range(split, len(samples)):
        train = samples[:idx]
        if len(train) < 15:
            continue
        model_s = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=8.0))
        model_d = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=8.0))
        model_s.fit(matrix(train), targets(train, "systolic"))
        model_d.fit(matrix(train), targets(train, "diastolic"))
        pred_s = float(model_s.predict(matrix([samples[idx]]))[0])
        pred_d = float(model_d.predict(matrix([samples[idx]]))[0])
        errors_s.append(samples[idx][1]["systolic"] - pred_s)
        errors_d.append(samples[idx][1]["diastolic"] - pred_d)
    if len(errors_s) < 5:
        return {"status": "validation_unavailable", "model": "local_ridge_multisignal_v1",
                "bp_days": len(observed), "reason": "Insufficient held-out chronological predictions to report a meaningful backtest.",
                "forecasts": [], "feature_coverage": coverage}

    final_s = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=8.0))
    final_d = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=8.0))
    final_s.fit(matrix(samples), targets(samples, "systolic"))
    final_d.fit(matrix(samples), targets(samples, "diastolic"))

    # Forecast assumes the patient's recently logged lifestyle pattern persists.
    recent = panel[-14:]
    future = dict(panel[-1])
    for f in active_features[4:]:
        vals = [x[f] for x in recent if x[f] is not None]
        future[f] = mean(vals) if vals else None
    future["prior_systolic"] = observed[-1]["systolic"]
    future["prior_diastolic"] = observed[-1]["diastolic"]
    last7 = observed[-7:]
    future["bp7_systolic"] = mean(x["systolic"] for x in last7)
    future["bp7_diastolic"] = mean(x["diastolic"] for x in last7)
    base = [future.get(f) for f in active_features]
    # Interactive what-if changes are applied only to a copy of model inputs.
    scenario_changes = scenario_changes or {}
    allowed_ranges = {"sodium_mg": (0, 12000), "activity_minutes": (0, 1440),
                      "sleep_hours": (0, 24), "stress_level": (1, 10),
                      "weight_kg": (20, 400), "medication_adherence": (0, 1)}
    applied_changes = {}
    for feature, raw_value in scenario_changes.items():
        if feature not in allowed_ranges:
            raise ValueError(f"Unsupported what-if input: {feature}")
        if feature not in active_features:
            raise ValueError(f"{feature} is not available in this patient's current model (insufficient logged coverage)")
        low, high = allowed_ranges[feature]
        value = float(raw_value)
        if not low <= value <= high:
            raise ValueError(f"{feature} must be between {low} and {high}")
        pos = active_features.index(feature)
        if base[pos] is None:
            raise ValueError(f"{feature} has no recent baseline value to compare")
        applied_changes[feature] = {"baseline": round(float(base[pos]), 2), "scenario": value}
        base[pos] = value
    forecasts = []
    current_s, current_d = future["prior_systolic"], future["prior_diastolic"]
    sigma_s = max(1.0, sqrt(mean(e*e for e in errors_s)))
    sigma_d = max(1.0, sqrt(mean(e*e for e in errors_d)))
    wanted = set(horizons)
    for day in range(1, max(horizons) + 1):
        row = list(base)
        row[active_features.index("prior_systolic")] = current_s
        row[active_features.index("prior_diastolic")] = current_d
        row[active_features.index("bp7_systolic")] = future["bp7_systolic"]
        row[active_features.index("bp7_diastolic")] = future["bp7_diastolic"]
        current_s = float(final_s.predict([row])[0])
        current_d = float(final_d.predict([row])[0])
        # Physiological plausibility bounds are only guardrails against runaway extrapolation.
        current_s = min(250.0, max(70.0, current_s))
        current_d = min(150.0, max(40.0, current_d))
        if day in wanted:
            widen = sqrt(day)
            forecasts.append({"day": day, "systolic": round(current_s, 1),
                              "diastolic": round(current_d, 1),
                              "systolic_interval": [round(current_s-1.96*sigma_s*widen, 1), round(current_s+1.96*sigma_s*widen, 1)],
                              "diastolic_interval": [round(current_d-1.96*sigma_d*widen, 1), round(current_d+1.96*sigma_d*widen, 1)]})
    mae_s = mean(abs(x) for x in errors_s); mae_d = mean(abs(x) for x in errors_d)
    rmse_s = sqrt(mean(x*x for x in errors_s)); rmse_d = sqrt(mean(x*x for x in errors_d))

    # SHAP LinearExplainer on the fitted Ridge estimator in transformed feature space.
    # If the optional SHAP dependency is unavailable, return an explicit unavailable state.
    def shap_diagnostics(model, key):
        try:
            import shap
            imputer = model.named_steps["simpleimputer"]
            scaler = model.named_steps["standardscaler"]
            ridge = model.named_steps["ridge"]
            background_raw = matrix(samples)
            background = scaler.transform(imputer.transform(background_raw))
            row = scaler.transform(imputer.transform([[future.get(f) for f in active_features]]))
            explainer = shap.LinearExplainer(ridge, background)
            values = explainer.shap_values(row)
            values = values[0] if getattr(values, "ndim", 1) > 1 else values
            ranked = [{"feature": name, "shap_value": round(float(values[i]), 4),
                       "absolute_impact": round(abs(float(values[i])), 4)}
                      for i, name in enumerate(active_features)]
            return sorted(ranked, key=lambda x: x["absolute_impact"], reverse=True)[:8]
        except Exception as exc:
            return {"unavailable": True, "reason": f"SHAP could not be computed: {type(exc).__name__}"}

    base_row = [future.get(f) for f in active_features]
    base_prediction_s = float(final_s.predict([base_row])[0])
    base_prediction_d = float(final_d.predict([base_row])[0])
    scenario_row = list(base_row)
    for feature, values in applied_changes.items():
        scenario_row[active_features.index(feature)] = values["scenario"]
    scenario_prediction_s = float(final_s.predict([scenario_row])[0])
    scenario_prediction_d = float(final_d.predict([scenario_row])[0])
    scenarios = []
    scenario_specs = [
        ("Lower logged sodium by 500 mg", "sodium_mg", -500.0),
        ("Add 15 activity minutes", "activity_minutes", 15.0),
        ("Add 30 minutes sleep", "sleep_hours", 0.5),
        ("Reduce self-reported stress by 1 point", "stress_level", -1.0),
    ]
    for label, feature, delta in scenario_specs:
        if feature not in active_features or future.get(feature) is None:
            continue
        changed = list(base_row)
        pos = active_features.index(feature)
        changed[pos] = max(0.0, float(changed[pos]) + delta)
        ps = float(final_s.predict([changed])[0]); pd = float(final_d.predict([changed])[0])
        scenarios.append({"label": label, "model_delta_systolic": round(ps-base_prediction_s, 2),
                          "model_delta_diastolic": round(pd-base_prediction_d, 2),
                          "feature": feature, "change": delta})

    shap_s = shap_diagnostics(final_s, "systolic")
    shap_d = shap_diagnostics(final_d, "diastolic")
    shap_available = isinstance(shap_s, list) and isinstance(shap_d, list)
    return {"status": "exploratory_personalized_forecast", "model": "local_ridge_multisignal_v1",
            "execution": "local_cpu_only", "device_integration": False,
            "bp_days": len(observed), "training_examples": len(samples),
            "features_used": active_features, "feature_coverage": {k: round(v, 2) for k,v in coverage.items()},
            "assumption": "Forecast holds recent logged lifestyle inputs near their recent 14-day averages; this is a scenario, not a causal intervention estimate.",
            "forecasts": forecasts,
            "explainability": {"method": "SHAP LinearExplainer" if shap_available else "unavailable",
                               "is_shap": shap_available,
                               "systolic_top_features": shap_s,
                               "diastolic_top_features": shap_d},
            "interactive_scenario": {"changed_inputs": applied_changes,
                                     "baseline": {"systolic": round(base_prediction_s, 1), "diastolic": round(base_prediction_d, 1)},
                                     "scenario": {"systolic": round(scenario_prediction_s, 1), "diastolic": round(scenario_prediction_d, 1)},
                                     "model_delta": {"systolic": round(scenario_prediction_s-base_prediction_s, 2), "diastolic": round(scenario_prediction_d-base_prediction_d, 2)},
                                     "interpretation": "Observational model sensitivity only; not a causal or treatment-effect estimate."},
            "counterfactual_scenarios": {"baseline_one_step": {"systolic": round(base_prediction_s, 1), "diastolic": round(base_prediction_d, 1)},
                                         "scenarios": scenarios,
                                         "interpretation": "Model sensitivity only. These are observational model outputs, not expected treatment effects or causal BP changes."},
            "backtest": {"method": "expanding-window chronological one-day-ahead validation",
                         "held_out_predictions": len(errors_s),
                         "systolic_mae": round(mae_s, 2), "systolic_rmse": round(rmse_s, 2),
                         "diastolic_mae": round(mae_d, 2), "diastolic_rmse": round(rmse_d, 2),
                         "scope": "within-patient historical validation only; not external clinical validation"},
            "limitations": ["Lifestyle associations are observational and not causal effects.",
                            "One patient's short history cannot establish clinical accuracy.",
                            "Synthetic demo records must never be used as evidence of clinical performance."]}
