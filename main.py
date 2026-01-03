import json

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import Base, engine
from app.routers import registrations, payments, auth, courses

# Create tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.app_name)

# CORS FIX
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Allow all during local development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static folder for pay.html
app.mount("/static", StaticFiles(directory="static"), name="static")

# Routers
app.include_router(registrations.router)
app.include_router(payments.router)
app.include_router(auth.router)
app.include_router(courses.router)




