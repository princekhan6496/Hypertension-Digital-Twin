from datetime import datetime, date
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.core.config import settings
from app.core.database import Base, engine, get_db
from app.core.security import hash_password, verify_password, create_access_token
from app.models.entities import *
from app.api.deps import current_user, require_roles, patient_for_user, doctor_can_access
from app.services.health import metrics, bp_context, weight_projection
from app.services.diet import generate_plan
from app.services.intelligence import robust_forecast, build_prevention_insights
from app.services.local_multisignal import multisignal_bp_forecast
from app.services.physiology import build_hemodynamic_state
from app.services.windkessel import simulate_windkessel
from app.services.personalized_care import build_personalized_actions
from datetime import timedelta, timezone
from fastapi.responses import StreamingResponse
import csv, io

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Personalized Health Digital Twin API", version="1.0.0", description="Local-first health tracking and decision-support platform")
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
class LoginIn(BaseModel):
    email: EmailStr
    password: str
class ProfileIn(BaseModel):
    dob: Optional[date] = None
    sex: Optional[str] = None
    pathway: str = "general"
    diagnosis_hypertension: bool = False
    height_cm: Optional[float] = Field(default=None, gt=50, lt=260)
    goal: str = "maintain"
    activity_level: str = "moderate"
    dietary_preference: str = "vegetarian"
    allergies: str = ""
    kidney_disease: bool = False
    potassium_restricted: bool = False
    region: str = Field(default="Indian", min_length=2, max_length=80)
    budget_per_day: Optional[float] = Field(default=None, ge=0, le=100000)
class WeightIn(BaseModel):
    weight_kg: float = Field(gt=15, lt=400)
    measured_at: Optional[datetime] = None
    note: str = ""
class BPIn(BaseModel):
    systolic: int = Field(ge=50, le=300)
    diastolic: int = Field(ge=30, le=200)
    pulse: Optional[int] = Field(default=None, ge=25, le=250)
    measured_at: Optional[datetime] = None
    context: str = "resting"
    note: str = ""
class FoodLogIn(BaseModel):
    food_id: Optional[int] = None
    food_name: Optional[str] = None
    meal: str
    quantity_g: float = Field(gt=0, le=3000)
class ActivityIn(BaseModel):
    activity: str
    minutes: int = Field(ge=1, le=1440)
    steps: Optional[int] = Field(default=None, ge=0, le=100000)
class SleepIn(BaseModel):
    hours: float = Field(ge=0, le=24)
    quality: str = "not recorded"
class StressIn(BaseModel):
    level: int = Field(ge=1, le=10)
    note: str = ""
class MedicationIn(BaseModel):
    name: str
    dose: str
    schedule: str = "as prescribed"
    prescribed_by: str = "Clinician"
class AdherenceIn(BaseModel):
    medication_id: int
    taken: bool
    note: str = ""
class RecommendationIn(BaseModel):
    patient_id: int
    title: str
    instructions: str
    review_date: Optional[date] = None
class ClinicalObservationIn(BaseModel):
    patient_id: int
    kind: str
    value: str
    unit: str = ""
    observed_at: Optional[datetime] = None
class AssignmentIn(BaseModel):
    patient_id: int
    doctor_user_id: Optional[int] = None
class SimulationIn(BaseModel):
    kind: str
    daily_calorie_delta: float = 0
    days: int = Field(default=30, ge=1, le=365)
    sodium_change_mg: float = 0
    activity_minutes_change: int = 0
    sleep_hours_change: float = 0

class BPWhatIfIn(BaseModel):
    sodium_mg: Optional[float] = Field(default=None, ge=0, le=12000)
    activity_minutes: Optional[float] = Field(default=None, ge=0, le=1440)
    sleep_hours: Optional[float] = Field(default=None, ge=0, le=24)
    stress_level: Optional[float] = Field(default=None, ge=1, le=10)
    weight_kg: Optional[float] = Field(default=None, ge=20, le=400)
    medication_adherence: Optional[float] = Field(default=None, ge=0, le=1)

class WindkesselIn(BaseModel):
    resistance: float = Field(ge=0.2, le=5.0)
    compliance: float = Field(ge=0.2, le=3.0)
    stroke_volume_ml: float = Field(ge=20, le=200)
    heart_rate_bpm: float = Field(ge=30, le=200)


def audit(db, user_id, action, resource, resource_id="", detail=None):
    db.add(AuditLog(actor_user_id=user_id, action=action, resource=resource, resource_id=str(resource_id), detail=detail or {}))

def get_patient_data(db, patient):
    weight = db.query(WeightLog).filter_by(patient_id=patient.id).order_by(desc(WeightLog.measured_at)).first()
    age = None
    if patient.dob:
        today = date.today(); age = today.year - patient.dob.year - ((today.month, today.day) < (patient.dob.month, patient.dob.day))
    profile = {"height_cm": patient.height_cm, "age": age, "sex": patient.sex, "goal": patient.goal, "activity_level": patient.activity_level}
    return weight, metrics(profile, weight.weight_kg if weight else None)

