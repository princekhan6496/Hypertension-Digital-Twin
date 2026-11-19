from math import isfinite

ACTIVITY = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725, "very_active": 1.9}

def metrics(profile: dict, weight: float | None):
    height = profile.get("height_cm")
    if not height or not weight or height <= 0 or weight <= 0:
        return {"bmi": None, "bmr": None, "tdee": None, "calorie_target": None, "note": "Add height and a recent weight to calculate metrics."}
    bmi = weight / ((height / 100) ** 2)
    age = profile.get("age")
    sex = (profile.get("sex") or "").lower()
    # Mifflin-St Jeor; age/sex missing means no BMR/TDEE estimate.
    if age is None or sex not in {"male", "female"}:
        return {"bmi": round(bmi, 1), "bmr": None, "tdee": None, "calorie_target": None, "note": "BMR requires age and sex input; BMI is a screening measure, not a diagnosis."}
    bmr = 10 * weight + 6.25 * height - 5 * age + (5 if sex == "male" else -161)
    tdee = bmr * ACTIVITY.get(profile.get("activity_level", "moderate"), 1.55)
    goal = profile.get("goal", "maintain")
    adjustment = -300 if goal == "lose" else 250 if goal == "gain" else 0
    return {"bmi": round(bmi, 1), "bmr": round(bmr), "tdee": round(tdee), "calorie_target": round(tdee + adjustment), "note": "Estimates only; individual needs vary. Avoid aggressive calorie restriction."}

def weight_projection(current_weight: float, daily_calorie_delta: float, days: int = 30):
    if not 1 <= days <= 180: raise ValueError("days must be between 1 and 180")
    # A simple energy-balance scenario, not a physiological prediction.
    weekly = daily_calorie_delta * 7 / 7700
    return {"days": days, "estimated_change_kg": round(weekly * days / 7, 2), "scenario_only": True, "assumption": "Static 7,700 kcal/kg approximation; real weight response is nonlinear and variable."}

def bp_context(systolic: int, diastolic: int):
    if systolic >= 180 or diastolic >= 120:
        return {"level": "very_high", "message": "This is a very high reading. Repeat after resting. If it remains this high, seek urgent medical advice; call emergency services for chest pain, breathlessness, weakness, vision change or severe headache."}
    if systolic >= 140 or diastolic >= 90:
        return {"level": "high", "message": "Above commonly used adult thresholds. A single reading cannot diagnose hypertension; arrange clinician review and follow proper repeat measurements."}
    if systolic >= 130 or diastolic >= 80:
        return {"level": "elevated", "message": "Above ideal range in some guidelines. Track repeated readings and discuss with a clinician."}
    return {"level": "in_range", "message": "This reading is below common elevated thresholds. Continue measurement as advised by your clinician."}
