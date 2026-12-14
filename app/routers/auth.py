from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, HTTPException, status

from app.core.config import settings
from app.core.deps import CurrentUser, DbSession
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models import RefreshToken, User
from app.schemas.auth import LoginRequest, RefreshRequest, SignupRequest

router = APIRouter(tags=["auth"])


def issue_tokens(db: DbSession, user_id: int):
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.expires_at < datetime.now(timezone.utc),
    ).delete()
    refresh_token, expires_at = create_refresh_token(user_id)
    db.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hash_token(refresh_token),
            expires_at=expires_at,
        )
    )
    db.commit()
    return {
        "access_token": create_access_token(user_id),
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(request: SignupRequest, db: DbSession):
    email = request.email.lower()
    existing_user = db.query(User).filter(User.email == email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user = User(
        email=email,
        first_name=request.first_name,
        last_name=request.last_name,
        hashed_password=hash_password(request.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "email": user.email,
        "firstName": user.first_name,
        "lastName": user.last_name,
    }


@router.post("/login")
def login(request: LoginRequest, db: DbSession):
    user = db.query(User).filter(User.email == request.email.lower()).first()
    password_matches = user is not None and verify_password(
        request.password, user.hashed_password
    )
    if not password_matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    return issue_tokens(db, user.id)


@router.post("/refresh")
def refresh(request: RefreshRequest, db: DbSession):
    invalid_token = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
    )
    try:
        payload = jwt.decode(
            request.refresh_token,
            settings.AUTH_SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise invalid_token
    if payload.get("type") != "refresh":
        raise invalid_token

    stored_token = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == hash_token(request.refresh_token))
        .first()
    )
    user = db.query(User).filter(User.id == user_id).first()
    if stored_token is None or user is None:
        raise invalid_token

    db.delete(stored_token)
    return issue_tokens(db, user.id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: RefreshRequest, db: DbSession):
    db.query(RefreshToken).filter(
        RefreshToken.token_hash == hash_token(request.refresh_token)
    ).delete()
    db.commit()


@router.get("/users/me")
def get_user_details(current_user: CurrentUser):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "firstName": current_user.first_name,
        "lastName": current_user.last_name,
    }
