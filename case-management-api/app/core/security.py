
import os
import logging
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


ISSUER = (
    f"https://login.microsoftonline.com/{TENANT_ID}/v2.0"
)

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

    except jwt.InvalidAudienceError as exc:

        # Temporary diagnostic logging
        try:
            unverified_claims = jwt.decode(
                token,
                options={
                    "verify_signature": False,
                    "verify_aud": False,
                    "verify_iss": False,
                },
            )

            received_audience = unverified_claims.get("aud")

        except jwt.PyJWTError:
            received_audience = "Unable to decode audience"

        logger.error(
            "AUDIENCE DEBUG: expected=%r, received=%r, error=%s",
            API_AUDIENCE,
            received_audience,
            exc,
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token audience",
        )

    except jwt.InvalidIssuerError:
        logger.warning("Entra authentication failed: invalid issuer")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token issuer",
        )

    except jwt.InvalidSignatureError:
        logger.warning("Entra authentication failed: invalid signature")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token signature",
        )

    except jwt.PyJWTError as exc:
        logger.warning(
            "Entra authentication failed: %s",
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
        )

    except Exception:
        logger.exception("Unexpected Entra authentication failure")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to validate access token",
        )

    # -----------------------------------------------------
    # 4. Extract authenticated user identity
    # -----------------------------------------------------

    user_id = claims.get("oid") or claims.get("sub")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token does not contain a user identity",
        )

    # -----------------------------------------------------
    # 5. Extract application roles
    # -----------------------------------------------------

    roles = claims.get("roles", [])

    if not isinstance(roles, list):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid roles claim",
        )

    # -----------------------------------------------------
    # 6. Return authenticated user
    # -----------------------------------------------------

    current_user = CurrentUser(
        user_id=user_id,
        roles=roles,
    )

    logger.info(
        "Authenticated Entra user: %s; roles: %s",
        user_id,
        roles,
    )

    return current_user
