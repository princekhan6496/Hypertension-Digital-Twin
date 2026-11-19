"""Create an isolated 30-day synthetic case-study patient for dashboard demonstrations.

IMPORTANT: Every generated value is synthetic and is NOT a real patient record,
clinical evidence, a treatment response, or clinical validation. The gradual
patterns are deliberately constructed for UI/model-pipeline demonstration.
Use a fresh DEMO_EMAIL; this script never overwrites an existing account.
"""
import os
import random
import math
from datetime import datetime, timedelta, timezone, date
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.entities import (
    User, Patient, PatientProfile, BPLog, WeightLog, ActivityLog,
    SleepLog, StressLog, FoodLog, Medication, MedicationAdherence,
)

random.seed(20261119)
rng = random.Random(20261119)
db: Session = SessionLocal()
try:
    email = os.getenv("DEMO_EMAIL", "demo.patient30@example.com").lower().strip()
    password = os.getenv("DEMO_PASSWORD", "DemoOnly@123456")
    existing = db.query(User).filter_by(email=email).first()
    if existing:
        raise SystemExit(f"{email} already exists. Choose a fresh DEMO_EMAIL; nothing was changed.")

    user = User(email=email, full_name="Synthetic 30-Day Case Study", password_hash=hash_password(password), role="patient")
    db.add(user)
    db.flush()
    patient = Patient(
        user_id=user.id, dob=date(1988, 5, 14), sex="male", pathway="hypertension",
        diagnosis_hypertension=True, height_cm=172, goal="maintain",
        activity_level="light", dietary_preference="vegetarian", region="Central India",
        allergies="", kidney_disease=False, potassium_restricted=False,
    )
    db.add(patient)
    db.flush()
    db.add(PatientProfile(patient_id=patient.id, timezone="Asia/Kolkata", consent_version="synthetic-demo-only"))

    med = Medication(patient_id=patient.id, name="Synthetic demo medication", dose="As prescribed in demo scenario",
                     schedule="Daily (synthetic adherence demonstration)", prescribed_by="Demo clinician", active=True)
    db.add(med)
    db.flush()

    # 30 calendar days ending today, at a consistent morning measurement time.
    today = datetime.now(timezone.utc).replace(tzinfo=None, hour=7, minute=30, second=0, microsecond=0)
    start = today - timedelta(days=29)
    for day in range(30):
        dt = start + timedelta(days=day)
        # Designed scenario: sodium trends down; activity and sleep trend up;
        # self-reported stress trends down; adherence trends up.
        phase = day / 29.0
        sodium_target = 3000 - 1050 * phase + 180 * math.sin(day * 0.72) + rng.uniform(-90, 90)
        sodium_target = max(1650, min(3300, sodium_target))
        activity_min = round(12 + 35 * phase + 7 * math.sin(day * 0.43) + rng.uniform(-3, 3))
        activity_min = max(8, min(60, activity_min))
        sleep_h = max(5.0, min(8.0, 5.6 + 1.45 * phase + 0.25 * math.sin(day * 0.51) + rng.uniform(-0.15, 0.15)))
        stress = int(max(2, min(9, round(8 - 4.5 * phase + 0.8 * math.sin(day * 0.37) + rng.uniform(-0.5, 0.5)))))
        adherence = (day % 6 != 1) if day < 10 else (day % 12 != 4)

        # Food sodium split across meals. Logs are estimated synthetic meals,
        # not imported nutrient-table values and not verified food composition.
        meal_specs = [
            ("breakfast", "Poha (synthetic demo portion)", 350, 7, 58, 9, 4, 0.22),
            ("lunch", "Dal, roti and vegetable (synthetic demo portion)", 620, 24, 88, 17, 12, 0.40),
            ("evening", "Fruit and unsalted snack (synthetic demo portion)", 180, 5, 32, 4, 5, 0.10),
            ("dinner", "Khichdi and curd (synthetic demo portion)", 480, 18, 70, 12, 8, 0.28),
        ]
        for meal, name, kcal, protein, carbs, fat, fiber, share in meal_specs:
            sodium = sodium_target * share
            db.add(FoodLog(
                patient_id=patient.id, food_id=None, food_name=name, meal=meal, quantity_g=250,
                calories=kcal, protein=protein, carbs=carbs, fat=fat, fiber=fiber,
                sodium_mg=round(sodium, 1), logged_at=dt.replace(hour={"breakfast":8,"lunch":13,"evening":17,"dinner":20}[meal]),
                provenance="synthetic_demo_estimate",
            ))

        db.add(ActivityLog(patient_id=patient.id, activity="Walking", minutes=activity_min,
                           steps=1800 + activity_min * 85, logged_at=dt.replace(hour=18)))
        db.add(SleepLog(patient_id=patient.id, hours=round(sleep_h, 1), quality="synthetic-demo",
                        logged_at=dt.replace(hour=22)))
        db.add(StressLog(patient_id=patient.id, level=stress, note="SYNTHETIC DEMO ONLY",
                         logged_at=dt.replace(hour=20)))
        db.add(MedicationAdherence(patient_id=patient.id, medication_id=med.id, taken=adherence,
                                   logged_at=dt.replace(hour=9), note="Synthetic adherence demonstration"))

        # Constructed BP series to make the demo trend visible. The coefficients
        # are arbitrary demo-generation parameters, NOT clinical effect sizes.
        # They intentionally create association; they do not prove causation.
        sodium_component = (sodium_target - 1950) / 1050
        activity_component = (45 - activity_min) / 35
        sleep_component = (7.0 - sleep_h) / 1.45
        stress_component = (stress - 3) / 5
        missed_med_component = 0.8 if not adherence else 0.0
        sbp = 130 + 8.5*sodium_component + 2.8*activity_component + 2.2*sleep_component + 2.0*stress_component + missed_med_component
        dbp = 82 + 4.2*sodium_component + 1.8*activity_component + 1.4*sleep_component + 1.2*stress_component + 0.45*missed_med_component
        sbp += 1.8*math.sin(day*0.9) + rng.gauss(0, 1.2)
        dbp += 1.0*math.sin(day*0.73) + rng.gauss(0, 0.8)
        db.add(BPLog(patient_id=patient.id, systolic=round(sbp), diastolic=round(dbp),
                     pulse=76 + rng.randint(-5, 5), measured_at=dt, context="synthetic_demo",
                     note="SYNTHETIC DEMO ONLY — constructed case-study measurement, not a real reading"))
        weight = 86.0 - 0.25*phase + 0.10*math.sin(day/4) + rng.gauss(0, 0.06)
        db.add(WeightLog(patient_id=patient.id, weight_kg=round(weight, 2), measured_at=dt.replace(hour=7),
                         note="SYNTHETIC DEMO ONLY"))

    db.commit()
    print("Created synthetic 30-day case-study patient:", email)
    print("Inserted 30 days: BP, weight, 4 meal logs/day, activity, sleep, stress and medication adherence.")
    print("All values are synthetic. Lifestyle/BP relationships are constructed for demonstration only.")
    print("Do not present this dataset as real patient evidence or clinical validation.")
finally:
    db.close()
