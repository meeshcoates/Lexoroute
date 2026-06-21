"""JWT verification for Supabase-issued tokens.

Verification order:
1. JWKS (RS256) — fetched from Supabase's JWKS endpoint; unknown kid triggers a refresh.
2. HS256 shared secret fallback (supabase_jwt_secret) — for projects still on the legacy
   symmetric signing configuration. Not the primary path.

Both paths enforce: exp, exact iss, aud/role == 'authenticated'.
"""
import json
import logging
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWKClientError

from app.config import settings

log = logging.getLogger(__name__)

_bearer = HTTPBearer(auto_error=False)

# Algorithms we accept — pin explicitly, never trust the token's alg header.
_ALLOWED_ALGORITHMS = ["RS256", "ES256"]
_FALLBACK_ALGORITHMS = ["HS256"]

_jwks_client: PyJWKClient | None = None


def _get_jwks_client() -> PyJWKClient | None:
    global _jwks_client
    if _jwks_client is None and settings.supabase_url:
        jwks_uri = f"{settings.supabase_url}/auth/v1/.well-known/jwks.json"
        # cache_keys=True: re-fetches on unknown kid automatically
        _jwks_client = PyJWKClient(jwks_uri, cache_keys=True)
    return _jwks_client


@dataclass
class AuthUser:
    user_id: str
    email: str | None
    claims: dict  # raw verified payload — passed to DB layer for set_config


def verify_access_token(token: str) -> AuthUser:
    expected_iss = f"{settings.supabase_url}/auth/v1" if settings.supabase_url else None

    # --- JWKS path (primary) ---
    client = _get_jwks_client()
    if client:
        try:
            signing_key = client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=_ALLOWED_ALGORITHMS,
                audience="authenticated",
                issuer=expected_iss,
            )
            _validate_claims(payload, expected_iss)
            return _build_user(payload)
        except PyJWKClientError as e:
            log.debug("JWKS lookup failed: %s", e)
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
        except jwt.InvalidTokenError as e:
            log.debug("JWKS decode failed, trying HS256 fallback: %s", e)

    # --- HS256 shared-secret fallback ---
    if settings.supabase_jwt_secret:
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=_FALLBACK_ALGORITHMS,
                audience="authenticated",
                issuer=expected_iss,
            )
            _validate_claims(payload, expected_iss)
            return _build_user(payload)
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
        except jwt.InvalidTokenError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token: {e}",
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Auth not configured — set SUPABASE_URL or SUPABASE_JWT_SECRET",
    )


def _validate_claims(payload: dict, expected_iss: str | None) -> None:
    if expected_iss and payload.get("iss") != expected_iss:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token issuer mismatch",
        )
    aud = payload.get("aud")
    if aud != "authenticated":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token audience mismatch",
        )
    role = payload.get("role") or ""
    if role != "authenticated":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token must be for an authenticated user (not anon/service_role)",
        )


def _build_user(payload: dict) -> AuthUser:
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing sub")
    return AuthUser(
        user_id=user_id,
        email=payload.get("email"),
        claims=payload,
    )


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------

async def require_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthUser:
    """Require a valid Supabase JWT. Returns AuthUser or raises 401."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_access_token(credentials.credentials)


async def optional_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthUser | None:
    """Verify a JWT if present; return None for anonymous requests."""
    if not credentials:
        return None
    try:
        return verify_access_token(credentials.credentials)
    except HTTPException:
        return None


def claims_json(user: AuthUser) -> str:
    """Serialize JWT claims for set_config('request.jwt.claims', ...)."""
    return json.dumps(user.claims)