def refresh_twin(db, patient):
    weight, calculated = get_patient_data(db, patient)
    latest_bp = db.query(BPLog).filter_by(patient_id=patient.id).order_by(desc(BPLog.measured_at)).first()
    food_today = db.query(FoodLog).filter(FoodLog.patient_id == patient.id, FoodLog.logged_at >= utcnow().replace(hour=0, minute=0, second=0, microsecond=0)).all()
    activity = db.query(ActivityLog).filter_by(patient_id=patient.id).order_by(desc(ActivityLog.logged_at)).first()
    sleep = db.query(SleepLog).filter_by(patient_id=patient.id).order_by(desc(SleepLog.logged_at)).first()
    stress = db.query(StressLog).filter_by(patient_id=patient.id).order_by(desc(StressLog.logged_at)).first()
    adherence = db.query(MedicationAdherence).filter_by(patient_id=patient.id).order_by(desc(MedicationAdherence.logged_at)).first()
    state = {"profile": {"pathway": patient.pathway, "diagnosis_hypertension": patient.diagnosis_hypertension, "goal": patient.goal}, "weight_kg": weight.weight_kg if weight else None, "metrics": calculated, "latest_bp": ({"systolic": latest_bp.systolic, "diastolic": latest_bp.diastolic, "measured_at": latest_bp.measured_at.isoformat(), "interpretation": bp_context(latest_bp.systolic, latest_bp.diastolic)} if latest_bp else None), "today_nutrition": {"calories": round(sum(x.calories for x in food_today)), "sodium_mg": round(sum(x.sodium_mg for x in food_today)), "fiber_g": round(sum(x.fiber for x in food_today))}, "latest_activity": ({"activity": activity.activity, "minutes": activity.minutes} if activity else None), "latest_sleep_hours": sleep.hours if sleep else None, "latest_stress_level": stress.level if stress else None, "latest_medication_adherence": ({"medication_id": adherence.medication_id, "taken": adherence.taken, "logged_at": adherence.logged_at.isoformat()} if adherence else None), "updated_at": utcnow().isoformat(), "clinical_status": "tracking state; not a diagnosis"}
    twin = db.query(DigitalTwinState).filter_by(patient_id=patient.id).first()
    if twin: twin.state = state; twin.version += 1; twin.updated_at = utcnow()
    else: twin = DigitalTwinState(patient_id=patient.id, state=state); db.add(twin)
    return state

@app.get("/health")
def health(): return {"status": "ok", "service": "health-digital-twin-api", "version": app.version}

@app.post("/api/auth/register")
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.query(User).filter_by(email=data.email.lower()).first(): raise HTTPException(409, "Email already registered")
    user = User(email=data.email.lower(), full_name=data.full_name, password_hash=hash_password(data.password), role="patient")
    db.add(user); db.flush(); patient = Patient(user_id=user.id); db.add(patient); db.flush(); db.add(PatientProfile(patient_id=patient.id)); audit(db, user.id, "register", "user", user.id); db.commit()
    return {"access_token": create_access_token(user.id, user.role), "token_type": "bearer", "user": {"id": user.id, "name": user.full_name, "email": user.email, "role": user.role}}

@app.post("/api/auth/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=data.email.lower()).first()
    if not user or not verify_password(data.password, user.password_hash): raise HTTPException(401, "Incorrect email or password")
    if not user.is_active: raise HTTPException(403, "Account disabled")
    return {"access_token": create_access_token(user.id, user.role), "token_type": "bearer", "user": {"id": user.id, "name": user.full_name, "email": user.email, "role": user.role}}

@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.full_name, "email": user.email, "role": user.role}

@app.get("/api/patient/profile")
def get_profile(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user)
    return {c.name: getattr(p, c.name) for c in p.__table__.columns if c.name != "user_id"}

@app.put("/api/patient/profile")
def update_profile(data: ProfileIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user)
    for key, value in data.model_dump().items(): setattr(p, key, value)
    audit(db, user.id, "update_profile", "patient", p.id); db.flush(); state = refresh_twin(db, p); db.commit()
    return {"message": "Profile updated", "digital_twin": state}

@app.get("/api/patient/dashboard")
def dashboard(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); state = refresh_twin(db, p); db.commit()
    weights = db.query(WeightLog).filter_by(patient_id=p.id).order_by(desc(WeightLog.measured_at)).limit(12).all()
    bps = db.query(BPLog).filter_by(patient_id=p.id).order_by(desc(BPLog.measured_at)).limit(12).all()
    return {"twin": state, "weight_history": [{"weight_kg": x.weight_kg, "date": x.measured_at.isoformat()} for x in reversed(weights)], "bp_history": [{"systolic": x.systolic, "diastolic": x.diastolic, "date": x.measured_at.isoformat()} for x in reversed(bps)], "profile_complete": bool(p.height_cm and p.dob and p.sex)}

@app.post("/api/patient/weight")
def add_weight(data: WeightIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); row = WeightLog(patient_id=p.id, weight_kg=data.weight_kg, measured_at=data.measured_at or utcnow(), note=data.note); db.add(row); db.flush(); refresh_twin(db, p); audit(db, user.id, "create", "weight_log", row.id); db.commit(); return {"id": row.id, "weight_kg": row.weight_kg, "message": "Weight saved and twin refreshed"}

