from pydantic import BaseModel

from fastapi import APIRouter, HTTPException

from backend.services.auth_service import auth_token, verify_password


router = APIRouter()


class LoginRequest(BaseModel):
    password: str


@router.post("/login")
async def login(request: LoginRequest):
    if not verify_password(request.password):
        raise HTTPException(status_code=401, detail="Invalid password")
    return {"token": auth_token()}


@router.get("/session")
async def session():
    return {"authenticated": True}
