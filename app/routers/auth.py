from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
from datetime import datetime, timedelta
import os
import re
from jose import jwt
from dotenv import load_dotenv

from app.database import get_db
from app.models.users import User
from app.utils.security import hash_password, verify_password

load_dotenv()

router = APIRouter(prefix="/superadmin", tags=["Superadmin"])

# Strip quotes if present
SECRET_KEY = os.getenv("SECRET_KEY", "TEST_SECRET_KEY").strip('"').strip("'")
JWT_ALGORITHM = "HS256"


# ---------------------------
# Helpers
# ---------------------------

def validate_password_rules(password: str):
    if len(password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    if not re.search(r"[A-Z]", password):
        raise HTTPException(400, "Password must contain uppercase")
    if not re.search(r"[a-z]", password):
        raise HTTPException(400, "Password must contain lowercase")
    if not re.search(r"\d", password):
        raise HTTPException(400, "Password must contain digit")
    if not re.search(r"[!@#$%^&*]", password):
        raise HTTPException(400, "Password must contain special character")


def generate_employee_id(db: Session) -> str:
    last = db.query(User.employee_id).order_by(User.employee_id.desc()).first()

    if not last:
        return "EMP0001"

    try:
        num = int(last[0][3:]) + 1
    except:
        return "EMP0001"

    return f"EMP{num:04d}"


# ---------------------------
# Schemas
# ---------------------------

class SuperadminRegister(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    password: str
    secret_key: str


class SuperadminLogin(BaseModel):
    email: EmailStr
    password: str


# ---------------------------
# REGISTER SUPERADMIN
# ---------------------------



@router.post("/register")
def register_superadmin(data: SuperadminRegister, db: Session = Depends(get_db)):

    SUPERADMIN_SECRET = os.getenv("SUPERADMIN_SECRET", "").strip('"').strip("'")
    print("Loaded SUPERADMIN_SECRET:", repr(SUPERADMIN_SECRET))

    if data.secret_key != SUPERADMIN_SECRET:
        raise HTTPException(403, "Invalid secret key")

    # Ensure only ONE superadmin exists
    existing_superadmin = db.query(User).filter(User.role_name == "superadmin").first()
    if existing_superadmin:
        raise HTTPException(400, "Superadmin already exists")

    validate_password_rules(data.password)

    employee_id = generate_employee_id(db)

    user = User(
        employee_id=employee_id,
        first_name=data.first_name,
        last_name=data.last_name,
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        role_name="superadmin",
    )

    db.add(user)
    db.commit()

    return {
        "message": "Superadmin registered successfully",
        "employee_id": employee_id
    }


# ---------------------------
# LOGIN SUPERADMIN
# ---------------------------

@router.post("/login")
def login_superadmin(payload: SuperadminLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")

    if user.role_name != "superadmin":
        raise HTTPException(403, "Access denied. Not a superadmin.")

    token = jwt.encode(
        {
            "sub": user.employee_id,
            "role": user.role_name,
            "exp": datetime.utcnow() + timedelta(hours=12)
        },
        SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )

    return {
        "message": "Login success",
        "access_token": token,
        "token_type": "bearer",
        "role": user.role_name
    }


