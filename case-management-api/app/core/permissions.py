from fastapi import Depends, HTTPException

from app.core.security import (
    CurrentUser,
    get_current_user,
)


def require_administrator(
    current_user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:

    if "Administrator" not in current_user.roles:
        raise HTTPException(
            status_code=403,
            detail="Administrator role required",
        )

    return current_user
