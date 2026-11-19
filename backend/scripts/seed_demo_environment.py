"""Seed a complete, repeatable demo environment with all three roles and 30 days.

All patient measurements and clinical records created here are synthetic. They are
for software demonstrations only and must never be represented as clinical evidence.
Run: python -m scripts.seed_demo_environment
Optional: DEMO_RESET=1 python -m scripts.seed_demo_environment
"""
import os, math, random
from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session
from app.core.database import Base, engine, SessionLocal
from app.core.security import hash_password
from app.models.entities import (
    User, Patient, PatientProfile, Doctor, DoctorPatientAssignment, BPLog,
    WeightLog, Food, FoodLog, ActivityLog, SleepLog, StressLog, Medication,
    MedicationAdherence, ClinicalObservation, DoctorRecommendation, DietPlan,
    DietPlanItem, ModelVersion, AuditLog, DigitalTwinState,
)

Base.metadata.create_all(bind=engine)
RNG = random.Random(20261119)
PASSWORD = os.getenv('DEMO_PASSWORD', 'DemoOnly@123456')
ACCOUNTS = {
    'admin': ('admin@healthtwin.demo', 'Aarav Sharma'),
    'doctor': ('doctor@healthtwin.demo', 'Dr. Meera Iyer'),
    'patient': ('patient@healthtwin.demo', 'Rohan Kulkarni'),
}
FOODS = [
    ('Poha with vegetables','breakfast',100,160,3.2,26,4.5,2.2,280,110,True),
    ('Idli, plain','breakfast',100,130,4,28,0.5,1.5,300,45,True),
    ('Whole wheat roti','cereal',100,297,9.8,58,1.7,9.0,5,250,True),
    ('Cooked rice','cereal',100,130,2.7,28,0.3,0.4,2,35,True),
    ('Moong dal, cooked','pulse',100,105,7,19,0.4,7.6,5,266,True),
    ('Chana, cooked','pulse',100,164,8.9,27,2.6,7.6,24,291,True),
    ('Palak, cooked','vegetable',100,23,3,3.8,0.3,2.4,70,466,True),
    ('Lauki, cooked','vegetable',100,15,0.6,3.7,0.1,1.2,2,150,True),
    ('Guava','fruit',100,68,2.6,14.3,1,5.4,2,417,True),
    ('Plain curd','dairy',100,61,3.5,4.7,3.3,0,46,155,True),
    ('Boiled egg','protein',100,155,13,1.1,11,0,124,126,False),
    ('Unsalted peanuts','snack',100,567,25.8,16.1,49.2,8.5,18,705,True),
]

def get_or_create_user(db, role):
    email, name = ACCOUNTS[role]
    user = db.query(User).filter_by(email=email).first()
    if not user:
        user = User(email=email, full_name=name, password_hash=hash_password(PASSWORD), role=role, is_active=True)
        db.add(user); db.flush()
    else:
        user.full_name=name; user.role=role; user.is_active=True
        user.password_hash=hash_password(PASSWORD)
    return user

