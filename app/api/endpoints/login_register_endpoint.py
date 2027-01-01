import bcrypt
from fastapi import APIRouter, Form, HTTPException, Response
from pydantic import EmailStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.api.utils.db_utils import engine
from app.api.utils.session_utils import create_session

router = APIRouter()


def password_bytes(password):
    raw = password.encode()
    if not 1 <= len(raw) <= 72:
        raise HTTPException(422, "Password must contain 1 to 72 bytes.")
    return raw


@router.post("/register", status_code=201)
def register_user(email: EmailStr = Form(...), password: str = Form(...)):
    normalized_email = str(email).strip().lower()
    hashed = bcrypt.hashpw(password_bytes(password), bcrypt.gensalt()).decode()
    try:
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO users (email, password) VALUES (:email, :password)"),
                         dict(email=normalized_email, password=hashed))
    except IntegrityError:
        raise HTTPException(409, "Email is already registered.")
    return {"detail": "User registered successfully."}


@router.post("/login")
def login_user(response: Response, email: EmailStr = Form(...), password: str = Form(...)):
    normalized_email = str(email).strip().lower()
    with engine.connect() as conn:
        user = conn.execute(text("SELECT id, password FROM users WHERE LOWER(email)=:email"),
                            dict(email=normalized_email)).first()
    if not user or not bcrypt.checkpw(password_bytes(password), user.password.encode()):
        raise HTTPException(401, "Invalid email or password.")
    create_session(response, user.id)
    return {"success": True, "id": user.id, "detail": "Login successful."}
