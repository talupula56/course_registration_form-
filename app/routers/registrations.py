# app/routers/registrations.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError as SAIntegrityError

from app.utils.email_sender import send_email

import logging
from app.database import get_db
from app.models.registration_models import Registration
from app.models.users import Course
from app.schemas.registration_schemas import RegistrationCreate, RegistrationOut, RegistrationSimpleResponse, CourseResponse
from app.payment import razorpay_client
from app.config import settings
from app.utils.security import superadmin_required

router = APIRouter(prefix="/registrations", tags=["Registrations"])

logger = logging.getLogger(__name__)


# -------------------------------------------------------------------------
# CREATE REGISTRATION — Accepts course_name but stores course_id
# -------------------------------------------------------------------------
@router.post("", response_model=RegistrationSimpleResponse, status_code=status.HTTP_201_CREATED)

def create_registration(payload: RegistrationCreate, db: Session = Depends(get_db)):

    # Normalize email (avoid duplicates caused by case/whitespace)
    email_norm = payload.email.strip().lower()

    # --------------------------------------------------------
    # Find course using course_name instead of course_id
    # --------------------------------------------------------
    course = db.execute(
        select(Course).where(Course.course_name == payload.course_name.strip())
    ).scalar_one_or_none()

    if not course:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Course '{payload.course_name}' not found."
        )

    # --------------------------------------------------------
    # Duplicate check: same email + same course_id should NOT be allowed
    # --------------------------------------------------------
    duplicate = db.execute(
        select(Registration).where(
            Registration.email == email_norm,
            Registration.course_id == course.course_id
        )
    ).scalar_one_or_none()

    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email is already registered for this course."
        )

    # --------------------------------------------------------
    # Create registration but store ONLY course_id
    # --------------------------------------------------------
    # store gender as string if enum provided
    gender_value = None
    if payload.gender is not None:
        # if payload.gender is Enum, use .value; if it's a str, use as-is
        gender_value = getattr(payload.gender, "value", payload.gender)

    reg = Registration(
        full_name=payload.full_name,
        sur_name=payload.sur_name,
        dob=payload.dob,
        gender=gender_value,
        father_name=payload.father_name,
        email=email_norm,                # store normalized email
        mobile=payload.mobile,
        college_name=payload.college_name,
        branch=payload.branch,
        course_id=course.course_id,       # <-- Store ID only
    )

    db.add(reg)
    try:
        db.commit()
    except SAIntegrityError:
        # Safety-net for race conditions (ensure you add DB UniqueConstraint(email, course_id))
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This email is already registered for this course."
        )
    except Exception:
        db.rollback()
        logger.exception("Failed to commit registration")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Internal server error")

    # reg.id is available now
    db.refresh(reg)

    # --------------------------------------------------------
    # Generate registration_id like SecurReg001 using DB PK
    # --------------------------------------------------------
    reg_code = f"SecurReg{reg.id:03d}"

    # Persist registration_id if model/table contains the column
    if "registration_id" in Registration.__table__.columns.keys():
        try:
            reg.registration_id = reg_code
            db.add(reg)
            db.commit()
            db.refresh(reg)
        except SAIntegrityError:
            db.rollback()
            logger.exception("IntegrityError while saving registration_id for reg_id=%s", reg.id)
            # fallback: attach value to instance (not persisted)
            reg.registration_id = reg_code
        except Exception:
            db.rollback()
            logger.exception("Failed to persist registration_id for reg_id=%s", reg.id)
            reg.registration_id = reg_code
    else:
        # attach to instance so response includes it (not persisted)
        reg.registration_id = reg_code

    # --------------------------------------------------------
    # Send professional registration email (fail-safe: log errors but do not break response)
    # --------------------------------------------------------
    body_html = f"""
        <h2>Registration Successful</h2>
        <p>Hello <strong>{reg.full_name}</strong>,</p>
        <p>You have successfully registered for the course:</p>

        <ul>
            <li><strong>Course Name:</strong> {course.course_name}</li>
            <li><strong>Course ID:</strong> {course.course_id}</li>
            <li><strong>Course Price:</strong> ₹{course.price:.2f}</li>
            <li><strong>Registration ID:</strong> {reg.registration_id}</li>
        </ul>

        <p>Proceed with payment to confirm your enrollment.</p>
        <p>Thank you,<br><strong>SecurXpert Technologies</strong></p>
    """

    try:
        send_email(
            to_email=reg.email,
            subject="Registration Successful - Course Enrollment",
            text=f"Hi {reg.full_name}, you registered for {course.course_name}.",
            html=body_html,
        )
    except Exception as e:
        # Log email failures but do not fail the API (registration is already saved)
        logger.exception("Failed to send registration email for reg_id=%s: %s", reg.id, e)

    return {
        "id": reg.id,
        "registration_id": reg.registration_id,
        "message": "Registration completed successfully"
    }


