from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import decode_token
from app.models.entities import User, Patient, DoctorPatientAssignment

bearer = HTTPBearer(auto_error=False)
def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)):
    if not credentials: raise HTTPException(401, "Authentication required")
    try: payload = decode_token(credentials.credentials); user_id = int(payload["sub"])
    except Exception: raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, user_id)
    if not user or not user.is_active: raise HTTPException(401, "Inactive account")
    return user

def require_roles(*roles):
    def checker(user: User = Depends(current_user)):
        if user.role not in roles: raise HTTPException(403, "Insufficient permissions")
        return user
    return checker

def patient_for_user(db: Session, user: User):
    patient = db.query(Patient).filter(Patient.user_id == user.id).first()
    if not patient: raise HTTPException(404, "Patient profile not found")
    return patient

def doctor_can_access(db: Session, doctor: User, patient_id: int):
    ok = db.query(DoctorPatientAssignment).filter_by(doctor_user_id=doctor.id, patient_id=patient_id, active=True).first()
    if not ok: raise HTTPException(403, "Patient is not assigned to this doctor")
