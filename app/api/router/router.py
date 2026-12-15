from fastapi import APIRouter 
from ..endpoints import file_endpoint, chat_endpoints, login_register_endpoint

api_router = APIRouter()


api_router.include_router(file_endpoint.router, prefix="/file-handler")
api_router.include_router(chat_endpoints.router, prefix="/chat-handler")
api_router.include_router(login_register_endpoint.router, prefix="/login-register")