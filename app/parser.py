import re
from pathlib import Path


EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_PATTERN = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
SKILL_KEYWORDS = [
    "Python",
    "FastAPI",
    "SQLAlchemy",
    "PostgreSQL",
    "SQLite",
    "Docker",
    "AWS",
    "Azure",
    "Excel",
    "Tableau",
    "Power BI",
    "ATS",
    "Payroll",
    "Recruitment",
    "REST API",
]


def extract_text(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".docx":
        try:
            from docx import Document

            document = Document(file_path)
            return "\n".join(paragraph.text for paragraph in document.paragraphs)
        except Exception:
            return ""
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(file_path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception:
            return ""
    return ""


def parse_resume(file_path: Path, applied_position: str) -> dict[str, str]:
    text = extract_text(file_path)
    stem_words = [part for part in re.split(r"[_\-\s]+", file_path.stem) if part]
    fallback_name = " ".join(stem_words[:2]).title() if stem_words else "Unknown candidate"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    first_line = lines[0] if lines else fallback_name
    email = EMAIL_PATTERN.search(text)
    phone = PHONE_PATTERN.search(text)
    skills = [skill for skill in SKILL_KEYWORDS if re.search(rf"\b{re.escape(skill)}\b", text, re.I)]

    return {
        "name": first_line[:120] if text else fallback_name,
        "gender": "Unknown",
        "email": email.group(0) if email else "",
        "phone": phone.group(0).strip() if phone else "",
        "location": "",
        "education": infer_section(text, ["education", "university", "degree", "学历", "教育"]),
        "work_experience": infer_section(text, ["experience", "employment", "work", "经历", "经验"]),
        "skills": ", ".join(skills) if skills else "Needs HR review",
        "years_experience": infer_years(text),
        "ai_summary": build_summary(text, applied_position, skills),
    }


def infer_section(text: str, keywords: list[str]) -> str:
    if not text:
        return "No content extracted. Please review manually."
    sentences = re.split(r"(?<=[.!?。])\s+", text.replace("\n", " "))
    matches = [
        sentence.strip()
        for sentence in sentences
        if any(keyword.lower() in sentence.lower() for keyword in keywords)
    ]
    return " ".join(matches[:2])[:500] or "Not found in parsed text."


def infer_years(text: str) -> str:
    match = re.search(r"(\d{1,2})\+?\s*(?:years|yrs|年)", text, re.I)
    return f"{match.group(1)} years" if match else "Needs HR review"


def build_summary(text: str, applied_position: str, skills: list[str]) -> str:
    if not text:
        return (
            f"Resume uploaded for {applied_position}. Automated extraction could not read "
            "the document text, so HR should review the original file."
        )
    skill_text = ", ".join(skills[:5]) if skills else "skills pending review"
    return (
        f"Candidate applied for {applied_position}. Parsed profile highlights {skill_text}. "
        "Please verify extracted details before moving the candidate forward."
    )