@app.post("/api/patient/blood-pressure")
def add_bp(data: BPIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    if data.diastolic >= data.systolic: raise HTTPException(422, "Diastolic pressure must be lower than systolic pressure")
    p = patient_for_user(db, user); row = BPLog(patient_id=p.id, **data.model_dump(exclude={"measured_at"}), measured_at=data.measured_at or utcnow()); db.add(row); db.flush(); state = bp_context(row.systolic, row.diastolic); refresh_twin(db, p); audit(db, user.id, "create", "blood_pressure", row.id); db.commit(); return {"id": row.id, "interpretation": state, "message": "Reading saved; one measurement is not a diagnosis"}

@app.get("/api/patient/blood-pressure")
def list_bp(limit: int = Query(50, ge=1, le=200), user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); rows = db.query(BPLog).filter_by(patient_id=p.id).order_by(desc(BPLog.measured_at)).limit(limit).all()
    return [{"id": x.id, "systolic": x.systolic, "diastolic": x.diastolic, "pulse": x.pulse, "measured_at": x.measured_at.isoformat(), "interpretation": bp_context(x.systolic, x.diastolic)} for x in rows]

@app.get("/api/foods")
def search_foods(q: str = "", limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), user=Depends(current_user)):
    query = db.query(Food)
    if q: query = query.filter(Food.name.ilike(f"%{q}%"))
    return [{"id": f.id, "name": f.name, "category": f.category, "serving_g": f.serving_g, "calories": f.calories, "protein": f.protein, "carbs": f.carbs, "fat": f.fat, "fiber": f.fiber, "sodium_mg": f.sodium_mg, "potassium_mg": f.potassium_mg, "quality": f.quality, "source": f.source} for f in query.order_by(Food.name).limit(limit).all()]

@app.post("/api/patient/food")
def add_food(data: FoodLogIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); food = db.get(Food, data.food_id) if data.food_id else None
    if data.food_id and not food: raise HTTPException(404, "Food not found")
    if not food and not data.food_name: raise HTTPException(422, "Select a food or provide a name")
    factor = data.quantity_g / food.serving_g if food else 1
    row = FoodLog(patient_id=p.id, food_id=food.id if food else None, food_name=food.name if food else data.food_name, meal=data.meal, quantity_g=data.quantity_g, calories=(food.calories * factor if food else 0), protein=(food.protein * factor if food else 0), carbs=(food.carbs * factor if food else 0), fat=(food.fat * factor if food else 0), fiber=(food.fiber * factor if food else 0), sodium_mg=(food.sodium_mg * factor if food else 0), provenance=food.quality if food else "user-entered-no-nutrition")
    db.add(row); db.flush(); refresh_twin(db, p); audit(db, user.id, "create", "food_log", row.id); db.commit(); return {"id": row.id, "calories": row.calories, "provenance": row.provenance}

@app.get("/api/patient/food")
def list_food_log(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); rows = db.query(FoodLog).filter_by(patient_id=p.id).order_by(desc(FoodLog.logged_at)).limit(100).all()
    return [{"id": x.id, "food_name": x.food_name, "meal": x.meal, "quantity_g": x.quantity_g, "calories": x.calories, "protein": x.protein, "carbs": x.carbs, "fat": x.fat, "fiber": x.fiber, "sodium_mg": x.sodium_mg, "logged_at": x.logged_at.isoformat(), "provenance": x.provenance} for x in rows]

@app.put("/api/patient/food/{log_id}")
def update_food_log(log_id:int,data:FoodLogIn,user=Depends(require_roles("patient")),db:Session=Depends(get_db)):
    p=patient_for_user(db,user); row=db.query(FoodLog).filter_by(id=log_id,patient_id=p.id).first()
    if not row: raise HTTPException(404,"Food log not found")
    food=db.get(Food,data.food_id) if data.food_id else None
    if data.food_id and not food: raise HTTPException(404,"Food not found")
    if not food and not data.food_name: raise HTTPException(422,"Select a food or provide a name")
    factor=data.quantity_g/food.serving_g if food else 1
    row.food_id=food.id if food else None; row.food_name=food.name if food else data.food_name; row.meal=data.meal; row.quantity_g=data.quantity_g
    row.calories=food.calories*factor if food else 0; row.protein=food.protein*factor if food else 0; row.carbs=food.carbs*factor if food else 0; row.fat=food.fat*factor if food else 0; row.fiber=food.fiber*factor if food else 0; row.sodium_mg=food.sodium_mg*factor if food else 0; row.provenance=food.quality if food else "user-entered-no-nutrition"
    audit(db,user.id,"update","food_log",row.id); db.commit(); return {"id":row.id,"message":"Food log updated"}

@app.delete("/api/patient/food/{log_id}")
def delete_food_log(log_id:int,user=Depends(require_roles("patient")),db:Session=Depends(get_db)):
    p=patient_for_user(db,user); row=db.query(FoodLog).filter_by(id=log_id,patient_id=p.id).first()
    if not row: raise HTTPException(404,"Food log not found")
    db.delete(row); audit(db,user.id,"delete","food_log",log_id); db.commit(); return {"message":"Food log deleted"}

@app.post("/api/patient/activity")
def add_activity(data: ActivityIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); row = ActivityLog(patient_id=p.id, **data.model_dump()); db.add(row); db.flush(); refresh_twin(db, p); audit(db, user.id, "create", "activity_log", row.id); db.commit(); return {"id": row.id}
@app.post("/api/patient/sleep")
def add_sleep(data: SleepIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); row = SleepLog(patient_id=p.id, **data.model_dump()); db.add(row); db.flush(); refresh_twin(db, p); audit(db, user.id, "create", "sleep_log", row.id); db.commit(); return {"id": row.id}
@app.post("/api/patient/stress")
def add_stress(data: StressIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); row = StressLog(patient_id=p.id, **data.model_dump()); db.add(row); db.flush(); refresh_twin(db, p); audit(db, user.id, "create", "stress_log", row.id); db.commit(); return {"id": row.id}

