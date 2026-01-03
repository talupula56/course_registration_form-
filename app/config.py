import os
from typing import List
from dotenv import load_dotenv
from pydantic import BaseModel

# Load .env file
load_dotenv()


class Settings(BaseModel):

    app_name: str = "Webinar Registration API"

    db_user: str = os.getenv("DB_USER", "")
    db_password: str = os.getenv("DB_PASSWORD", "")
    db_host: str = os.getenv("DB_HOST", "")
    db_port: str = os.getenv("DB_PORT", "")
    db_name: str = os.getenv("DB_NAME", "")


    razorpay_key_id: str = os.getenv("RAZORPAY_KEY_ID", "")
    razorpay_key_secret: str = os.getenv("RAZORPAY_KEY_SECRET", "")
    razorpay_webhook_secret: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")  # ✅ REQUIRED FOR WEBHOOK


    email_provider: str = os.getenv("EMAIL_PROVIDER", "ses")

    ses_host: str = os.getenv("SES_HOST", "")
    ses_port: int = int(os.getenv("SES_PORT", "587"))
    ses_user: str = os.getenv("SES_USER", "")
    ses_pass: str = os.getenv("SES_PASS", "")

    email_from: str = os.getenv("EMAIL_FROM", "")
    email_from_name: str = os.getenv("EMAIL_FROM_NAME", "")


    secret_key: str = os.getenv("SECRET_KEY", "")
    superadmin_secret: str = os.getenv("SUPERADMIN_SECRET", "")


    aws_access_key_id: str = os.getenv("AWS_ACCESS_KEY_ID", "")
    aws_secret_access_key: str = os.getenv("AWS_SECRET_ACCESS_KEY", "")
    aws_region: str = os.getenv("AWS_REGION", "")
    aws_s3_bucket: str = os.getenv("AWS_S3_BUCKET", "")

    allowed_origins: List[str] = [
        os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
    ]


# ✅ Create settings object used across app
settings = Settings()
