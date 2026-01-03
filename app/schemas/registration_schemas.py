from datetime import datetime, date
from typing import Optional, Any, Dict
from enum import Enum
from pydantic import BaseModel, EmailStr, Field


class Gender(str, Enum):
    male = "male"
    female = "female"
    other = "other"


# --------------------------------------------
# REGISTRATION CREATION (USER REGISTERS FOR COURSE)
# --------------------------------------------
class RegistrationCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    sur_name: Optional[str] = Field(None, max_length=100)
    dob: date
    gender: Optional[Gender] = None
    father_name: Optional[str] = Field(None, max_length=100)

    email: EmailStr
    mobile: str = Field(..., min_length=10, max_length=15)

    college_name: Optional[str] = Field(None, max_length=200)
    branch: Optional[str] = Field(None, max_length=100)

    # IMPORTANT: User selects a COURSE
    course_name: str = Field(..., min_length=2, max_length=200)


# --------------------------------------------
# PAYMENT VERIFICATION (SUCCESS)
# --------------------------------------------
class PaymentVerifyRequest(BaseModel):
    razorpay_order_id: str = Field(..., min_length=10)
    razorpay_payment_id: str = Field(..., min_length=10)
    razorpay_signature: str = Field(..., min_length=20)


# --------------------------------------------
# PAYMENT FAILED SCHEMA
# --------------------------------------------
class PaymentFailedRequest(BaseModel):
    registration_id: Optional[int] = None

    razorpay_order_id: Optional[str] = None
    razorpay_payment_id: Optional[str] = None

    code: Optional[str] = None
    reason: Optional[str] = None
    description: Optional[str] = None
    source: Optional[str] = None
    step: Optional[str] = None


# --------------------------------------------
# REGISTRATION OUTPUT
# --------------------------------------------
class RegistrationOut(BaseModel):
    id: int
    registration_id: Optional[str] = None         # <- added to match model
    full_name: str
    sur_name: Optional[str] = None
    dob: Optional[date] = None
    gender: Optional[Gender] = None               # changed to Optional[Gender]
    father_name: Optional[str] = None

    email: str
    mobile: str
    college_name: Optional[str] = None
    branch: Optional[str] = None

    course_id: str

    payment_status: str
    razorpay_order_id: Optional[str] = None
    razorpay_payment_id: Optional[str] = None
    payment_date: Optional[datetime] = None

    # NEW: view failure data
    payment_failed_fields: Optional[Dict[str, Any]] = None

    # NEW: receipt file path (S3 URL)
    receipt_file_path: Optional[str] = None

    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# --------------------------------------------
# COURSE CREATE SCHEMA
# --------------------------------------------
class CourseCreate(BaseModel):
    course_name: str
    price: float


# --------------------------------------------
# COURSE OUTPUT
# --------------------------------------------
class CourseResponse(BaseModel):
    course_id: str
    course_name: str
    price: float

    class Config:
        from_attributes = True

class RegistrationSimpleResponse(BaseModel):
    id: int
    registration_id: str
    message: str
