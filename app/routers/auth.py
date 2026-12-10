from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import authenticate_with_supabase, create_access_token, require_admin, verify_password
from app.db import get_db
from app.models import User
from app.schemas import AuthResponse, LoginRequest, UserOut

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()

    # If Supabase Auth is configured, authenticate through Supabase first
    supa_auth = authenticate_with_supabase(payload.email.lower(), payload.password)
    if supa_auth and supa_auth.get("access_token"):
        supa_user = supa_auth.get("user", {})
        if not user:
            role = supa_user.get("app_metadata", {}).get("role")
            if role != "admin":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only agency admin accounts can sign in",
                )
            user = User(
                id=supa_user.get("id"),
                email=payload.email.lower(),
                full_name=supa_user.get("user_metadata", {}).get("full_name", payload.email),
                role="admin",
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        if user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only agency admin accounts can sign in",
            )
        return AuthResponse(
            access_token=supa_auth["access_token"],
            user=UserOut.model_validate(user),
        )

    # Local dev / fallback password check
    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only agency admin accounts can sign in",
        )

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(require_admin())):
    return UserOut.model_validate(current_user)


@router.post("/logout")
def logout(_: User = Depends(require_admin())):
    return {"ok": True, "message": "Session invalidated"}