@app.post("/api/patient/medications")
def add_medication(data: MedicationIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); row = Medication(patient_id=p.id, **data.model_dump()); db.add(row); db.flush(); audit(db, user.id, "create", "medication_record", row.id); db.commit(); return {"id": row.id, "message": "Medication record saved as entered; follow prescriber instructions"}
@app.get("/api/patient/medications")
def list_medications(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); return [{"id": x.id, "name": x.name, "dose": x.dose, "schedule": x.schedule, "active": x.active} for x in db.query(Medication).filter_by(patient_id=p.id).all()]
@app.post("/api/patient/medications/{medication_id}/stop")
def stop_medication(medication_id:int,user=Depends(require_roles("patient")),db:Session=Depends(get_db)):
    p=patient_for_user(db,user); med=db.query(Medication).filter_by(id=medication_id,patient_id=p.id).first()
    if not med: raise HTTPException(404,"Medication not found")
    med.active=False; audit(db,user.id,"stop_recording","medication_record",med.id); db.commit()
    return {"id":med.id,"active":False,"message":"Medication record marked inactive. This does not change your prescription; contact your prescriber before stopping treatment."}

@app.post("/api/patient/medication-adherence")
def log_adherence(data: AdherenceIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); med = db.query(Medication).filter_by(id=data.medication_id, patient_id=p.id).first()
    if not med: raise HTTPException(404, "Medication not found")
    row = MedicationAdherence(patient_id=p.id, **data.model_dump()); db.add(row); db.flush(); refresh_twin(db, p); audit(db, user.id, "create", "medication_adherence", row.id); db.commit(); return {"id": row.id}

@app.get("/api/patient/medication-adherence")
def list_adherence(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user)
    return [{"id": x.id, "medication_id": x.medication_id, "taken": x.taken, "logged_at": x.logged_at.isoformat(), "note": x.note} for x in db.query(MedicationAdherence).filter_by(patient_id=p.id).order_by(desc(MedicationAdherence.logged_at)).limit(100).all()]

@app.get("/api/patient/recommendations")
def patient_recommendations(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user)
    since = datetime.utcnow() - timedelta(days=30)
    bp = db.query(BPLog).filter(BPLog.patient_id == p.id, BPLog.measured_at >= since).all()
    foods = db.query(FoodLog).filter(FoodLog.patient_id == p.id, FoodLog.logged_at >= since).all()
    activities = db.query(ActivityLog).filter(ActivityLog.patient_id == p.id, ActivityLog.logged_at >= since).all()
    sleeps = db.query(SleepLog).filter(SleepLog.patient_id == p.id, SleepLog.logged_at >= since).all()
    stresses = db.query(StressLog).filter(StressLog.patient_id == p.id, StressLog.logged_at >= since).all()
    adherence = db.query(MedicationAdherence).filter(MedicationAdherence.patient_id == p.id, MedicationAdherence.logged_at >= since).all()
    actions = build_personalized_actions(p, bp, foods, activities, sleeps, stresses, adherence)
    clinician = db.query(DoctorRecommendation).filter_by(patient_id=p.id).order_by(desc(DoctorRecommendation.created_at)).all()
    plans = db.query(DietPlan).filter_by(patient_id=p.id).order_by(desc(DietPlan.generated_at)).limit(5).all()
    return {"generated_at": datetime.utcnow().isoformat(), "engine": "guideline_rule_based_personalization_v1", "actions": actions,
            "doctor_recommendations": [{"id":x.id,"title":x.title,"instructions":x.instructions,"created_at":x.created_at.isoformat(),"review_date":x.review_date.isoformat() if x.review_date else None} for x in clinician],
            "diet_plans": [{"id":x.id,"title":x.title,"status":x.status,"generated_at":x.generated_at.isoformat()} for x in plans]}

@app.post("/api/patient/diet/generate")
def diet_generate(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); weight, m = get_patient_data(db, p)
    if not m.get("calorie_target"): raise HTTPException(422, "Complete age, sex, height and weight in your profile before generating a calorie-based plan")
    target = m["calorie_target"]
    try: plan = generate_plan(db, target, p.dietary_preference == "vegetarian", allergies=p.allergies, potassium_restricted=p.kidney_disease or p.potassium_restricted)
    except ValueError as e: raise HTTPException(422, str(e))
    record = DietPlan(patient_id=p.id, title="Personalized Indian meal plan", target_calories=target, status="pending_review"); db.add(record); db.flush()
    for meal, items in plan["meals"].items():
        for item in items: db.add(DietPlanItem(plan_id=record.id, food_id=item["food_id"], meal=meal, quantity_g=item["quantity_g"]))
    plan["plan_id"] = record.id; plan["status"] = "pending_review"; plan["message"] = "Draft meal plan created. It requires review by your assigned doctor or dietitian before being treated as an approved care plan."; audit(db, user.id, "generate", "diet_plan", record.id); db.commit(); return plan

@app.get("/api/patient/digital-twin")
def get_twin(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); state = refresh_twin(db, p); db.commit(); return state

