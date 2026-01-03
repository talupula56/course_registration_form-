from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from sqlalchemy import func, exists

from app.database import get_db
from app.models.registration_models import Registration
from app.models.users import Course
from app.schemas.registration_schemas import CourseCreate, CourseResponse
from app.utils.security import superadmin_required

router = APIRouter(prefix="/courses", tags=["Courses"], dependencies=[Depends(superadmin_required)])


# -------------------------------
# CREATE COURSE
# -------------------------------
@router.post("/create", response_model=CourseResponse)
def create_course(data: CourseCreate, db: Session = Depends(get_db)):

    # NEW VALIDATION → PRICE MUST BE > 0
    if data.price is None or data.price <= 0:
        raise HTTPException(400, "Price must be greater than 0")

    exists = db.query(Course).filter(Course.course_name == data.course_name).first()
    if exists:
        raise HTTPException(400, "Course name already exists")

    last = db.query(Course).order_by(Course.course_id.desc()).first()

    if not last:
        new_id = "C001"
    else:
        num = int(last.course_id[1:]) + 1
        new_id = f"C{num:03d}"

    course = Course(
        course_id=new_id,
        course_name=data.course_name,
        price=data.price
    )

    db.add(course)
    db.commit()
    db.refresh(course)

    return course


# ---------------------------------------------------
# Bulk create
# ---------------------------------------------------
def normalize_course_name(name: str) -> str:
    n = name.strip().lower()

    # Normalize C Language
    if n in ["c", "c language", "clanguage", "clang", "c-lang"]:
        return "C Language"

    # Normalize C++
    if n in ["c++", "cpp", "c plus plus"]:
        return "C++"

    return name.strip().title()


@router.post("/bulk-create")
def bulk_create_courses(
    courses: List[CourseCreate],
    db: Session = Depends(get_db)
):
    if not courses:
        raise HTTPException(400, "No courses provided")

    # NEW VALIDATION FOR EACH COURSE PRICE
    for c in courses:
        if c.price is None or c.price <= 0:
            raise HTTPException(
                400,
                f"Invalid price for course '{c.course_name}'. Price must be greater than 0."
            )

    # Normalize input names
    for c in courses:
        c.course_name = normalize_course_name(c.course_name)

    names = [c.course_name for c in courses]

    # Check duplicates inside request
    if len(set(names)) != len(names):
        raise HTTPException(400, "Duplicate course names found in request body")

    # Find existing (case-insensitive)
    existing_rows = (
        db.query(Course)
        .filter(func.lower(Course.course_name).in_([n.lower() for n in names]))
        .all()
    )

    existing_names = {e.course_name.lower() for e in existing_rows}

    response = {
        "message": "",
        "created_courses": [],
        "skipped": []
    }

    # Filter new courses only
    to_create = [c for c in courses if c.course_name.lower() not in existing_names]

    # CASE: All courses already exist
    if not to_create:
        response["message"] = "All provided courses already exist. No new courses added."
        response["skipped"] = [c.course_name for c in courses]
        return response

    # Get last course ID
    last = db.query(Course).order_by(Course.course_id.desc()).first()
    last_num = int(last.course_id[1:]) if last else 0

    new_courses = []

    # Create new courses
    for idx, data in enumerate(to_create, start=1):
        new_id = f"C{last_num + idx:03d}"
        course = Course(
            course_id=new_id,
            course_name=data.course_name,
            price=data.price
        )
        db.add(course)
        new_courses.append(course)

    db.commit()

    for c in new_courses:
        db.refresh(c)

    # Build response
    response["created_courses"] = [
        {
            "course_id": c.course_id,
            "course_name": c.course_name,
            "price": c.price
        }
        for c in new_courses
    ]

    response["skipped"] = [e.course_name for e in existing_rows]

    # Message based on situation
    if existing_rows and new_courses:
        response["message"] = (
            "Some courses already existed and were skipped. "
            "Remaining new courses have been created."
        )
    else:
        response["message"] = "All courses created successfully."

    return response


# -------------------------------
# GET ALL COURSES
# -------------------------------
@router.get("/get_courses", response_model=list[CourseResponse])
def get_all_courses(db: Session = Depends(get_db)):
    courses = db.query(Course).order_by(Course.course_id.asc()).all()
    return courses


# -------------------------------
# GET COURSE BY ID
# -------------------------------
@router.get("/{course_id}", response_model=CourseResponse)
def get_course(course_id: str, db: Session = Depends(get_db)):
    course = db.query(Course).filter(Course.course_id == course_id).first()

    if not course:
        raise HTTPException(404, "Course not found")

    return course


# -------------------------------
# UPDATE COURSE
# -------------------------------
@router.put("/{course_id}", response_model=CourseResponse)
def update_course(course_id: str, data: CourseCreate, db: Session = Depends(get_db)):
    course = db.query(Course).filter(Course.course_id == course_id).first()

    if not course:
        raise HTTPException(404, "Course not found")

    # Check duplicate course_name
    duplicate = db.query(Course).filter(
        Course.course_name == data.course_name,
        Course.course_id != course_id
    ).first()

    if duplicate:
        raise HTTPException(400, "Another course with this name already exists")

    course.course_name = data.course_name
    course.price = data.price

    db.commit()
    db.refresh(course)

    return course


# -------------------------------
# DELETE COURSE
# -------------------------------
@router.delete("/{course_id}")
def delete_course(course_id: str, db: Session = Depends(get_db)):

    # 1️⃣ Check if course exists
    course = db.query(Course).filter(Course.course_id == course_id).first()
    if not course:
        raise HTTPException(404, "Course not found")

    # 2️⃣ Check if any registration exists for this course
    registration_exists = db.query(
        exists().where(Registration.course_id == course_id)
    ).scalar()

    if registration_exists:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete course. Registrations already exist for this course."
        )

    # 3️⃣ Safe to delete
    db.delete(course)
    db.commit()

    return {"message": "Course deleted successfully"}
