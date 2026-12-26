"""Backend safety authority and delivery ETA calculations."""

from __future__ import annotations

import math

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.food import Cart, Dish, Restaurant, UserProfile

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def calculate_travel_minutes(
    restaurant: Restaurant,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> int:
    """Estimate travel time in minutes from restaurant coordinates to user or city center."""
    if user_lat is not None and user_lng is not None:
        target_lat, target_lng = user_lat, user_lng
    else:
        target_lat, target_lng = CITY_CENTERS.get(
            restaurant.city.strip().lower(),
            (restaurant.lat, restaurant.lng),
        )

    distance_km = haversine_km(restaurant.lat, restaurant.lng, target_lat, target_lng)
    # ~20 km/h average urban delivery speed (3 mins/km), clamped 8-45 mins
    travel = round(distance_km * 3.0)
    return max(8, min(45, travel))


def calculate_eta_minutes(
    restaurant: Restaurant,
    prep_minutes: int = 20,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> int:
    """Calculate total estimated delivery time (prep_minutes + travel_minutes)."""
    return prep_minutes + calculate_travel_minutes(restaurant, user_lat, user_lng)


def get_or_create_profile(db: Session, user_id: int) -> UserProfile:
    """Fetch or create a UserProfile for the given user."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if profile is None:
        profile = UserProfile(user_id=user_id)
        db.add(profile)
        db.flush()
    return profile


def get_or_create_cart(db: Session, user_id: int) -> Cart:
    """Fetch or create the active Cart for the given user."""
    cart = db.query(Cart).filter(Cart.user_id == user_id).first()
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()
    return cart


def validate_restaurant_open(restaurant: Restaurant) -> None:
    """Reject actions on closed restaurants."""
    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Restaurant '{restaurant.name}' is currently closed and not accepting orders.",
        )


def validate_dish_for_profile(dish: Dish, profile: UserProfile) -> None:
    """Enforce allergen and dietary restrictions on the backend."""
    user_allergens = {a.strip().lower() for a in (profile.allergens or []) if a.strip()}
    dish_allergens = {a.strip().lower() for a in (dish.allergens or []) if a.strip()}
    overlap = sorted(user_allergens & dish_allergens)
    if overlap:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Dish '{dish.name}' contains restricted allergen(s): "
                f"{', '.join(overlap)}."
            ),
        )

    diet = (profile.diet or "any").strip().lower()
    if diet == "veg" and dish.veg_type != "veg":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Dish '{dish.name}' ({dish.veg_type}) violates your vegetarian diet profile.",
        )
    if diet == "jain" and (dish.veg_type != "veg" or not dish.jain_friendly):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Dish '{dish.name}' is not Jain-friendly as required by your profile.",
        )
    if diet == "egg" and dish.veg_type not in {"veg", "egg"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Dish '{dish.name}' ({dish.veg_type}) violates your eggetarian diet profile.",
        )


def validate_budget(total_amount: float, profile: UserProfile) -> None:
    """Enforce the user's configured budget ceiling if set."""
    if profile.default_budget is not None and total_amount > profile.default_budget:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cart total ₹{total_amount:.2f} exceeds your configured budget "
                f"of ₹{profile.default_budget:.2f}."
            ),
        )
