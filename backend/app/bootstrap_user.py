import os
from app.core.database import Base, engine, SessionLocal
from app.core.security import hash_password
from app.models.entities import User, Doctor
Base.metadata.create_all(engine)
def main():
    email=os.environ.get("BOOTSTRAP_EMAIL"); password=os.environ.get("BOOTSTRAP_PASSWORD"); role=os.environ.get("BOOTSTRAP_ROLE","admin"); name=os.environ.get("BOOTSTRAP_NAME","Platform Admin")
    if not email or not password: raise SystemExit("Set BOOTSTRAP_EMAIL and BOOTSTRAP_PASSWORD before running")
    if role not in {"admin","doctor"}: raise SystemExit("Role must be admin or doctor")
    db=SessionLocal()
    try:
        if db.query(User).filter_by(email=email.lower()).first(): raise SystemExit("Account already exists")
        account=User(email=email.lower(),full_name=name,password_hash=hash_password(password),role=role); db.add(account); db.flush()
        if role == "doctor": db.add(Doctor(user_id=account.id))
        db.commit(); print(f"Created {role}: {email}")
    finally: db.close()
if __name__=="__main__": main()
