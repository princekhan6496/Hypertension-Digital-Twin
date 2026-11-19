from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean

# Guideline-informed screening rules, not a diagnostic or treatment algorithm.
SODIUM_REFERENCE_MG = 2000
ACTIVITY_REFERENCE_MIN = 150
SLEEP_REVIEW_HOURS = 7


def build_personalized_actions(patient, bp_rows, food_rows, activity_rows, sleep_rows, stress_rows, adherence_rows):
    actions = []
    now = datetime.utcnow()
    recent = now - timedelta(days=7)
    bp7 = [x for x in bp_rows if x.measured_at >= recent]
    if bp7:
        avg_s = mean(x.systolic for x in bp7)
        avg_d = mean(x.diastolic for x in bp7)
        if avg_s >= 135 or avg_d >= 85:
            actions.append({"key":"bp_review","priority":"high","status":"needs_clinician_review","title":"Review your recent blood-pressure readings","reason":f"Your {len(bp7)} recorded readings in the last 7 days average {avg_s:.1f}/{avg_d:.1f} mmHg.","action":"Continue measuring with a consistent validated-monitor technique and share repeated readings with your clinician. Do not change medication yourself.","evidence":"Clinician review rule; thresholds are a monitoring trigger, not a diagnosis."})
    food_days = defaultdict(float)
    for x in food_rows:
        food_days[x.logged_at.date()] += float(x.sodium_mg or 0)
    full_days = [v for v in food_days.values() if v > 0]
    if full_days:
        sodium = mean(full_days)
        if sodium > SODIUM_REFERENCE_MG:
            top = sorted(food_rows, key=lambda x: x.sodium_mg or 0, reverse=True)[:3]
            names = ", ".join(x.food_name for x in top)
            actions.append({"key":"sodium","priority":"high","status":"active","title":"Reduce sodium in your logged meals","reason":f"Your food-logged days average {sodium:.0f} mg sodium. Highest logged contributors include {names}.","action":"Review portions and labels; try lower-sodium versions, reduce added salt, pickle, papad, namkeen and packaged sauces. Replace one high-sodium item at a time.","evidence":"ICMR-NIN 2024 and 2024 ESC guidance use about 2,000 mg sodium/day as a population-level reference. Your diary may be incomplete."})
    act = [x for x in activity_rows if x.logged_at >= recent]
    if act:
        mins = sum(x.minutes for x in act)
        if mins < ACTIVITY_REFERENCE_MIN:
            actions.append({"key":"activity","priority":"medium","status":"active","title":"Build activity gradually","reason":f"You logged {mins} minutes of activity in the last 7 days, below the 150-minute weekly reference.","action":"If your clinician has not restricted exercise, gradually add moderate walking in manageable sessions. Stop and seek medical advice for chest pain, faintness or unusual breathlessness.","evidence":"2024 ESC physical-activity guidance; individual suitability must be assessed."})
        else:
            actions.append({"key":"activity","priority":"low","status":"improving","title":"Maintain your activity routine","reason":f"You logged {mins} minutes in the last 7 days, meeting or exceeding the 150-minute reference.","action":"Maintain a sustainable routine and discuss resistance exercise suitability with your clinician.","evidence":"2024 ESC physical-activity guidance."})
    if sleep_rows:
        vals = [x.hours for x in sleep_rows if x.logged_at >= recent]
        if vals and mean(vals) < SLEEP_REVIEW_HOURS:
            actions.append({"key":"sleep","priority":"medium","status":"active","title":"Improve sleep duration and regularity","reason":f"Your logged sleep averages {mean(vals):.1f} hours on recorded nights.","action":"Try a consistent sleep and wake time. Discuss persistent poor sleep or possible sleep-apnoea symptoms with a clinician.","evidence":"General sleep-health guidance; this system does not diagnose sleep disorders."})
    if stress_rows:
        vals = [x.level for x in stress_rows if x.logged_at >= recent]
        if vals and mean(vals) >= 7:
            actions.append({"key":"stress","priority":"medium","status":"active","title":"Address persistently high reported stress","reason":f"Your recent self-reported stress average is {mean(vals):.1f}/10.","action":"Consider brief relaxation practices and discuss persistent distress with a qualified professional.","evidence":"Supportive wellbeing suggestion, not a mental-health diagnosis."})
    if patient.kidney_disease or patient.potassium_restricted:
        actions.append({"key":"renal_safety","priority":"high","status":"needs_clinician_review","title":"Diet requires clinician or renal-dietitian review","reason":"Your profile records kidney disease or a potassium restriction.","action":"Do not use automatic high-potassium food suggestions or potassium-based salt substitutes. Ask your treating clinician/dietitian to set individualized limits.","evidence":"Patient-specific safety restriction."})
    if not adherence_rows:
        actions.append({"key":"adherence_missing","priority":"low","status":"observed","title":"Complete your medication log if applicable","reason":"No medication-adherence records are available.","action":"If you have prescribed medication, record whether it was taken as prescribed. Never change the dose based on this application.","evidence":"Medication tracking completeness rule."})
    # Do not tell the patient to take or change medicines. Sort by priority and avoid empty boilerplate.
    order = {"high":0,"medium":1,"low":2}
    return sorted(actions, key=lambda x: order.get(x["priority"], 3))
