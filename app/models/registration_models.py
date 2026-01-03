from datetime import datetime, date

from sqlalchemy import Column, Integer, String, Date, DateTime, JSON, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship

from app.database import Base


class Registration(Base):
    __tablename__ = "registrations"

    id = Column(Integer, primary_key=True, index=True)

    # Human-friendly, unique registration identifier (e.g. SecurReg001)
    registration_id = Column(String(20), unique=True, index=True, nullable=True)

    full_name = Column(String(100), nullable=False)
    sur_name = Column(String(100), nullable=True)
    dob = Column(Date, nullable=False)
    gender = Column(String(20), nullable=True)
    father_name = Column(String(100), nullable=True)

    email = Column(String(200), index=True, nullable=False)
    mobile = Column(String(20), nullable=False)

    college_name = Column(String(200), nullable=True)
    branch = Column(String(100), nullable=True)

    course_id = Column(String(20), ForeignKey("courses.course_id"), nullable=False)

    payment_status = Column(String(20), default="pending", nullable=False)

    razorpay_order_id = Column(String(200), nullable=True)
    razorpay_payment_id = Column(String(200), nullable=True)
    razorpay_signature = Column(String(300), nullable=True)

    payment_date = Column(DateTime, nullable=True)

    payment_failed_fields = Column(JSON, nullable=True)

    receipt_file_path = Column(String(300), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("email", "course_id", name="uix_email_course"),
    )

    course = relationship("Course", back_populates="registrations")
