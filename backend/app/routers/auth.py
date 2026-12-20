from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from ..config import Settings
from ..deps import current_user, founder_only, get_conn, settings
from ..services import auth, profile

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=256)


class ResetPasswordIn(BaseModel):
    user_id: int
    new_password: str = Field(max_length=256)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response,
          conn=Depends(get_conn), cfg: Settings = Depends(settings)):
    ip = request.client.host if request.client else None
    result = auth.login(conn, cfg, body.username, body.password, ip, request.headers.get("user-agent"))
    response.set_cookie(cfg.cookie_name, result["token"], httponly=True, secure=cfg.cookie_secure or request.url.scheme == "https",
                        samesite="lax", max_age=cfg.session_ttl_min * 60, path="/")
    return {"user": {**result["user"], **profile.brief(conn, result["user"]["id"])}, "csrf_token": result["csrf_token"]}


@router.post("/logout")
def logout(response: Response, user=Depends(current_user), conn=Depends(get_conn),
           cfg: Settings = Depends(settings)):
    auth.logout(conn, user["session_id"])
    response.delete_cookie(cfg.cookie_name, path="/")
    return {"ok": True}


@router.get("/me")
def me(user=Depends(current_user), conn=Depends(get_conn)):
    return {"user": {**{k: user[k] for k in ("id", "username", "status", "must_change_password")}, "role": user["real_role"], **profile.brief(conn, user["id"])},
            "csrf_token": user["csrf_token"]}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, user=Depends(current_user), conn=Depends(get_conn),
                    cfg: Settings = Depends(settings)):
    auth.change_password(conn, cfg, user["id"], body.current_password, body.new_password)
    return {"ok": True}


@router.post("/reset-password")
def reset_password(body: ResetPasswordIn, user=Depends(founder_only), conn=Depends(get_conn),
                   cfg: Settings = Depends(settings)):
    auth.reset_password(conn, cfg, user["id"], body.user_id, body.new_password, user["real_role"])
    return {"ok": True}
