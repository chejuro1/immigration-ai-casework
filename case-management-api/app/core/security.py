
import logging
import os
from dataclasses import dataclass

import jwt
from jwt import PyJWKClient

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


# ---------------------------------------------------------
# Logging
# ---------------------------------------------------------

logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# Microsoft Entra ID configuration
# ---------------------------------------------------------

TENANT_ID = os.getenv("ENTRA_TENANT_ID")
API_AUDIENCE = os.getenv("ENTRA_API_AUDIENCE")

if not TENANT_ID:
    raise RuntimeError("ENTRA_TENANT_ID environment variable is missing")

if not API_AUDIENCE:
    raise RuntimeError("ENTRA_API_AUDIENCE environment variable is missing")


ISSUER = f"https://login.microsoftonline.com/{TENANT_ID}/v2.0"

JWKS_URL = (
    f"https://login.microsoftonline.com/{TENANT_ID}/discovery/v2.0/keys"
)


# Microsoft Entra public signing keys
jwks_client = PyJWKClient(JWKS_URL)


# HTTP Bearer authentication
bearer_scheme = HTTPBearer(auto_error=False)


# ---------------------------------------------------------
# Authenticated user model
# ---------------------------------------------------------

@dataclass
class CurrentUser:
    user_id: str
    roles: list[str]
    claims: dict


# ---------------------------------------------------------
# Authenticate and validate Entra access token
# ---------------------------------------------------------

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> CurrentUser:

    # 1. Verify that a Bearer token was supplied
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer access token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials

    try:
        # 2. Retrieve the signing key from Microsoft Entra JWKS
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        # 3. Validate signature and standard claims
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=API_AUDIENCE,
            issuer=ISSUER,
            options={
                "require": ["exp", "iat", "iss", "aud"],
            },
        )

    except jwt.ExpiredSignatureError:
        logger.warning("Entra authentication failed: token expired")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )

    except jwt.InvalidAudienceError:
        logger.warning("Entra authentication failed: invalid audience")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token audience",
            headers={"WWW-Authenticate": "Bearer"},
        )

    except jwt.InvalidIssuerError:
        logger.warning("Entra authentication failed: invalid issuer")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token issuer",
            headers={"WWW-Authenticate": "Bearer"},
        )

    except jwt.InvalidSignatureError:
        logger.warning("Entra authentication failed: invalid signature")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token signature",
            headers={"WWW-Authenticate": "Bearer"},
        )

    except jwt.PyJWTError as exc:
        logger.warning(
            "Entra authentication failed: %s",
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    except Exception:
        logger.exception("Unexpected Entra authentication failure")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to validate access token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 4. Extract authenticated user identity
    user_id = claims.get("oid") or claims.get("sub")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token does not contain a user identity",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 5. Extract application roles
    roles = claims.get("roles", [])

    if not isinstance(roles, list) or not all(
        isinstance(role, str) for role in roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid application roles claim",
        )

    # 6. Safe diagnostic logging; never log the bearer token
    logger.debug(
        "JWT CLAIM DIAGNOSTICS: oid=%s, aud=%s, roles=%s, appid=%s",
        claims.get("oid"),
        claims.get("aud"),
        roles,
        claims.get("appid"),
    )

    # 7. Return authenticated user
    return CurrentUser(
        user_id=user_id,
        roles=roles,
        claims=claims,
    )
