"""Restaurant and menu query endpoints with ETA and dietary filtering."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import exists, func, or_
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.food import Dish, Restaurant
from app.schemas.api import DishOut, RestaurantMenuResponse, RestaurantOut
from app.services.commerce import calculate_eta_minutes

router = APIRouter(prefix="/restaurants", tags=["restaurants"])


def _to_restaurant_out(
    restaurant: Restaurant,
    avg_prep_mins: int,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> RestaurantOut:
    out = RestaurantOut.model_validate(restaurant)
    out.estimated_delivery_mins = calculate_eta_minutes(
        restaurant,
        prep_minutes=avg_prep_mins,
        user_lat=user_lat,
        user_lng=user_lng,
    )
    return out


@router.get("", response_model=list[RestaurantOut])
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    is_open: bool | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    veg_only: bool | None = None,
    jain_only: bool | None = None,
    q: str | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    limit: int = Query(default=120, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[RestaurantOut]:
    """List restaurants matching search, dietary, price, rating, and city filters."""
    query = db.query(Restaurant)

    if city:
        query = query.filter(Restaurant.city.ilike(city.strip()))
    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if is_open is not None:
        query = query.filter(Restaurant.is_open == is_open)
    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)
    if max_price_band is not None:
        query = query.filter(Restaurant.price_band <= max_price_band)
    if veg_only:
        query = query.filter(
            exists().where(
                (Dish.restaurant_id == Restaurant.id) & (Dish.veg_type == "veg")
            )
        )
    if jain_only:
        query = query.filter(
            exists().where(
                (Dish.restaurant_id == Restaurant.id) & (Dish.jain_friendly.is_(True))
            )
        )
    if q:
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Restaurant.name.ilike(term),
                Restaurant.cuisine.ilike(term),
                Restaurant.city.ilike(term),
            )
        )

    restaurants = query.order_by(Restaurant.id.asc()).offset(offset).limit(limit).all()
    if not restaurants:
        return []

    restaurant_ids = [r.id for r in restaurants]
    prep_rows = (
        db.query(Dish.restaurant_id, func.avg(Dish.prep_minutes))
        .filter(Dish.restaurant_id.in_(restaurant_ids))
        .group_by(Dish.restaurant_id)
        .all()
    )
    avg_prep_map = {rid: round(avg_val) for rid, avg_val in prep_rows if avg_val is not None}

    return [
        _to_restaurant_out(
            r,
            avg_prep_mins=avg_prep_map.get(r.id, 20),
            user_lat=user_lat,
            user_lng=user_lng,
        )
        for r in restaurants
    ]


@router.get("/{restaurant_id}", response_model=RestaurantOut)
def get_restaurant(
    restaurant_id: str,
    user_lat: float | None = None,
    user_lng: float | None = None,
    db: Session = Depends(get_db),
) -> RestaurantOut:
    """Fetch a single restaurant by its dataset ID (e.g. R001)."""
    restaurant = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found",
        )
    avg_prep = (
        db.query(func.avg(Dish.prep_minutes))
        .filter(Dish.restaurant_id == restaurant_id)
        .scalar()
    )
    return _to_restaurant_out(
        restaurant,
        avg_prep_mins=round(avg_prep) if avg_prep is not None else 20,
        user_lat=user_lat,
        user_lng=user_lng,
    )


@router.get("/{restaurant_id}/menu", response_model=RestaurantMenuResponse)
def get_restaurant_menu(
    restaurant_id: str,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    min_spice_level: int | None = Query(default=None, ge=1, le=5),
    max_spice_level: int | None = Query(default=None, ge=1, le=5),
    max_price: float | None = Query(default=None, gt=0),
    exclude_allergens: str | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    db: Session = Depends(get_db),
) -> RestaurantMenuResponse:
    """Fetch a restaurant's menu dishes with dietary, spice, price, and allergen filters."""
    restaurant = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found",
        )

    dish_query = db.query(Dish).filter(Dish.restaurant_id == restaurant_id)
    if veg_type:
        dish_query = dish_query.filter(Dish.veg_type == veg_type.strip().lower())
    if jain_friendly is not None:
        dish_query = dish_query.filter(Dish.jain_friendly == jain_friendly)
    if min_spice_level is not None:
        dish_query = dish_query.filter(Dish.spice_level >= min_spice_level)
    if max_spice_level is not None:
        dish_query = dish_query.filter(Dish.spice_level <= max_spice_level)
    if max_price is not None:
        dish_query = dish_query.filter(Dish.price <= max_price)

    dishes = dish_query.order_by(Dish.id.asc()).all()

    if exclude_allergens:
        blocked = {a.strip().lower() for a in exclude_allergens.split(",") if a.strip()}
        if blocked:
            dishes = [
                d
                for d in dishes
                if not any(allergen.lower() in blocked for allergen in (d.allergens or []))
            ]

    avg_prep = (
        round(sum(d.prep_minutes for d in dishes) / len(dishes))
        if dishes
        else 20
    )

    return RestaurantMenuResponse(
        restaurant=_to_restaurant_out(
            restaurant,
            avg_prep_mins=avg_prep,
            user_lat=user_lat,
            user_lng=user_lng,
        ),
        dishes=[DishOut.model_validate(d) for d in dishes],
        total_dishes=len(dishes),
    )
