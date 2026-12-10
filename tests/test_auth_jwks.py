import base64
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from jose import jwt

from app import auth


def _b64url_int(value: int) -> str:
    encoded = base64.urlsafe_b64encode(value.to_bytes(32, "big"))
    return encoded.rstrip(b"=").decode("ascii")


def test_decode_es256_supabase_token_with_jwks(monkeypatch):
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_numbers = private_key.public_key().public_numbers()
    kid = "test-es256-key"
    jwk = {
        "kty": "EC",
        "crv": "P-256",
        "kid": kid,
        "alg": "ES256",
        "use": "sig",
        "x": _b64url_int(public_numbers.x),
        "y": _b64url_int(public_numbers.y),
    }
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": "admin-user-id",
            "email": "admin@example.com",
            "aud": "authenticated",
            "iss": "https://test-project.supabase.co/auth/v1",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=5)).timestamp()),
        },
        private_key,
        algorithm="ES256",
        headers={"kid": kid},
    )
    monkeypatch.setattr(auth.settings, "SUPABASE_URL", "https://test-project.supabase.co")
    monkeypatch.setattr(auth, "_jwks_cache", None)
    monkeypatch.setattr(
        auth.httpx,
        "get",
        lambda url, timeout: httpx.Response(200, json={"keys": [jwk]}, request=httpx.Request("GET", url)),
    )

    payload = auth.decode_jwt(token)

    assert payload["sub"] == "admin-user-id"
    assert payload["email"] == "admin@example.com"


def test_decode_es256_rejects_unknown_signing_key(monkeypatch):
    private_key = ec.generate_private_key(ec.SECP256R1())
    token = jwt.encode(
        {
            "sub": "admin-user-id",
            "aud": "authenticated",
            "iss": "https://test-project.supabase.co/auth/v1",
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "unknown-key"},
    )
    monkeypatch.setattr(auth.settings, "SUPABASE_URL", "https://test-project.supabase.co")
    monkeypatch.setattr(auth, "_jwks_cache", None)
    monkeypatch.setattr(
        auth.httpx,
        "get",
        lambda url, timeout: httpx.Response(200, json={"keys": []}, request=httpx.Request("GET", url)),
    )

    with pytest.raises(HTTPException) as exc_info:
        auth.decode_jwt(token)

    assert exc_info.value.status_code == 401