@app.get("/api/patient/intelligence")
def patient_intelligence(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    """Patient-scoped longitudinal insights. Forecasts are exploratory, gated trend baselines."""
    p = patient_for_user(db, user)
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=45)
    bp = db.query(BPLog).filter(BPLog.patient_id == p.id, BPLog.measured_at >= since).order_by(BPLog.measured_at.asc()).all()
    weights = db.query(WeightLog).filter(WeightLog.patient_id == p.id, WeightLog.measured_at >= since).order_by(WeightLog.measured_at.asc()).all()
    foods = db.query(FoodLog).filter(FoodLog.patient_id == p.id, FoodLog.logged_at >= since).all()
    activities = db.query(ActivityLog).filter(ActivityLog.patient_id == p.id, ActivityLog.logged_at >= since).all()
    sleeps = db.query(SleepLog).filter(SleepLog.patient_id == p.id, SleepLog.logged_at >= since).all()
    stresses = db.query(StressLog).filter(StressLog.patient_id == p.id, StressLog.logged_at >= since).order_by(desc(StressLog.logged_at)).all()
    adherence = db.query(MedicationAdherence).filter(MedicationAdherence.patient_id == p.id, MedicationAdherence.logged_at >= since).all()
    bp_rows = [{"systolic": x.systolic, "diastolic": x.diastolic, "measured_at": x.measured_at.isoformat()} for x in bp]
    multisignal = multisignal_bp_forecast(bp, weights, foods, activities, sleeps, stresses, adherence)
    weight_rows = [{"weight_kg": x.weight_kg, "measured_at": x.measured_at.isoformat()} for x in weights]
    return {
        "prevention": build_prevention_insights(p, bp, weights, foods, activities, sleeps, stresses),
        "blood_pressure": {"systolic": robust_forecast(bp_rows, "systolic", "measured_at"), "diastolic": robust_forecast(bp_rows, "diastolic", "measured_at"), "history": bp_rows, "multisignal": multisignal, "hemodynamics": build_hemodynamic_state(bp)},
        "weight": {"forecast": robust_forecast(weight_rows, "weight_kg", "measured_at", min_points=7, min_span_days=14), "history": weight_rows},
        "hypertension_risk": {"status": "unavailable", "risk_percentage": None,
            "reason": "No validated, population-appropriate training dataset and external validation cohort are configured."},
        "data_window_days": 45,
        "clinical_notice": "Research estimates from recorded observations. Not a diagnosis or treatment recommendation."
    }

@app.post("/api/patient/intelligence/what-if")
def patient_bp_what_if(data: BPWhatIfIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    """Run an editable, patient-scoped model sensitivity scenario without saving health logs."""
    p = patient_for_user(db, user)
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=45)
    bp = db.query(BPLog).filter(BPLog.patient_id == p.id, BPLog.measured_at >= since).order_by(BPLog.measured_at.asc()).all()
    weights = db.query(WeightLog).filter(WeightLog.patient_id == p.id, WeightLog.measured_at >= since).all()
    foods = db.query(FoodLog).filter(FoodLog.patient_id == p.id, FoodLog.logged_at >= since).all()
    activities = db.query(ActivityLog).filter(ActivityLog.patient_id == p.id, ActivityLog.logged_at >= since).all()
    sleeps = db.query(SleepLog).filter(SleepLog.patient_id == p.id, SleepLog.logged_at >= since).all()
    stresses = db.query(StressLog).filter(StressLog.patient_id == p.id, StressLog.logged_at >= since).all()
    adherence = db.query(MedicationAdherence).filter(MedicationAdherence.patient_id == p.id, MedicationAdherence.logged_at >= since).all()
    changes = {k: v for k, v in data.model_dump().items() if v is not None}
    if not changes: raise HTTPException(422, "Change at least one lifestyle input")
    try:
        result = multisignal_bp_forecast(bp, weights, foods, activities, sleeps, stresses, adherence, scenario_changes=changes)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if result.get("status") != "exploratory_personalized_forecast":
        raise HTTPException(422, result.get("reason", "The personalized model is not ready for what-if simulation"))
    return {"status": result["status"], "simulation": result["interactive_scenario"],
            "actual_health_records_modified": False, "saved": False}

@app.post("/api/patient/windkessel")
def patient_windkessel(data: WindkesselIn, user=Depends(require_roles("patient"))):
    """Run theoretical forward simulation from explicitly supplied model parameters."""
    try: return simulate_windkessel(data.resistance, data.compliance, data.stroke_volume_ml, data.heart_rate_bpm)
    except ValueError as exc: raise HTTPException(422, str(exc))

@app.get("/api/patient/hypertension-risk")
def hypertension_risk_status(user=Depends(require_roles("patient"))):
    return {"status": "unavailable", "risk_percentage": None,
            "reason": "No validated, population-appropriate longitudinal training dataset and external validation cohort are configured.",
            "required_before_release": ["documented target population", "validated outcome labels and prediction horizon", "patient-level temporal validation", "external validation", "calibration and subgroup performance"]}

@app.post("/api/patient/simulations")
def simulate(data: SimulationIn, user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user); weight, m = get_patient_data(db, p)
    if data.kind == "weight":
        if not weight: raise HTTPException(422, "Log a current weight before running this simulation")
        result = weight_projection(weight.weight_kg, data.daily_calorie_delta, data.days)
        result["baseline_weight_kg"] = weight.weight_kg; result["scenario_weight_kg"] = round(weight.weight_kg + result["estimated_change_kg"], 2)
    elif data.kind == "hypertension":
        result = {"scenario_only": True, "inputs": {"sodium_change_mg": data.sodium_change_mg, "activity_minutes_change": data.activity_minutes_change, "sleep_hours_change": data.sleep_hours_change}, "interpretation": "No individual BP change is calculated. Lifestyle effects vary and require evidence and clinician context.", "baseline_bp": None}
    else: raise HTTPException(422, "kind must be weight or hypertension")
    run = SimulationRun(patient_id=p.id, kind=data.kind, inputs=data.model_dump()); db.add(run); db.flush(); db.add(SimulationResult(simulation_id=run.id, result=result)); audit(db, user.id, "simulate", "simulation", run.id); db.commit(); return {"id": run.id, **result, "actual_health_records_modified": False}

@app.get("/api/patient/predictions")
def predictions(user=Depends(require_roles("patient")), db: Session = Depends(get_db)):
    p = patient_for_user(db, user)
    return {"hypertension_prevention": {"status": "unavailable", "reason": "No validated, population-appropriate longitudinal training dataset is configured. No risk percentage is generated."}, "blood_pressure_forecast": {"status": "insufficient_data", "reason": "Forecasts are disabled until adequate repeated measurements and a validated model are available."}, "weight": {"status": "scenario_only", "reason": "Use the transparent what-if calculator; it is not a validated prediction model."}}