# -------------------------------------------------------------------------
# CREATE ORDER (dynamic based on course price)
# Accepts either numeric DB id (e.g. "1") or friendly registration_id (e.g. "SecurReg001")
# -------------------------------------------------------------------------
@router.post("/{registration_id}/create-order")
def create_order(registration_id: str, db: Session = Depends(get_db)):
    # Try numeric lookup first (fast path)
    reg = None
    try:
        numeric_id = int(registration_id)
        reg = db.get(Registration, numeric_id)
    except ValueError:
        reg = None

    # If not found by numeric id, try lookup by registration_id (friendly code)
    if not reg:
        reg = db.query(Registration).filter(Registration.registration_id == registration_id).first()

    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")

    course = db.get(Course, reg.course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found for registration.")

    amount_rupees = float(course.price)

    # ------------------------------------------------------
    # GST CALCULATION (18%)
    # ------------------------------------------------------
    gst_rate = 0.18
    gst_amount = round(amount_rupees * gst_rate,2)
    total_amount = round(amount_rupees + gst_amount,2)     # final amount to charge

    # Determine friendly registration code to use for receipt/notes
    registration_code = reg.registration_id or f"SecurReg{reg.id:03d}"

    # Payment already complete
    if reg.payment_status == "paid":
        return {
            "status": "paid",
            "message": "Payment already completed.",
            "order_id": reg.razorpay_order_id,
            "razorpay_payment_id": reg.razorpay_payment_id,
            "registration_id": registration_code,
        }

    # Existing order
    if reg.razorpay_order_id and reg.payment_status == "created":
        return {
            "status": "pending",
            "message": "Using existing Razorpay order.",
            "order_id": reg.razorpay_order_id,
            "base_amount": amount_rupees,
            "gst": gst_amount,
            "total_amount": total_amount,
            "currency": "INR",
            "razorpay_key_id": settings.razorpay_key_id,
            "registration_id": registration_code,
        }

    # ------------------------------------------------------
    # Create Razorpay order using friendly registration_code as receipt
    # ------------------------------------------------------
    razorpay_order = razorpay_client.order.create({
        "amount": int(total_amount * 100),   # convert to paisa
        "currency": "INR",
        "receipt": f"{registration_code}",
        "notes": {
            "registration_id": registration_code,
            "registration_pk": reg.id,
            "base_price": amount_rupees,
            "gst": gst_amount,
            "total": total_amount
        }
    })

    reg.razorpay_order_id = razorpay_order["id"]
    reg.payment_status = "created"

    db.commit()

    return {
        "status": "new",
        "message": "New Razorpay order created.",
        "order_id": razorpay_order["id"],
        "base_amount": amount_rupees,
        "gst": gst_amount,
        "total_amount": total_amount,
        "currency": "INR",
        "razorpay_key_id": settings.razorpay_key_id,
        "registration_id": registration_code,
    }


# -------------------------------------------------------------------------
# LIST ALL REGISTRATIONS (superadmin only)
# -------------------------------------------------------------------------
@router.get("", response_model=list[RegistrationOut], dependencies=[Depends(superadmin_required)])
def list_registrations(db: Session = Depends(get_db)):
    return db.execute(select(Registration)).scalars().all()


# -------------------------------------------------------------------------
# GET RECEIPT (URL already stored after payment) (superadmin only)
# -------------------------------------------------------------------------
@router.get("/{registration_id}/receipt")
def get_receipt(
    registration_id: str,
    db: Session = Depends(get_db),
    superadmin: bool = Depends(superadmin_required)
):
    reg = db.get(Registration, registration_id)
    print(reg)
    if not reg:
        raise HTTPException(404, "Registration not found")

    if reg.payment_status != "paid":
        raise HTTPException(400, "Receipt available only after payment.")

    if not reg.receipt_file_path:
        raise HTTPException(404, "Receipt not generated yet.")

    # We already stored the final HTTP URL in `receipt_file_path`
    return {"receipt_url": reg.receipt_file_path}


# -------------------------------
# GET ALL COURSES
# -------------------------------
@router.get("/get_courses", response_model=list[CourseResponse])
def get_all_courses(db: Session = Depends(get_db)):
    courses = db.query(Course).order_by(Course.course_id.asc()).all()
    return courses

# -------------------------------------------------------------------------
# GET REGISTRATION BY registration_id (supports numeric & friendly code)
# -------------------------------------------------------------------------
@router.get("/{registration_id}", response_model=RegistrationOut)
def get_registration_by_id(registration_id: str, db: Session = Depends(get_db)):

    reg = None

    # Try numeric lookup first
    try:
        numeric_id = int(registration_id)
        reg = db.get(Registration, numeric_id)
    except ValueError:
        reg = None

    if not reg:
        reg = (
            db.query(Registration)
            .filter(Registration.registration_id == registration_id)
            .first()
        )

    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")

    return reg
