from datetime import datetime, timedelta
from typing import Optional, Dict, Any

import os
from jose import jwt, JWTError, ExpiredSignatureError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session  # Assuming SQLAlchemy is used

from app.database import SessionLocal

# -----------------------------
# CONFIGURATION
# -----------------------------
SECRET_KEY = os.getenv("SECRET_KEY", "CHANGE_THIS_SECRET_KEY_IN_PRODUCTION")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/token")


# -----------------------------
# PASSWORD HASHING
# -----------------------------
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against the hashed password."""
    return pwd_context.verify(plain_password, hashed_password)


def hash_password(password: str) -> str:
    """Return hashed password."""
    return pwd_context.hash(password)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()



# -----------------------------
# CREATE ACCESS TOKEN
# -----------------------------
def create_access_token(
        data: Dict[str, Any],
        expires_delta: Optional[timedelta] = None
) -> str:
    """
    Generate JWT token.

    Expected payload structure:
        {
            "sub": "EMP0001",
            "role": "superadmin"
        }
    """
    to_encode = data.copy()
    expire = datetime.utcnow() + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


# -----------------------------
# DECODE TOKEN
# -----------------------------
def decode_access_token(token: str) -> Dict[str, Any]:
    """
    Decode JWT token and return payload.
    Raises HTTPException on errors.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


# -----------------------------
# SUPERADMIN ACCESS GUARD
# -----------------------------
def superadmin_required(
        db: Session = Depends(get_db),
        token: str = Depends(oauth2_scheme)
):
    """
    Ensures:
      ✔ Token provided
      ✔ Token valid
      ✔ role == "superadmin"
    """
    payload = decode_access_token(token)

    role = payload.get("role")
    if not role:
        raise HTTPException(status_code=403, detail="Role missing in token")

    if role.lower() != "superadmin":
        raise HTTPException(status_code=403, detail="Superadmin access required")

    return True
