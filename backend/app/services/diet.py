from sqlalchemy.orm import Session
from app.models.entities import Food

MEAL_SLOTS = {
    "breakfast": [("grain", .35), ("dairy", .25), ("fruit", .20), ("fruit", .20)],
    "mid_morning": [("fruit", .60), ("snack", .40)],
    "lunch": [("grain", .35), ("pulse", .30), ("vegetable", .20), ("vegetable", .15)],
    "evening": [("fruit", .40), ("dairy", .30), ("snack", .30)],
    "dinner": [("grain", .35), ("pulse", .30), ("vegetable", .20), ("vegetable", .15)],
}

def generate_plan(db: Session, target: float, vegetarian: bool, sodium_limit: float = 2300, allergies: str = "", potassium_restricted: bool = False):
    foods = db.query(Food).filter(Food.vegetarian == vegetarian if vegetarian else True).all()
    blocked = {x.strip().lower() for x in allergies.split(",") if x.strip()}
    foods = [f for f in foods if not any(term in f.name.lower() for term in blocked)]
    if potassium_restricted:
        foods = [f for f in foods if f.potassium_mg is not None and f.potassium_mg <= 250]
    if not foods:
        raise ValueError("No foods match the selected dietary constraints. Ask a dietitian to review suitable alternatives.")

    def choose(category, used):
        options = [f for f in foods if f.category == category and f.id not in used]
        if not options:
            options = [f for f in foods if f.id not in used]
        if not options:
            options = foods
        return min(options, key=lambda f: (f.sodium_mg / max(f.calories, 1), -f.fiber, f.id))

    meals = {}
    used = set()
    for meal, slots in MEAL_SLOTS.items():
        entries = []
        meal_target = target * {"breakfast": .25, "mid_morning": .08, "lunch": .30, "evening": .10, "dinner": .27}[meal]
        for category, share in slots:
            food = choose(category, used)
            used.add(food.id)
            desired = meal_target * share
            calories_per_g = food.calories / max(food.serving_g, 1)
            max_grams = 500 if food.category in {"vegetable", "fruit"} else 350
            grams = max(20, min(max_grams, round(desired / max(calories_per_g, .01))))
            factor = grams / food.serving_g
            entries.append({"food_id": food.id, "name": food.name, "quantity_g": grams,
                            "estimated_calories": round(food.calories * factor),
                            "protein_g": round(food.protein * factor, 1),
                            "fiber_g": round(food.fiber * factor, 1),
                            "sodium_mg": round(food.sodium_mg * factor),
                            "potassium_mg": round(food.potassium_mg * factor) if food.potassium_mg is not None else None,
                            "quality": food.quality, "source": food.source})
        meals[meal] = entries

    totals = {key: round(sum(x[key] or 0 for group in meals.values() for x in group), 1)
              for key in ("estimated_calories", "protein_g", "fiber_g", "sodium_mg")}
    sodium_ok = totals["sodium_mg"] <= sodium_limit
    calorie_gap = round((totals["estimated_calories"] - target) / max(target, 1) * 100, 1)
    warnings = []
    if not sodium_ok:
        warnings.append("Estimated sodium exceeds the configured screening limit; plan requires review.")
    if abs(calorie_gap) > 20:
        warnings.append("Estimated calories differ from target by more than 20%; adjust portions with a dietitian.")
    if potassium_restricted:
        warnings.append("Potassium filtering is a basic screen only and is not a renal diet prescription. Confirm potassium, protein, fluids and other restrictions with the treating clinician/dietitian.")
    return {"meals": meals, "target_calories": round(target), "totals": totals,
            "estimated_calories": totals["estimated_calories"], "estimated_sodium_mg": totals["sodium_mg"],
            "sodium_limit_mg": sodium_limit, "calorie_gap_percent": calorie_gap,
            "validation": {"sodium_within_screening_limit": sodium_ok, "calorie_gap_within_20_percent": abs(calorie_gap) <= 20, "warnings": warnings},
            "provenance": "deterministic local portion heuristic; values inherit food-record quality labels; not a clinically validated diet prescription"}
