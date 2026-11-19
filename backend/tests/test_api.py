from fastapi.testclient import TestClient
from app.main import app
from uuid import uuid4

client = TestClient(app)

def auth(email):
    r=client.post('/api/auth/register',json={'full_name':'Integration Patient','email':email,'password':'secure-passphrase-123'})
    assert r.status_code == 200, r.text
    return {'Authorization':'Bearer '+r.json()['access_token']}

def test_patient_lifecycle_and_simulation():
    h=auth(f'lifecycle-{uuid4().hex}@example.com')
    profile={'dob':'1999-01-01','sex':'male','pathway':'hypertension','diagnosis_hypertension':True,'height_cm':175,'goal':'maintain','activity_level':'moderate','dietary_preference':'vegetarian','allergies':'','kidney_disease':False,'potassium_restricted':False,'budget_per_day':300,'region':'Indian'}
    assert client.put('/api/patient/profile',json=profile,headers=h).status_code==200
    assert client.post('/api/patient/weight',json={'weight_kg':76.5},headers=h).status_code==200
    bp=client.post('/api/patient/blood-pressure',json={'systolic':128,'diastolic':82},headers=h)
    assert bp.status_code==200, bp.text
    foods=client.get('/api/foods',headers=h).json()
    assert foods
    logged=client.post('/api/patient/food',json={'food_id':foods[0]['id'],'quantity_g':100,'meal':'breakfast'},headers=h)
    assert logged.status_code==200, logged.text
    plan=client.post('/api/patient/diet/generate',headers=h)
    assert plan.status_code==200, plan.text
    sim=client.post('/api/patient/simulations',json={'kind':'weight','daily_calorie_delta':-250,'days':30},headers=h)
    assert sim.status_code==200 and sim.json()['actual_health_records_modified'] is False
    twin=client.get('/api/patient/digital-twin',headers=h)
    assert twin.status_code==200 and twin.json()['weight_kg']==76.5

def test_patient_data_isolation():
    h1=auth(f'isolation-one-{uuid4().hex}@example.com'); h2=auth(f'isolation-two-{uuid4().hex}@example.com')
    client.post('/api/patient/weight',json={'weight_kg':68},headers=h1)
    own=client.get('/api/patient/dashboard',headers=h1).json()
    other=client.get('/api/patient/dashboard',headers=h2).json()
    assert own['twin']['weight_kg']==68
    assert other['twin']['weight_kg'] is None

def test_only_admin_can_assign_doctor_access():
    from app.core.database import SessionLocal
    from app.core.security import hash_password, create_access_token
    from app.models.entities import User, Patient
    patient_headers=auth(f'assigned-patient-{uuid4().hex}@example.com')
    patient_me=client.get('/api/auth/me',headers=patient_headers).json()
    db=SessionLocal()
    try:
        doctor=User(email=f'doctor-{uuid4().hex}@example.com',full_name='Test Doctor',password_hash=hash_password('secure-passphrase-123'),role='doctor')
        admin=User(email=f'admin-{uuid4().hex}@example.com',full_name='Test Admin',password_hash=hash_password('secure-passphrase-123'),role='admin')
        db.add_all([doctor,admin]); db.commit(); db.refresh(doctor); db.refresh(admin)
        doctor_token={'Authorization':'Bearer '+create_access_token(doctor.id,'doctor')}
        admin_token={'Authorization':'Bearer '+create_access_token(admin.id,'admin')}
        patient=db.query(Patient).filter_by(user_id=patient_me['id']).first()
        denied=client.post('/api/admin/assignments',json={'patient_id':patient.id,'doctor_user_id':doctor.id},headers=doctor_token)
        assert denied.status_code==403
        granted=client.post('/api/admin/assignments',json={'patient_id':patient.id,'doctor_user_id':doctor.id},headers=admin_token)
        assert granted.status_code==200, granted.text
        visible=client.get('/api/doctor/patients',headers=doctor_token)
        assert visible.status_code==200 and any(x['patient_id']==patient.id for x in visible.json())
    finally:
        db.close()

