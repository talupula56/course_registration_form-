# app/routers/payments.py

from datetime import datetime
import uuid
import os
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, status, Request
from razorpay.errors import SignatureVerificationError
from sqlalchemy.orm import Session
from dotenv import load_dotenv
load_dotenv()

from app.database import get_db
from app.models.registration_models import Registration
from app.models.users import Course
from app.schemas.registration_schemas import PaymentVerifyRequest, PaymentFailedRequest
from app.payment import razorpay_client
from app.utils.pdf_generator import generate_payment_receipt
from app.utils.s3_utils import _upload_to_s3, generate_http_url
from app.utils.email_sender import send_email
from app.config import settings  # 👈 for webhook secret

router = APIRouter(prefix="/payments", tags=["Payments"])


# ----------------------------------------------------------------------
# VERIFY PAYMENT (FRONTEND) & SEND RECEIPT
# ----------------------------------------------------------------------
@router.post("/verify", status_code=status.HTTP_200_OK)
def verify_payment(payload: PaymentVerifyRequest, db: Session = Depends(get_db)):
    order_id = payload.razorpay_order_id
    payment_id = payload.razorpay_payment_id
    signature = payload.razorpay_signature

    # Fetch registration using order_id
    reg: Registration = (
        db.query(Registration)
        .filter(Registration.razorpay_order_id == order_id)
        .first()
    )

    if not reg:
        raise HTTPException(404, "Registration not found for this order_id.")

    # Already paid
    if reg.payment_status == "paid":
        return {
            "status": "already_paid",
            "message": "Payment already verified.",
            "registration_id": reg.registration_id or f"SecurReg{reg.id:03d}",
            "order_id": reg.razorpay_order_id,
            "payment_id": reg.razorpay_payment_id,
        }

    # Validate Razorpay signature
    try:
        razorpay_client.utility.verify_payment_signature({
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        })
    except SignatureVerificationError:
        reg.payment_status = "failed"
        reg.payment_date = datetime.utcnow()
        reg.razorpay_payment_id = payment_id

        reg.payment_failed_fields = {
            "code": "signature_mismatch",
            "description": "Payment signature validation failed.",
            "order_id": order_id,
            "payment_id": payment_id,
        }

        db.commit()
        raise HTTPException(400, "Payment verification failed (signature mismatch).")

    # Mark as paid
    reg.payment_status = "paid"
    reg.razorpay_payment_id = payment_id
    reg.payment_date = datetime.utcnow()
    reg.razorpay_signature = signature
    reg.payment_failed_fields = None
    db.commit()

    # ----------------------------------------------------------------------
    # 0. Fetch course & compute base + GST + total
    # ----------------------------------------------------------------------
    course = db.get(Course, reg.course_id)
    if not course:
        raise HTTPException(404, "Course not found for registration.")

    base_amount = float(course.price)
    gst_rate = 0.18
    gst_amount = base_amount * gst_rate
    total_amount = base_amount + gst_amount

    # Determine friendly registration code (prefer persisted registration_id)
    registration_code = reg.registration_id or f"SecurReg{reg.id:03d}"

    # ----------------------------------------------------------------------
    # 1. Build PDF Receipt
    # ----------------------------------------------------------------------
    tmp_filename = f"receipt-{registration_code}-{uuid.uuid4().hex}.pdf"
    local_dir = "/tmp"
    os.makedirs(local_dir, exist_ok=True)
    local_path = os.path.join(local_dir, tmp_filename)

    # Dynamic values for invoice
    payment_dt = reg.payment_date or datetime.utcnow()

    generate_payment_receipt(
        output_path=local_path,

        # Header / meta
        date_str=payment_dt.strftime("%B %d, %Y"),
        receipt_no=f"INV-{payment_dt.strftime('%Y%m%d')}-{registration_code}",
        payment_id=payment_id,
        utr_number=order_id,

        # Student info
        student_name=f"{reg.full_name} {reg.sur_name or ''}".strip(),
        student_email=reg.email,
        student_mobile=reg.mobile,

        # Course info
        course_name=course.course_name,
        course_model=course.course_id,

        # Amounts
        amount_rs=base_amount,        # base course price
        amount_paid=total_amount,     # base + GST (what was actually charged)
        payment_mode="RAZORPAY",

        # Payment summary
        reminder_date=payment_dt.strftime("%Y-%m-%d %H:%M:%S"),
    )

    with open(local_path, "rb") as f:
        pdf_bytes = f.read()

    # ✅ CLEAN TEMP FILE AFTER READING
    if os.path.exists(local_path):
        os.remove(local_path)

    # ----------------------------------------------------------------------
    # 2. Upload to S3
    # ----------------------------------------------------------------------
    s3_key = f"receipts/{tmp_filename}"
    s3_uri = _upload_to_s3(
        file_bytes=pdf_bytes,
        key=s3_key,
        content_type="application/pdf",
    )

    # Build final HTTP public URL
    receipt_url = generate_http_url(s3_uri)

    # Store HTTP link in DB
    reg.receipt_file_path = receipt_url
    db.commit()

    # ----------------------------------------------------------------------
    # 3. Send Email with Payment Receipt Link
    # ----------------------------------------------------------------------
    email_html = f"""
        <h2>Payment Successful</h2>
        <p>Hello <strong>{reg.full_name}</strong>,</p>
        <p>Your payment has been successfully received.</p>

        <h3>Course Details</h3>
        <ul>
            <li><strong>Course:</strong> {course.course_name}</li>
            <li><strong>Course ID:</strong> {course.course_id}</li>
            <li><strong>Base Amount:</strong> ₹{base_amount:.2f}</li>
            <li><strong>GST (18%):</strong> ₹{gst_amount:.2f}</li>
            <li><strong>Amount Paid:</strong> ₹{total_amount:.2f}</li>
        </ul>

        <p>Your registration id: <strong>{registration_code}</strong></p>

        <p>You can download your official tax invoice / receipt here:</p>
        <p><a href="{receipt_url}" target="_blank">Download Receipt</a></p>

        <p>Thank you,<br><strong>SecurXpert Technologies</strong></p>
    """

    try:
        send_email(
            to_email=reg.email,
            subject="Payment Successful – Invoice / Receipt",
            text="Your payment has been received. Download your receipt from the link.",
            html=email_html,
        )
    except Exception as e:
        # do not fail the API on email send failure, just log
        logging.exception("Failed to send payment receipt email for reg=%s: %s", registration_code, e)

    return {
        "status": "success",
        "message": "Payment verified successfully. Receipt emailed.",
        "registration_id": registration_code,
        "receipt_url": receipt_url,
    }


