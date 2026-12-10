from datetime import datetime, timedelta, timezone
import time
from typing import Callable

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)
ALGORITHM = "HS256"
_JWKS_CACHE_TTL_SECONDS = 3600
_jwks_cache: tuple[float, list[dict]] | None = None


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user: User, expires_hours: int = 24) -> str:
    """Create a JWT matching Supabase claim structure (sub, email, role)."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "user_metadata": {"role": user.role, "full_name": user.full_name},
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm=ALGORITHM)


def authenticate_with_supabase(email: str, password: str) -> dict | None:
    """Authenticate email+password against Supabase Auth REST API when configured."""
    if not settings.is_supabase_auth_configured:
        return None
    url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/token?grant_type=password"
    headers = {
        "apikey": settings.SUPABASE_SERVICE_KEY,
        "Content-Type": "application/json",
    }
    resp = httpx.post(url, json={"email": email, "password": password}, headers=headers, timeout=15)
    if resp.status_code != 200:
        return None
    return resp.json()


def decode_jwt(token: str) -> dict:
    try:
        header = jwt.get_unverified_header(token)
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc

    algorithm = header.get("alg")
    try:
        if algorithm == ALGORITHM:
            return jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=[ALGORITHM],
                options={"verify_aud": False},
            )

        if algorithm == "ES256":
            kid = header.get("kid")
            if not isinstance(kid, str) or not kid:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication token has no signing key ID",
                )

            key = _get_supabase_jwks_key(kid)
            return jwt.decode(
                token,
                key,
                algorithms=["ES256"],
                audience="authenticated",
                issuer=f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1",
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported authentication token signing algorithm",
        )
    except HTTPException:
        raise
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc


def _get_supabase_jwks_key(kid: str) -> dict:
    global _jwks_cache

    keys: list[dict] = []
    if _jwks_cache and _jwks_cache[0] > time.monotonic():
        keys = _jwks_cache[1]

    key = next((item for item in keys if item.get("kid") == kid), None)
    if key:
        return key

    url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
    try:
        response = httpx.get(url, timeout=10)
        response.raise_for_status()
        jwks = response.json()
        if not isinstance(jwks, dict):
            raise ValueError("JWKS response is not a JSON object")
        keys = jwks.get("keys", [])
        if not isinstance(keys, list):
            raise ValueError("JWKS response does not contain a key list")
        if not all(isinstance(item, dict) for item in keys):
            raise ValueError("JWKS response contains an invalid key")
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not retrieve Supabase JWT signing keys",
        ) from exc

    _jwks_cache = (time.monotonic() + _JWKS_CACHE_TTL_SECONDS, keys)
    key = next(
        (
            item
            for item in keys
            if item.get("kid") == kid
            and item.get("kty") == "EC"
            and item.get("crv") == "P-256"
            and item.get("alg", "ES256") == "ES256"
        ),
        None,
    )
    if not key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token was signed with an unknown key",
        )
    return key


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
        )

    payload = decode_jwt(credentials.credentials)
    user_id = payload.get("sub")
    email = payload.get("email")

    user: User | None = None
    if user_id:
        user = db.query(User).filter(User.id == user_id).first()
    if not user and email:
        user = db.query(User).filter(User.email == email).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User profile not found",
        )
    return user


def require_admin() -> Callable[[User], User]:
    """Dependency restricting portal endpoints to agency administrators."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only agency admin accounts can access this resource",
            )
        return current_user

    return _checker
