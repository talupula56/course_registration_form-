import razorpay
from app.config import settings


# ✅ Validate Razorpay credentials before creating client
if not settings.razorpay_key_id or not settings.razorpay_key_secret:
    raise ValueError("❌ Razorpay API keys are missing in .env file")


# ✅ Create Razorpay client
razorpay_client = razorpay.Client(
    auth=(settings.razorpay_key_id, settings.razorpay_key_secret)
)
