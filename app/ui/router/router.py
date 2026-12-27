from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader
from app.config import ROOT, SEARCH_MODE, ON_VERCEL
from app.api.utils.session_utils import get_session_user_id, SESSION_COOKIE

ui_router = APIRouter()
templates = Environment(loader=FileSystemLoader(ROOT / "app/ui/templates"), autoescape=True)


@ui_router.get("/", response_class=HTMLResponse)
@ui_router.get("/login", response_class=HTMLResponse)
def login():
    return templates.get_template("login.html").render()


@ui_router.get("/logout")
def logout():
    response = RedirectResponse("/")
    response.delete_cookie(SESSION_COOKIE)
    return response


@ui_router.get("/index", response_class=HTMLResponse)
def index(request: Request):
    try:
        user_id = get_session_user_id(request)
    except HTTPException:
        return RedirectResponse("/")
    placeholder = "Search PDF text locally..." if SEARCH_MODE == "local" else "Ask about your PDF..."
    notice = ("Local search returns matching passages from your PDF. AI answers are off."
              if SEARCH_MODE == "local" else "Questions, recent chat and relevant PDF passages are sent to Groq.")
    return templates.get_template("index.html").render(
        placeholder=placeholder, notice=notice, user_id=user_id, mode=SEARCH_MODE.title(), upload_limit=4 if ON_VERCEL else 10
    )


@ui_router.get("/register", response_class=HTMLResponse)
def register():
    return templates.get_template("register.html").render()