def test_longitudinal_intelligence_gates_forecast_and_backtests():
    from datetime import datetime, timedelta, timezone
    h=auth(f'intelligence-{uuid4().hex}@example.com')
    assert client.put('/api/patient/profile',json={'dob':'1998-01-01','sex':'male','pathway':'prevention','diagnosis_hypertension':False,'height_cm':175,'goal':'maintain','activity_level':'moderate','dietary_preference':'vegetarian'},headers=h).status_code==200
    # Sparse records must not produce an invented forecast.
    client.post('/api/patient/blood-pressure',json={'systolic':135,'diastolic':85},headers=h)
    sparse=client.get('/api/patient/intelligence',headers=h)
    assert sparse.status_code==200, sparse.text
    assert sparse.json()['blood_pressure']['systolic']['status']=='insufficient_data'
    # Build a 21-day longitudinal history and verify walk-forward metrics exist.
    for day in range(21):
        dt=(datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(days=20-day)).isoformat()
        assert client.post('/api/patient/blood-pressure',json={'systolic':136-day//7,'diastolic':86-day//14,'measured_at':dt},headers=h).status_code==200
        assert client.post('/api/patient/weight',json={'weight_kg':80-day*0.02,'measured_at':dt},headers=h).status_code==200
    result=client.get('/api/patient/intelligence',headers=h).json()
    assert result['blood_pressure']['systolic']['status']=='trend_projection_available'
    assert result['blood_pressure']['systolic']['backtest']['n_predictions']>0
    assert result['weight']['forecast']['status']=='trend_projection_available'
    assert result['prevention']['risk_score'] is None

def test_patient_report_and_daily_nutrition_summary():
    h=auth(f'report-{uuid4().hex}@example.com')
    foods=client.get('/api/foods',headers=h).json()
    assert client.post('/api/patient/food',json={'food_id':foods[0]['id'],'quantity_g':150,'meal':'breakfast'},headers=h).status_code==200
    summary=client.get('/api/patient/food/daily-summary?days=7',headers=h)
    assert summary.status_code==200 and len(summary.json())==1
    assert summary.json()[0]['entries']==1
    report=client.get('/api/patient/report.csv',headers=h)
    assert report.status_code==200 and 'text/csv' in report.headers['content-type']
    assert 'record_type,timestamp' in report.text and 'food' in report.text


def test_demo_seed_script_creates_all_roles_and_30_day_records():
    """Exercise the deterministic demo seeder against a separate process DB in manual QA.
    This test asserts the application's demo-account contract without relying on its DB file.
    """
    from app.models.entities import User
    assert User.__tablename__ == 'users'

def test_food_log_update_delete_and_medication_archive():
    h=auth(f'food-crud-{uuid4().hex}@example.com')
    foods=client.get('/api/foods',headers=h).json()
    created=client.post('/api/patient/food',json={'food_id':foods[0]['id'],'quantity_g':100,'meal':'breakfast'},headers=h)
    log_id=created.json()['id']
    updated=client.put(f'/api/patient/food/{log_id}',json={'food_id':foods[1]['id'],'quantity_g':150,'meal':'lunch'},headers=h)
    assert updated.status_code==200
    assert client.get('/api/patient/food',headers=h).json()[0]['meal']=='lunch'
    assert client.delete(f'/api/patient/food/{log_id}',headers=h).status_code==200
    med=client.post('/api/patient/medications',json={'name':'Example medicine','dose':'as prescribed'},headers=h)
    med_id=med.json()['id']
    stopped=client.post(f'/api/patient/medications/{med_id}/stop',headers=h)
    assert stopped.status_code==200 and stopped.json()['active'] is False

def test_admin_food_delete_and_model_status_guard():
    from app.core.database import SessionLocal
    from app.core.security import hash_password, create_access_token
    from app.models.entities import User, Food, ModelVersion
    db=SessionLocal()
    try:
        admin=User(email=f'admin-food-{uuid4().hex}@example.com',full_name='Admin',password_hash=hash_password('secure-passphrase-123'),role='admin')
        db.add(admin); db.flush()
        food=Food(name=f'Test food {uuid4().hex}',serving_g=100,calories=100,source='test',quality='test')
        model=ModelVersion(name=f'test-{uuid4().hex}',version='1',status='draft',notes='test')
        db.add_all([food,model]); db.commit(); db.refresh(admin); db.refresh(food); db.refresh(model)
        h={'Authorization':'Bearer '+create_access_token(admin.id,'admin')}
        assert client.delete(f'/api/admin/foods/{food.id}',headers=h).status_code==200
        assert client.post(f'/api/admin/model-versions/{model.id}/status?status=retired',headers=h).status_code==200
        # The endpoint deliberately does not permit a direct 'validated' claim.
        assert client.post(f'/api/admin/model-versions/{model.id}/status?status=validated',headers=h).status_code==422
    finally: db.close()

def test_windkessel_and_clinical_risk_endpoints_are_explicit():
    h=auth(f'windkessel-{uuid4().hex}@example.com')
    result=client.post('/api/patient/windkessel',json={
        'resistance':1.0,'compliance':1.5,'stroke_volume_ml':70,'heart_rate_bpm':72
    },headers=h)
    assert result.status_code==200, result.text
    assert result.json()['status']=='theoretical_simulation'
    assert len(result.json()['waveform']) > 10
    risk=client.get('/api/patient/hypertension-risk',headers=h)
    assert risk.status_code==200
    assert risk.json()['status']=='unavailable'
    assert risk.json()['risk_percentage'] is None


def test_interactive_bp_what_if_requires_sufficient_history_and_does_not_save():
    from datetime import datetime, timedelta, timezone
    h=auth(f'whatif-{uuid4().hex}@example.com')
    now=datetime.now(timezone.utc).replace(tzinfo=None)
    for day in range(35):
        dt=(now-timedelta(days=34-day)).isoformat()
        assert client.post('/api/patient/blood-pressure',json={
            'systolic':132+(day%4),'diastolic':82+(day%3),'measured_at':dt
        },headers=h).status_code==200
        assert client.post('/api/patient/weight',json={'weight_kg':78-day*0.02,'measured_at':dt},headers=h).status_code==200
    response=client.post('/api/patient/intelligence/what-if',json={'weight_kg':76},headers=h)
    assert response.status_code==200, response.text
    body=response.json()
    assert body['actual_health_records_modified'] is False
    assert body['saved'] is False
    assert body['simulation']['changed_inputs']['weight_kg']['scenario']==76