def seed():
    db: Session = SessionLocal()
    try:
        reset = os.getenv('DEMO_RESET', '0') == '1'
        if reset:
            patient_user = db.query(User).filter_by(email=ACCOUNTS['patient'][0]).first()
            if patient_user:
                patient = db.query(Patient).filter_by(user_id=patient_user.id).first()
                if patient:
                    for model in [DigitalTwinState, DietPlanItem, DietPlan, DoctorRecommendation, ClinicalObservation, MedicationAdherence, Medication, StressLog, SleepLog, ActivityLog, FoodLog, WeightLog, BPLog, DoctorPatientAssignment, PatientProfile, Patient]:
                        if model is DoctorPatientAssignment: db.query(model).filter_by(patient_id=patient.id).delete()
                        elif hasattr(model, 'patient_id'): db.query(model).filter_by(patient_id=patient.id).delete()
                        elif model is PatientProfile: db.query(model).filter_by(patient_id=patient.id).delete()
                    db.delete(patient)
                db.delete(patient_user)
            # Keep admin/doctor identities because audit and clinical records may
            # reference them; only the dedicated synthetic patient is reset.
            db.commit()

        admin = get_or_create_user(db,'admin')
        doctor_user = get_or_create_user(db,'doctor')
        patient_user = get_or_create_user(db,'patient')
        doctor = db.query(Doctor).filter_by(user_id=doctor_user.id).first()
        if not doctor:
            doctor=Doctor(user_id=doctor_user.id); db.add(doctor)
        doctor.specialty='Internal Medicine'; doctor.registration_number='DEMO-MCI-0001'; doctor.organization='HealthTwin Demo Clinic'
        patient = db.query(Patient).filter_by(user_id=patient_user.id).first()
        if not patient:
            patient=Patient(user_id=patient_user.id); db.add(patient); db.flush()
        patient.dob=date(1988,5,14); patient.sex='male'; patient.pathway='hypertension'; patient.diagnosis_hypertension=True
        patient.height_cm=172; patient.goal='improve_fitness'; patient.activity_level='light'; patient.dietary_preference='vegetarian'
        patient.allergies='None reported in synthetic demo'; patient.kidney_disease=False; patient.potassium_restricted=False
        patient.budget_per_day=220; patient.region='Maharashtra, Central India'; patient.doctor_target_systolic=130; patient.doctor_target_diastolic=80
        profile=db.query(PatientProfile).filter_by(patient_id=patient.id).first()
        if not profile: profile=PatientProfile(patient_id=patient.id); db.add(profile)
        profile.timezone='Asia/Kolkata'; profile.consent_version='synthetic-demo-consent-v1'; profile.consented_at=datetime.now()
        assignment=db.query(DoctorPatientAssignment).filter_by(doctor_user_id=doctor_user.id,patient_id=patient.id).first()
        if not assignment: db.add(DoctorPatientAssignment(doctor_user_id=doctor_user.id,patient_id=patient.id,active=True))
        else: assignment.active=True
        # Ensure a clearly labelled local demo catalogue; never claim it is IFCT.
        food_rows=[]
        for name,cat,serv,cal,pro,carb,fat,fiber,sod,pot,veg in FOODS:
            f=db.query(Food).filter_by(name=name).first()
            if not f:
                f=Food(name=name,category=cat,serving_g=serv,calories=cal,protein=pro,carbs=carb,fat=fat,fiber=fiber,sodium_mg=sod,potassium_mg=pot,source='Synthetic demo estimate; NOT NIN/IFCT data',quality='demo_estimate',vegetarian=veg)
                db.add(f); db.flush()
            food_rows.append(f)
        med=db.query(Medication).filter_by(patient_id=patient.id,name='Demo medication record').first()
        if not med:
            med=Medication(patient_id=patient.id,name='Demo medication record',dose='Example only — follow actual prescription',schedule='Daily (synthetic)',prescribed_by='Dr. Meera Iyer (demo)'); db.add(med); db.flush()
        # Avoid duplicate day rows on repeat; clear existing demo patient's 30-day timeline.
        for model in [MedicationAdherence, StressLog, SleepLog, ActivityLog, FoodLog, WeightLog, BPLog]:
            db.query(model).filter_by(patient_id=patient.id).delete()
        today=datetime.now().replace(hour=7,minute=30,second=0,microsecond=0)
        start=today-timedelta(days=29)
        for i in range(30):
            day=start+timedelta(days=i); phase=i/29
            sodium=2500-550*phase+RNG.uniform(-120,120)
            active=max(10,round(18+22*phase+7*math.sin(i*.43)+RNG.uniform(-2,2)))
            sleep=max(5.1,min(8.1,5.8+1.1*phase+.2*math.sin(i*.5)))
            stress=max(2,min(9,round(7-3*phase+math.sin(i*.37))))
            taken=(i%7 not in (2,))
            # 2 readings/day for useful within-day timeline, both synthetic.
            for hour,offset in [(7,0),(19,2)]:
                sbp=round(137-5*phase+offset+2*math.sin(i*.7)+RNG.gauss(0,2))
                dbp=round(86-3*phase+offset*.4+math.sin(i*.6)+RNG.gauss(0,1.5))
                db.add(BPLog(patient_id=patient.id,systolic=sbp,diastolic=dbp,pulse=72+RNG.randint(-5,6),measured_at=day.replace(hour=hour),context='synthetic_demo',note='SYNTHETIC DEMO ONLY — not a real reading'))
            db.add(WeightLog(patient_id=patient.id,weight_kg=round(86-.7*phase+RNG.uniform(-.12,.12),2),measured_at=day.replace(hour=7),note='SYNTHETIC DEMO ONLY'))
            db.add(ActivityLog(patient_id=patient.id,activity='Walking',minutes=active,steps=2000+active*90,logged_at=day.replace(hour=18),))
            db.add(SleepLog(patient_id=patient.id,hours=round(sleep,1),quality='synthetic demo',logged_at=day.replace(hour=6)))
            db.add(StressLog(patient_id=patient.id,level=stress,note='Synthetic self-report',logged_at=day.replace(hour=20)))
            db.add(MedicationAdherence(patient_id=patient.id,medication_id=med.id,taken=taken,logged_at=day.replace(hour=9),note='Synthetic adherence record'))
            meal_defs=[('breakfast',food_rows[0],160),('lunch',food_rows[4],180),('snack',food_rows[8],120),('dinner',food_rows[2],100)]
            for meal,food,qty in meal_defs:
                factor=qty/food.serving_g
                db.add(FoodLog(patient_id=patient.id,food_id=food.id,food_name=food.name,meal=meal,quantity_g=qty,
                    calories=food.calories*factor,protein=food.protein*factor,carbs=food.carbs*factor,fat=food.fat*factor,
                    fiber=food.fiber*factor,sodium_mg=food.sodium_mg*factor,logged_at=day.replace(hour={'breakfast':8,'lunch':13,'snack':17,'dinner':20}[meal]),provenance='demo_estimate'))
        # Add clinically authored demo artifacts, explicitly labelled.
        if not db.query(ClinicalObservation).filter_by(patient_id=patient.id,kind='Demo baseline note').first():
            db.add(ClinicalObservation(patient_id=patient.id,kind='Demo baseline note',value='Synthetic example record only; verify all clinical information in real use.',unit='',entered_by=doctor_user.id))
        if not db.query(DoctorRecommendation).filter_by(patient_id=patient.id,title='Demo follow-up').first():
            db.add(DoctorRecommendation(patient_id=patient.id,doctor_user_id=doctor_user.id,title='Demo follow-up',instructions='Review the recorded trend and discuss any persistent elevated readings with the treating clinician. Synthetic demo only.',review_date=date.today()+timedelta(days=7)))
        model=db.query(ModelVersion).filter_by(name='local-multisignal-exploratory').first()
        if not model:
            db.add(ModelVersion(name='local-multisignal-exploratory',version='1.0.0',status='exploratory_not_validated',metrics={},notes='Local exploratory baseline; not clinically validated. Synthetic demo records are excluded from clinical validation.'))
        db.add(AuditLog(actor_user_id=admin.id,action='seed_demo_environment',resource='demo_dataset',resource_id=str(patient.id),detail={'days':30,'synthetic':True}))
        db.commit()
        print('Demo environment ready. All passwords are identical for demo accounts.')
        for role,(email,_) in ACCOUNTS.items(): print(f'{role}: {email} / {PASSWORD}')
        print(f'Patient: {patient_user.full_name}; 30 days; 60 BP readings; 30 weights; 120 food logs; 30 each activity/sleep/stress/adherence.')
        print('All generated patient records are synthetic and must not be used as clinical evidence.')
    finally: db.close()

if __name__=='__main__': seed()
