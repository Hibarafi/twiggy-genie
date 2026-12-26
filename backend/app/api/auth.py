"""Authentication and evaluation token endpoints."""

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.food import Cart, User, UserProfile
from app.schemas.api import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    SignupRequest,
)

router = APIRouter(tags=["auth"])


def _normalize_email(email: str) -> str:
    return email.strip().lower()


@router.post("/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Register a new user with profile and isolated cart."""
    email = _normalize_email(payload.email)
    existing = db.query(User).filter(User.email == email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_eval_user=False,
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        diet=payload.diet.strip().lower(),
        allergens=[a.strip().lower() for a in payload.allergens if a.strip()],
        default_budget=payload.default_budget,
        city=payload.city.strip() if payload.city else None,
        delivery_address=payload.delivery_address.strip() if payload.delivery_address else None,
    )
    cart = Cart(user_id=user.id)
    db.add(profile)
    db.add(cart)
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return AuthResponse(
        token=token,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
    )


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Authenticate an existing user and issue a JWT bearer token."""
    email = _normalize_email(payload.email)
    user = db.query(User).filter(User.email == email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(user)
    return AuthResponse(
        token=token,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
    )


@router.post("/eval/token", response_model=EvalTokenResponse, status_code=status.HTTP_201_CREATED)
def create_eval_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    """Create a fresh isolated user + profile for evaluation and return a bearer token."""
    eval_uid = uuid.uuid4().hex[:12]
    user = User(
        email=f"eval-{eval_uid}@twiggy-genie.local",
        full_name=f"Eval User {eval_uid}",
        hashed_password=hash_password(secrets.token_urlsafe(24)),
        is_eval_user=True,
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        diet=payload.diet.strip().lower(),
        allergens=[a.strip().lower() for a in payload.allergens if a.strip()],
        default_budget=payload.budget,
        city=payload.city.strip() if payload.city else None,
        delivery_address=payload.delivery_address.strip() if payload.delivery_address else None,
    )
    cart = Cart(user_id=user.id)
    db.add(profile)
    db.add(cart)
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return EvalTokenResponse(token=token)
