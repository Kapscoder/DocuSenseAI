import os
import secrets
from itsdangerous import URLSafeTimedSerializer, BadSignature
from fastapi import Request, Response, HTTPException
from app import config  # Load local settings before creating the signer.

SESSION_COOKIE = "session_token"
if config.ON_VERCEL and not os.getenv("SECRET_KEY"):
    raise RuntimeError("Set SECRET_KEY in Vercel environment variables")
serializer = URLSafeTimedSerializer(os.getenv("SECRET_KEY") or secrets.token_hex(32))


def create_session(response: Response, user_id: int):
    response.set_cookie(SESSION_COOKIE, serializer.dumps(user_id), httponly=True,
                        max_age=3600, samesite="lax", secure=config.ON_VERCEL)


def get_session_user_id(request: Request):
    try:
        return serializer.loads(request.cookies.get(SESSION_COOKIE, ""), max_age=3600)
    except BadSignature:
        raise HTTPException(401, "Please log in again.")