# ----------------------------------------------------------------------
# PAYMENT FAILED (FROM FRONTEND)
# ----------------------------------------------------------------------
@router.post("/failed", status_code=status.HTTP_200_OK)
def payment_failed(payload: PaymentFailedRequest, db: Session = Depends(get_db)):
    reg = None

    if payload.registration_id:
        reg = db.get(Registration, payload.registration_id)

    if not reg and payload.razorpay_order_id:
        reg = (
            db.query(Registration)
            .filter(Registration.razorpay_order_id == payload.razorpay_order_id)
            .first()
        )

    if not reg:
        raise HTTPException(404, "Registration not found for failed payment.")

    reg.payment_status = "failed"
    reg.payment_date = datetime.utcnow()
    reg.razorpay_payment_id = payload.razorpay_payment_id

    reg.payment_failed_fields = {
        "code": payload.code,
        "reason": payload.reason,
        "description": payload.description,
        "source": payload.source,
        "step": payload.step,
        "order_id": payload.razorpay_order_id,
        "payment_id": payload.razorpay_payment_id,
    }

    db.commit()

    return {
        "status": "failure_recorded",
        "message": "Payment failure stored successfully.",
        "registration_id": reg.registration_id or f"SecurReg{reg.id:03d}",
    }


# ----------------------------------------------------------------------
# WEBHOOK – payment.captured & payment.failed
# ----------------------------------------------------------------------
@router.post("/webhook")
async def razorpay_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Razorpay server → webhook → this endpoint.
    Handles events:
      - payment.captured  → mark paid + generate receipt + email
      - payment.failed    → mark failed
    """

    # 1. Get raw body & signature header
    body_bytes = await request.body()
    body_str = body_bytes.decode("utf-8")
    signature = request.headers.get("X-Razorpay-Signature") or request.headers.get("x-razorpay-signature")

    if not signature:
        raise HTTPException(status_code=400, detail="Missing Razorpay signature header.")

    # 2. Verify webhook signature
    try:
        razorpay_client.utility.verify_webhook_signature(
            body_str,
            signature,
            settings.razorpay_webhook_secret,
        )
    except SignatureVerificationError:
        # Invalid signature – do not process
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    # 3. Parse JSON payload
    payload = json.loads(body_str)
    event = payload.get("event")
    payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})

    order_id = payment_entity.get("order_id")
    payment_id = payment_entity.get("id")

    if not order_id:
        # Nothing to link to registration
        return {"status": "ignored", "reason": "No order_id in payload"}

    # 4. Fetch registration via order_id
    reg: Registration = (
        db.query(Registration)
        .filter(Registration.razorpay_order_id == order_id)
        .first()
    )

    if not reg:
        # Do not fail webhook – just ignore
        return {"status": "ignored", "reason": "Registration not found for order_id"}

    # prefer persisted registration_id when available
    registration_code = reg.registration_id or f"SecurReg{reg.id:03d}"

    # 5. Handle events
    if event == "payment.captured":
        # If already paid, nothing to do
        if reg.payment_status == "paid":
            return {"status": "ok", "message": "Already marked as paid"}

        reg.payment_status = "paid"
        reg.razorpay_payment_id = payment_id
        reg.payment_date = datetime.utcnow()
        reg.razorpay_signature = signature
        reg.payment_failed_fields = None
        db.commit()

        # Fetch course & amounts
        course = db.get(Course, reg.course_id)
        if not course:
            return {"status": "error", "message": "Course not found, cannot build receipt"}

        base_amount = float(course.price)
        gst_rate = 0.18
        gst_amount = base_amount * gst_rate
        total_amount = base_amount + gst_amount

        # Build PDF
        tmp_filename = f"receipt-{registration_code}-{uuid.uuid4().hex}.pdf"
        local_dir = "/tmp"
        os.makedirs(local_dir, exist_ok=True)
        local_path = os.path.join(local_dir, tmp_filename)

        payment_dt = reg.payment_date or datetime.utcnow()

        generate_payment_receipt(
            output_path=local_path,
            date_str=payment_dt.strftime("%B %d, %Y"),
            receipt_no=f"INV-{payment_dt.strftime('%Y%m%d')}-{registration_code}",
            payment_id=payment_id,
            utr_number=order_id,
            student_name=f"{reg.full_name} {reg.sur_name or ''}".strip(),
            student_email=reg.email,
            student_mobile=reg.mobile,
            course_name=course.course_name,
            course_model=course.course_id,
            amount_rs=base_amount,
            amount_paid=total_amount,
            payment_mode="RAZORPAY",
            reminder_date=payment_dt.strftime("%Y-%m-%d %H:%M:%S"),
        )

        with open(local_path, "rb") as f:
            pdf_bytes = f.read()

        if os.path.exists(local_path):
            os.remove(local_path)

        s3_key = f"receipts/{tmp_filename}"
        s3_uri = _upload_to_s3(
            file_bytes=pdf_bytes,
            key=s3_key,
            content_type="application/pdf",
        )

        receipt_url = generate_http_url(s3_uri)
        reg.receipt_file_path = receipt_url
        db.commit()

        email_html = f"""
            <h2>Payment Successful</h2>
            <p>Hello <strong>{reg.full_name}</strong>,</p>
            <p>Your payment has been successfully received.</p>

            <h3>Course Details</h3>
            <ul>
                <li><strong>Course:</strong> {course.course_name}</li>
                <li><strong>Course ID:</strong> {course.course_id}</li>
                <li><strong>Base Amount:</strong> ₹{base_amount:.2f}</li>
                <li><strong>GST (18%):</strong> ₹{gst_amount:.2f}</li>
                <li><strong>Amount Paid:</strong> ₹{total_amount:.2f}</li>
            </ul>

            <p>Your registration id: <strong>{registration_code}</strong></p>

            <p>You can download your official tax invoice / receipt here:</p>
            <p><a href="{receipt_url}" target="_blank">Download Receipt</a></p>

            <p>Thank you,<br><strong>SecurXpert Technologies</strong></p>
        """

        try:
            send_email(
                to_email=reg.email,
                subject="Payment Successful – Invoice / Receipt",
                text="Your payment has been received. Download your receipt from the link.",
                html=email_html,
            )
        except Exception as e:
            logging.exception("Failed to send payment receipt email for reg=%s: %s", registration_code, e)

        return {"status": "ok", "message": "payment.captured processed"}

    elif event == "payment.failed":
        # Mark registration as failed
        reg.payment_status = "failed"
        reg.payment_date = datetime.utcnow()
        reg.razorpay_payment_id = payment_id

        # Try to capture some failure info
        error_code = payment_entity.get("error_code")
        error_description = payment_entity.get("error_description")
        error_reason = payment_entity.get("error_reason")
        error_source = payment_entity.get("error_source")
        error_step = payment_entity.get("error_step")

        reg.payment_failed_fields = {
            "code": error_code,
            "reason": error_reason,
            "description": error_description,
            "source": error_source,
            "step": error_step,
            "order_id": order_id,
            "payment_id": payment_id,
        }
        db.commit()

        return {"status": "ok", "message": "payment.failed processed"}

    # Any other event – ignore
    return {"status": "ignored", "event": event}
