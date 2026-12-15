import os
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from . import crud, models
from .database import get_db


_INSECURE_SECRETS = {"", "secret-dev", "dev-secret-key", "change-me", "changeme"}
SECRET = os.getenv("JWT_SECRET", "")
if SECRET in _INSECURE_SECRETS or len(SECRET) < 32:
    if os.getenv("JUTGE_ENV", "production").lower() != "development":
        raise RuntimeError(
            "JWT_SECRET no está configurado o es inseguro (mínimo 32 caracteres aleatorios). "
            "Genera uno con: python3 -c 'import secrets; print(secrets.token_urlsafe(48))'. "
            "Solo en desarrollo local: JUTGE_ENV=development."
        )
    SECRET = SECRET or "secret-dev"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/lti/launch")


def create_access_token(data: dict, expires_delta: int = 60 * 60 * 24) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(seconds=expires_delta)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET, algorithm="HS256")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> models.User:
    try:
        payload = jwt.decode(token, SECRET, algorithms=["HS256"])
        username = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = crud.get_user_by_username(db, username)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def require_teacher(current: models.User = Depends(get_current_user)) -> models.User:
    role = current.role.value if hasattr(current.role, "value") else current.role
    if role != "teacher":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers can perform this action",
        )
    return current


def require_student(current: models.User = Depends(get_current_user)) -> models.User:
    role = current.role.value if hasattr(current.role, "value") else current.role
    if role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students can perform this action",
        )
    return current


def require_authenticated(current: models.User = Depends(get_current_user)) -> models.User:
    return current