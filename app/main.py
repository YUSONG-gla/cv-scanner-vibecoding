from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app.auth import authenticate_user, hash_password
from app.database import Base, SessionLocal, engine, get_db
from app.models import Candidate, Evaluation, Position, Resume, User
from app.parser import parse_resume


BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx"}

app = FastAPI(title="HR Resume Management")
app.add_middleware(SessionMiddleware, secret_key="dev-secret-change-before-production")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.on_event("startup")
def startup() -> None:
    UPLOAD_DIR.mkdir(exist_ok=True)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_data(db)


def seed_data(db: Session) -> None:
    if not db.query(User).filter(User.employee_id == "HR-1024").first():
        db.add(
            User(
                employee_id="HR-1024",
                password_hash=hash_password("password"),
                name="Claire HR",
                role="HR Manager",
            )
        )
    for title, department in [
        ("Python Backend Engineer", "Engineering"),
        ("Data Analyst", "Data"),
        ("HR Operations Specialist", "People"),
    ]:
        if not db.query(Position).filter(Position.title == title).first():
            db.add(Position(title=title, department=department, status="Open"))
    db.commit()


def current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.get(User, user_id)


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = current_user(request, db)
    if not user:
        raise HTTPException(status_code=status.HTTP_303_SEE_OTHER, headers={"Location": "/"})
    return user


@app.get("/", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    if current_user(request, db):
        return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/login")
def login(
    request: Request,
    employee_id: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = authenticate_user(db, employee_id, password)
    if not user:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "员工 ID 或密码不正确"},
            status_code=400,
        )
    request.session["user_id"] = user.id
    return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    resume_count = db.query(Resume).count()
    open_positions = db.query(Position).filter(Position.status == "Open").count()
    interview_count = db.query(Candidate).filter(Candidate.status == "Interview").count()
    status_counts = dict(
        db.query(Candidate.status, func.count(Candidate.id)).group_by(Candidate.status).all()
    )
    positions = db.query(Position).order_by(Position.created_at.desc()).all()
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": user,
            "resume_count": resume_count,
            "open_positions": open_positions,
            "interview_count": interview_count,
            "status_counts": status_counts,
            "positions": positions,
            "active_page": "dashboard",
        },
    )


@app.get("/resumes", response_class=HTMLResponse)
def resumes_page(
    request: Request,
    q: str = "",
    position_id: int | None = None,
    status_filter: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    query = db.query(Candidate).join(Position)
    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Candidate.name.ilike(like),
                Candidate.email.ilike(like),
                Candidate.skills.ilike(like),
                Candidate.education.ilike(like),
                Candidate.work_experience.ilike(like),
                Position.title.ilike(like),
            )
        )
    if position_id:
        query = query.filter(Candidate.position_id == position_id)
    if status_filter:
        query = query.filter(Candidate.status == status_filter)

    candidates = query.order_by(Candidate.created_at.desc()).all()
    positions = db.query(Position).order_by(Position.title).all()
    return templates.TemplateResponse(
        "resumes.html",
        {
            "request": request,
            "user": user,
            "positions": positions,
            "candidates": candidates,
            "q": q,
            "position_id": position_id,
            "status_filter": status_filter,
            "statuses": ["New", "Screening", "Interview", "Offer", "Rejected", "Hired"],
            "active_page": "resumes",
        },
    )


@app.post("/resumes/upload")
async def upload_resume(
    position_id: int = Form(...),
    resume_file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    original_name = resume_file.filename or "resume"
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF, DOC, and DOCX files are supported.")

    position = db.get(Position, position_id)
    if not position:
        raise HTTPException(status_code=404, detail="Position not found.")

    stored_name = f"{uuid4().hex}{suffix}"
    stored_path = UPLOAD_DIR / stored_name
    content = await resume_file.read()
    stored_path.write_bytes(content)

    parsed = parse_resume(stored_path, position.title)
    candidate = Candidate(position_id=position.id, **parsed)
    db.add(candidate)
    db.flush()
    db.add(
        Resume(
            candidate_id=candidate.id,
            original_filename=original_name,
            file_path=str(stored_path),
            file_type=suffix.lstrip("."),
        )
    )
    db.add(Evaluation(candidate_id=candidate.id, updated_by=user.name))
    db.commit()
    return RedirectResponse(f"/candidates/{candidate.id}", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/candidates/{candidate_id}", response_class=HTMLResponse)
def candidate_detail(
    candidate_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    candidate = db.get(Candidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    positions = db.query(Position).order_by(Position.title).all()
    return templates.TemplateResponse(
        "candidate_detail.html",
        {
            "request": request,
            "user": user,
            "candidate": candidate,
            "positions": positions,
            "statuses": ["New", "Screening", "Interview", "Offer", "Rejected", "Hired"],
            "review_statuses": ["Unreviewed", "Reviewed", "Needs Follow-up"],
            "active_page": "resumes",
        },
    )


@app.post("/candidates/{candidate_id}")
def update_candidate(
    candidate_id: int,
    position_id: int = Form(...),
    name: str = Form(...),
    gender: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    location: str = Form(""),
    education: str = Form(""),
    work_experience: str = Form(""),
    skills: str = Form(""),
    years_experience: str = Form(""),
    ai_summary: str = Form(""),
    status_value: str = Form(...),
    review_status: str = Form(...),
    interview_comments: str = Form(""),
    hr_evaluation: str = Form(""),
    next_steps: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
):
    candidate = db.get(Candidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found.")

    candidate.position_id = position_id
    candidate.name = name
    candidate.gender = gender or "Unknown"
    candidate.email = email
    candidate.phone = phone
    candidate.location = location
    candidate.education = education
    candidate.work_experience = work_experience
    candidate.skills = skills
    candidate.years_experience = years_experience
    candidate.ai_summary = ai_summary
    candidate.status = status_value
    candidate.review_status = review_status

    if not candidate.evaluation:
        candidate.evaluation = Evaluation(candidate_id=candidate.id)
    candidate.evaluation.interview_comments = interview_comments
    candidate.evaluation.hr_evaluation = hr_evaluation
    candidate.evaluation.next_steps = next_steps
    candidate.evaluation.updated_by = user.name
    db.commit()
    return RedirectResponse(f"/candidates/{candidate.id}", status_code=status.HTTP_303_SEE_OTHER)