@app.get("/api/patient/report.csv")
def patient_report_csv(user=Depends(require_roles("patient")), db: Session=Depends(get_db)):
    """Download the patient's own longitudinal logs as a portable CSV export."""
    p=patient_for_user(db,user); out=io.StringIO(); writer=csv.writer(out)
    writer.writerow(["record_type","timestamp","field_1","field_2","field_3","provenance"])
    for x in db.query(BPLog).filter_by(patient_id=p.id).order_by(BPLog.measured_at): writer.writerow(["blood_pressure",x.measured_at.isoformat(),x.systolic,x.diastolic,x.pulse,x.context])
    for x in db.query(WeightLog).filter_by(patient_id=p.id).order_by(WeightLog.measured_at): writer.writerow(["weight",x.measured_at.isoformat(),x.weight_kg,x.note,"", "user_recorded"])
    for x in db.query(FoodLog).filter_by(patient_id=p.id).order_by(FoodLog.logged_at): writer.writerow(["food",x.logged_at.isoformat(),x.food_name,x.quantity_g,x.calories,x.provenance])
    for x in db.query(ActivityLog).filter_by(patient_id=p.id).order_by(ActivityLog.logged_at): writer.writerow(["activity",x.logged_at.isoformat(),x.activity,x.minutes,x.steps,"user_recorded"])
    for x in db.query(SleepLog).filter_by(patient_id=p.id).order_by(SleepLog.logged_at): writer.writerow(["sleep",x.logged_at.isoformat(),x.hours,x.quality,"", "user_recorded"])
    for x in db.query(StressLog).filter_by(patient_id=p.id).order_by(StressLog.logged_at): writer.writerow(["stress",x.logged_at.isoformat(),x.level,x.note,"", "self_reported"])
    for x in db.query(MedicationAdherence).filter_by(patient_id=p.id).order_by(MedicationAdherence.logged_at): writer.writerow(["medication_adherence",x.logged_at.isoformat(),x.medication_id,x.taken,x.note,"self_reported"])
    out.seek(0)
    return StreamingResponse(iter([out.getvalue()]),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=health-twin-history.csv"})

@app.get("/api/patient/simulations")
def list_simulations(user=Depends(require_roles("patient")),db:Session=Depends(get_db)):
    p=patient_for_user(db,user); rows=db.query(SimulationRun).filter_by(patient_id=p.id).order_by(desc(SimulationRun.created_at)).limit(100).all(); result=[]
    for row in rows:
        res=db.query(SimulationResult).filter_by(simulation_id=row.id).first()
        result.append({"id":row.id,"kind":row.kind,"inputs":row.inputs,"result":res.result if res else {},"created_at":row.created_at.isoformat()})
    return result

@app.get("/api/patient/food/daily-summary")
def food_daily_summary(days:int=Query(30,ge=1,le=180),user=Depends(require_roles("patient")),db:Session=Depends(get_db)):
    p=patient_for_user(db,user); since=datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(days=days); rows=db.query(FoodLog).filter(FoodLog.patient_id==p.id,FoodLog.logged_at>=since).order_by(FoodLog.logged_at).all(); grouped={}
    for x in rows:
        key=x.logged_at.date().isoformat(); d=grouped.setdefault(key,{"date":key,"calories":0,"protein_g":0,"carbs_g":0,"fat_g":0,"fiber_g":0,"sodium_mg":0,"entries":0})
        for k,v in [("calories",x.calories),("protein_g",x.protein),("carbs_g",x.carbs),("fat_g",x.fat),("fiber_g",x.fiber),("sodium_mg",x.sodium_mg)]: d[k]+=v
        d["entries"]+=1
    return [{k:(round(v,1) if isinstance(v,float) else v) for k,v in d.items()} for d in grouped.values()]

# Doctor workflows: patient records are only visible after an explicit assignment.
@app.get("/api/doctor/patients")
def doctor_patients(user=Depends(require_roles("doctor")), db: Session = Depends(get_db)):
    rows = db.query(DoctorPatientAssignment).filter_by(doctor_user_id=user.id, active=True).all(); result=[]
    for a in rows:
        p=db.get(Patient,a.patient_id); u=db.get(User,p.user_id); w,m=get_patient_data(db,p); bp=db.query(BPLog).filter_by(patient_id=p.id).order_by(desc(BPLog.measured_at)).first()
        result.append({"patient_id":p.id,"name":u.full_name,"email":u.email,"weight_kg":w.weight_kg if w else None,"metrics":m,"latest_bp":{"systolic":bp.systolic,"diastolic":bp.diastolic} if bp else None})
    return result
@app.post("/api/admin/assignments")
def assign_patient(data: AssignmentIn, user=Depends(require_roles("admin")), db: Session = Depends(get_db)):
    if not db.get(Patient, data.patient_id): raise HTTPException(404, "Patient not found")
    doctor_id = data.doctor_user_id
    if not doctor_id: raise HTTPException(422, "doctor_user_id is required")
    doctor = db.get(User, doctor_id)
    if not doctor or doctor.role != "doctor": raise HTTPException(422, "Selected account is not a doctor")
    row = db.query(DoctorPatientAssignment).filter_by(doctor_user_id=doctor.id, patient_id=data.patient_id).first()
    if row: row.active = True
    else: db.add(DoctorPatientAssignment(doctor_user_id=doctor.id, patient_id=data.patient_id))
    audit(db, user.id, "assign", "patient", data.patient_id, {"doctor_user_id": doctor.id})
    db.commit()
    return {"message": "Patient assignment saved"}
@app.get("/api/doctor/patients/{patient_id}")
def doctor_patient_detail(patient_id:int,user=Depends(require_roles("doctor")),db:Session=Depends(get_db)):
    doctor_can_access(db,user,patient_id); p=db.get(Patient,patient_id); u=db.get(User,p.user_id); state=refresh_twin(db,p); db.commit()
    return {"patient":{"id":p.id,"name":u.full_name,"email":u.email,"pathway":p.pathway,"diagnosis_hypertension":p.diagnosis_hypertension},"twin":state,"bp_history":[{"systolic":x.systolic,"diastolic":x.diastolic,"date":x.measured_at.isoformat()} for x in db.query(BPLog).filter_by(patient_id=p.id).order_by(desc(BPLog.measured_at)).limit(50).all()],"weight_history":[{"weight_kg":x.weight_kg,"date":x.measured_at.isoformat()} for x in db.query(WeightLog).filter_by(patient_id=p.id).order_by(desc(WeightLog.measured_at)).limit(50).all()],"medications":[{"id":x.id,"name":x.name,"dose":x.dose,"schedule":x.schedule,"active":x.active} for x in db.query(Medication).filter_by(patient_id=p.id).all()],"recommendations":[{"id":x.id,"title":x.title,"instructions":x.instructions,"review_date":x.review_date.isoformat() if x.review_date else None} for x in db.query(DoctorRecommendation).filter_by(patient_id=p.id).order_by(desc(DoctorRecommendation.created_at)).all()],"clinical_observations":[{"kind":x.kind,"value":x.value,"unit":x.unit,"observed_at":x.observed_at.isoformat()} for x in db.query(ClinicalObservation).filter_by(patient_id=p.id).order_by(desc(ClinicalObservation.observed_at)).limit(50).all()],"activity_history":[{"activity":x.activity,"minutes":x.minutes,"steps":x.steps,"logged_at":x.logged_at.isoformat()} for x in db.query(ActivityLog).filter_by(patient_id=p.id).order_by(desc(ActivityLog.logged_at)).limit(60).all()],"sleep_history":[{"hours":x.hours,"quality":x.quality,"logged_at":x.logged_at.isoformat()} for x in db.query(SleepLog).filter_by(patient_id=p.id).order_by(desc(SleepLog.logged_at)).limit(60).all()],"stress_history":[{"level":x.level,"note":x.note,"logged_at":x.logged_at.isoformat()} for x in db.query(StressLog).filter_by(patient_id=p.id).order_by(desc(StressLog.logged_at)).limit(60).all()],"food_history":[{"food_name":x.food_name,"meal":x.meal,"quantity_g":x.quantity_g,"calories":x.calories,"sodium_mg":x.sodium_mg,"logged_at":x.logged_at.isoformat(),"provenance":x.provenance} for x in db.query(FoodLog).filter_by(patient_id=p.id).order_by(desc(FoodLog.logged_at)).limit(120).all()]}
@app.post("/api/doctor/observations")
def doctor_observation(data: ClinicalObservationIn, user=Depends(require_roles("doctor")), db: Session = Depends(get_db)):
    doctor_can_access(db, user, data.patient_id)
    row = ClinicalObservation(patient_id=data.patient_id, kind=data.kind, value=data.value, unit=data.unit, observed_at=data.observed_at or utcnow(), entered_by=user.id)
    db.add(row); db.flush(); audit(db, user.id, "create", "clinical_observation", row.id); db.commit()
    return {"id": row.id, "message": "Clinical observation saved"}

@app.post("/api/doctor/recommendations")
def doctor_recommend(data:RecommendationIn,user=Depends(require_roles("doctor")),db:Session=Depends(get_db)):
    doctor_can_access(db,user,data.patient_id); row=DoctorRecommendation(patient_id=data.patient_id,doctor_user_id=user.id,title=data.title,instructions=data.instructions,review_date=data.review_date); db.add(row); audit(db,user.id,"create","doctor_recommendation",data.patient_id); db.commit(); return {"id":row.id}
@app.get("/api/doctor/recommendations/{patient_id}")
def doctor_recommendations(patient_id:int,user=Depends(require_roles("doctor")),db:Session=Depends(get_db)):
    doctor_can_access(db,user,patient_id); return [{"id":x.id,"title":x.title,"instructions":x.instructions,"created_at":x.created_at.isoformat(),"review_date":x.review_date.isoformat() if x.review_date else None} for x in db.query(DoctorRecommendation).filter_by(patient_id=patient_id).order_by(desc(DoctorRecommendation.created_at)).all()]

@app.get("/api/doctor/diet-plans/{patient_id}")
def doctor_diet_plans(patient_id:int,user=Depends(require_roles("doctor")),db:Session=Depends(get_db)):
    doctor_can_access(db,user,patient_id)
    plans=db.query(DietPlan).filter_by(patient_id=patient_id).order_by(desc(DietPlan.generated_at)).all()
    result=[]
    for plan in plans:
        items=db.query(DietPlanItem).filter_by(plan_id=plan.id).all()
        result.append({"id":plan.id,"title":plan.title,"status":plan.status,"target_calories":plan.target_calories,"items":[{"meal":i.meal,"quantity_g":i.quantity_g,"food":db.get(Food,i.food_id).name if db.get(Food,i.food_id) else "Food unavailable"} for i in items]})
    return result

@app.post("/api/doctor/diet-plans/{plan_id}/review")
def doctor_review_diet_plan(plan_id:int,decision:str=Query(...,pattern="^(approve|request_changes|reject)$"),user=Depends(require_roles("doctor")),db:Session=Depends(get_db)):
    plan=db.get(DietPlan,plan_id)
    if not plan: raise HTTPException(404,"Diet plan not found")
    doctor_can_access(db,user,plan.patient_id)
    plan.status={"approve":"approved","request_changes":"changes_requested","reject":"rejected"}[decision]
    audit(db,user.id,"review_diet_plan", "diet_plan", plan.id,{"decision":decision})
    db.commit()
    return {"id":plan.id,"status":plan.status,"message":f"Diet plan {plan.status.replace('_',' ')}"}

# Admin-only platform operations.
@app.get("/api/admin/overview")
def admin_overview(user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    return {"users":db.query(User).count(),"patients":db.query(Patient).count(),"doctors":db.query(User).filter_by(role="doctor").count(),"foods":db.query(Food).count(),"predictions":db.query(Prediction).count(),"audit_events":db.query(AuditLog).count()}
@app.get("/api/admin/patients")
def admin_patients(user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    rows=db.query(Patient).all(); result=[]
    for p in rows:
        u=db.get(User,p.user_id); result.append({"patient_id":p.id,"user_id":u.id,"name":u.full_name,"email":u.email})
    return result
@app.get("/api/admin/users")
def admin_users(user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    return [{"id":u.id,"name":u.full_name,"email":u.email,"role":u.role,"active":u.is_active,"created_at":u.created_at.isoformat()} for u in db.query(User).order_by(desc(User.created_at)).limit(500).all()]
@app.post("/api/admin/users/{user_id}/role")
def admin_set_role(user_id:int,role:str=Query(...,pattern="^(patient|doctor|admin)$"),user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    target=db.get(User,user_id)
    if not target: raise HTTPException(404,"User not found")
    if target.id==user.id and role!="admin": raise HTTPException(400,"Cannot remove your own admin role")
    target.role=role
    doctor_profile = db.query(Doctor).filter_by(user_id=target.id).first()
    if role == "doctor" and not doctor_profile: db.add(Doctor(user_id=target.id))
    if role != "doctor" and doctor_profile: db.delete(doctor_profile)
    audit(db,user.id,"change_role","user",user_id,{"role":role}); db.commit(); return {"message":"Role updated"}
@app.get("/api/admin/audit-logs")
def admin_audit(user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    return [{"id":x.id,"actor_user_id":x.actor_user_id,"action":x.action,"resource":x.resource,"resource_id":x.resource_id,"created_at":x.created_at.isoformat()} for x in db.query(AuditLog).order_by(desc(AuditLog.created_at)).limit(200).all()]
@app.post("/api/admin/foods")
def admin_add_food(data:dict,user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    allowed={"name","category","serving_g","calories","protein","carbs","fat","fiber","sodium_mg","potassium_mg","preparation","source","quality","vegetarian"}
    if not isinstance(data.get("name"),str) or not data["name"].strip() or "calories" not in data: raise HTTPException(422,"name and calories are required")
    try:
        numeric={k:float(data.get(k,0) or 0) for k in ("serving_g","calories","protein","carbs","fat","fiber","sodium_mg")}
        if numeric["serving_g"] <= 0 or any(v < 0 for v in numeric.values()): raise ValueError()
        if data.get("potassium_mg") is not None and float(data["potassium_mg"]) < 0: raise ValueError()
    except (TypeError,ValueError): raise HTTPException(422,"Nutrient values must be non-negative numbers and serving_g must be positive")
    payload={k:v for k,v in data.items() if k in allowed}; payload["name"]=data["name"].strip()
    row=Food(**payload); db.add(row); db.flush(); audit(db,user.id,"create","food",row.id); db.commit(); return {"id":row.id}
@app.delete("/api/admin/foods/{food_id}")
def admin_delete_food(food_id:int,user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    row=db.get(Food,food_id)
    if not row: raise HTTPException(404,"Food not found")
    if db.query(FoodLog).filter_by(food_id=food_id).first() or db.query(DietPlanItem).filter_by(food_id=food_id).first():
        raise HTTPException(409,"Food is referenced by a food log or diet plan; archive/edit it instead of deleting")
    db.query(FoodNutrient).filter_by(food_id=food_id).delete(); audit(db,user.id,"delete","food",food_id); db.delete(row); db.commit(); return {"message":"Food item deleted"}

@app.post("/api/admin/model-versions/{model_id}/status")
def admin_model_status(model_id:int,status:str=Query(...,pattern="^(draft|exploratory_not_validated|retired)$"),user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    row=db.get(ModelVersion,model_id)
    if not row: raise HTTPException(404,"Model version not found")
    row.status=status; audit(db,user.id,"update_model_status","model_version",model_id,{"status":status}); db.commit()
    return {"id":row.id,"status":row.status,"message":"Model registry status updated; clinical validation cannot be asserted through this endpoint."}

@app.get("/api/admin/predictions")
def admin_predictions(user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    return [{"id":x.id,"patient_id":x.patient_id,"kind":x.kind,"status":x.status,"result":x.result,"created_at":x.created_at.isoformat()} for x in db.query(Prediction).order_by(desc(Prediction.created_at)).limit(500).all()]
@app.get("/api/admin/model-versions")
def admin_models(user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    return [{"id":x.id,"name":x.name,"version":x.version,"status":x.status,"metrics":x.metrics,"notes":x.notes} for x in db.query(ModelVersion).all()]

@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=422, content={"detail":str(exc)})
