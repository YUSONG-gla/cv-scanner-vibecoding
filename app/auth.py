from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.models import User


pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def authenticate_user(db: Session, employee_id: str, password: str) -> User | None:
    user = db.query(User).filter(User.employee_id == employee_id).first()
    if not user or not verify_password(password, user.password_hash):
        return None
    return user
