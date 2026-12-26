"""Authenticated user profile retrieval and update endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.food import User, UserProfile
from app.schemas.api import ProfileResponse, ProfileUpdateRequest

router = APIRouter(prefix="/profile", tags=["profile"])


def _ensure_profile(db: Session, user: User) -> UserProfile:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _to_response(user: User, profile: UserProfile) -> ProfileResponse:
    return ProfileResponse(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        diet=profile.diet,
        allergens=profile.allergens or [],
        default_budget=profile.default_budget,
        city=profile.city,
        delivery_address=profile.delivery_address,
        updated_at=profile.updated_at,
    )


@router.get("", response_model=ProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Return the authenticated user's profile (strictly isolated to current_user)."""
    profile = _ensure_profile(db, current_user)
    return _to_response(current_user, profile)


@router.put("", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Update the authenticated user's profile preferences and delivery details."""
    profile = _ensure_profile(db, current_user)

    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.diet is not None:
        profile.diet = payload.diet.strip().lower()
    if payload.allergens is not None:
        profile.allergens = [a.strip().lower() for a in payload.allergens if a.strip()]
    if payload.default_budget is not None:
        profile.default_budget = payload.default_budget
    if payload.city is not None:
        profile.city = payload.city.strip()
    if payload.delivery_address is not None:
        profile.delivery_address = payload.delivery_address.strip()

    db.commit()
    db.refresh(current_user)
    db.refresh(profile)
    return _to_response(current_user, profile)
