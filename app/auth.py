import secrets
import logging
from datetime import datetime
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import bcrypt
from itsdangerous import URLSafeTimedSerializer

from app.database import get_db
from app.models import User
from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()
serializer = URLSafeTimedSerializer(settings.SECRET_KEY)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def create_session_token(user_id: int) -> str:
    return serializer.dumps({"user_id": user_id})


def decode_session_token(token: str) -> int | None:
    try:
        data = serializer.loads(token, max_age=86400 * 30)  # 30 days
        return data["user_id"]
    except Exception:
        return None


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User | None:
    token = request.cookies.get("session")
    if not token:
        return None
    user_id = decode_session_token(token)
    if not user_id:
        return None
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def require_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    user = await get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return request.app.state.templates.TemplateResponse("login.html", {"request": request})


@router.post("/login")
async def login(request: Request, email: str = Form(...), password: str = Form(...), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        return request.app.state.templates.TemplateResponse(
            "login.html", {"request": request, "error": "Invalid email or password"}, status_code=400
        )
    response = RedirectResponse("/dashboard", status_code=303)
    response.set_cookie("session", create_session_token(user.id), httponly=True, max_age=86400 * 30)
    return response


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return request.app.state.templates.TemplateResponse("register.html", {"request": request})


@router.post("/register")
async def register(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    if len(password) < 8:
        return request.app.state.templates.TemplateResponse(
            "register.html", {"request": request, "error": "Password must be at least 8 characters"}, status_code=400
        )
    result = await db.execute(select(User).where(User.email == email))
    if result.scalar_one_or_none():
        return request.app.state.templates.TemplateResponse(
            "register.html", {"request": request, "error": "Email already registered"}, status_code=400
        )
    slug = email.split("@")[0].lower().replace(".", "-") + "-" + secrets.token_hex(4)
    user = User(
        email=email,
        password_hash=hash_password(password),
        status_page_slug=slug,
        api_key=secrets.token_hex(32),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    response = RedirectResponse("/dashboard", status_code=303)
    response.set_cookie("session", create_session_token(user.id), httponly=True, max_age=86400 * 30)
    return response


@router.get("/logout")
async def logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("session")
    return response
