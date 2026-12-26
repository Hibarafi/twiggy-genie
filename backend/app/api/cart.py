"""Authenticated shopping cart endpoints with backend safety enforcement."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.food import Cart, CartItem, Dish, Restaurant, User
from app.schemas.api import (
    CartItemAddRequest,
    CartItemOut,
    CartItemUpdateRequest,
    CartOut,
    RestaurantOut,
)
from app.services.commerce import (
    calculate_eta_minutes,
    get_or_create_cart,
    get_or_create_profile,
    validate_budget,
    validate_dish_for_profile,
    validate_restaurant_open,
)

router = APIRouter(prefix="/cart", tags=["cart"])


def _build_cart_response(db: Session, cart: Cart) -> CartOut:
    items_out: list[CartItemOut] = []
    subtotal = 0.0
    total_items = 0
    max_prep = 0

    for item in cart.items:
        dish = item.dish or db.query(Dish).filter(Dish.id == item.dish_id).first()
        if dish is None:
            continue
        line_total = round(dish.price * item.quantity, 2)
        subtotal += line_total
        total_items += item.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        items_out.append(
            CartItemOut(
                id=item.id,
                dish_id=dish.id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=dish.allergens or [],
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=line_total,
                prep_minutes=dish.prep_minutes,
            )
        )

    restaurant_out: RestaurantOut | None = None
    eta: int | None = None
    if cart.restaurant_id and items_out:
        restaurant = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
        if restaurant is not None:
            eta = calculate_eta_minutes(restaurant, prep_minutes=max_prep or 20)
            restaurant_out = RestaurantOut.model_validate(restaurant)
            restaurant_out.estimated_delivery_mins = eta

    return CartOut(
        id=cart.id,
        user_id=cart.user_id,
        restaurant=restaurant_out,
        items=items_out,
        total_items=total_items,
        subtotal=round(subtotal, 2),
        estimated_delivery_mins=eta,
    )


@router.get("", response_model=CartOut)
def get_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Return the authenticated user's cart."""
    cart = get_or_create_cart(db, current_user.id)
    db.commit()
    db.refresh(cart)
    return _build_cart_response(db, cart)


@router.post("/items", response_model=CartOut, status_code=status.HTTP_201_CREATED)
def add_cart_item(
    payload: CartItemAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Add a dish to the user's cart after enforcing diet, allergens, budget, and open status."""
    dish = db.query(Dish).filter(Dish.id == payload.dish_id).first()
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish '{payload.dish_id}' not found",
        )

    restaurant = db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{dish.restaurant_id}' not found",
        )

    validate_restaurant_open(restaurant)
    profile = get_or_create_profile(db, current_user.id)
    validate_dish_for_profile(dish, profile)

    cart = get_or_create_cart(db, current_user.id)
    if cart.items and cart.restaurant_id and cart.restaurant_id != restaurant.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Your cart contains items from another restaurant. "
                "Clear your cart before ordering from a different restaurant."
            ),
        )

    existing_item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
        .first()
    )

    projected_subtotal = 0.0
    for item in cart.items:
        item_dish = item.dish or db.query(Dish).filter(Dish.id == item.dish_id).first()
        if item_dish is None:
            continue
        if existing_item is not None and item.id == existing_item.id:
            projected_subtotal += item_dish.price * (item.quantity + payload.quantity)
        else:
            projected_subtotal += item_dish.price * item.quantity

    if existing_item is None:
        projected_subtotal += dish.price * payload.quantity

    validate_budget(round(projected_subtotal, 2), profile)

    cart.restaurant_id = restaurant.id
    cart.updated_at = datetime.now(timezone.utc)
    if existing_item is None:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=payload.quantity))
    else:
        existing_item.quantity += payload.quantity

    db.commit()
    db.refresh(cart)
    return _build_cart_response(db, cart)


@router.put("/items/{item_id}", response_model=CartOut)
def update_cart_item(
    item_id: int,
    payload: CartItemUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Update the quantity of an item in the authenticated user's cart."""
    cart = get_or_create_cart(db, current_user.id)
    item = (
        db.query(CartItem)
        .filter(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .first()
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found",
        )

    if payload.quantity == 0:
        db.delete(item)
        db.flush()
        remaining = db.query(CartItem).filter(CartItem.cart_id == cart.id).count()
        if remaining == 0:
            cart.restaurant_id = None
    else:
        profile = get_or_create_profile(db, current_user.id)
        projected_subtotal = 0.0
        for ci in cart.items:
            ci_dish = ci.dish or db.query(Dish).filter(Dish.id == ci.dish_id).first()
            if ci_dish is None:
                continue
            qty = payload.quantity if ci.id == item.id else ci.quantity
            projected_subtotal += ci_dish.price * qty
        validate_budget(round(projected_subtotal, 2), profile)
        item.quantity = payload.quantity

    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cart)
    return _build_cart_response(db, cart)


@router.delete("/items/{item_id}", response_model=CartOut)
def delete_cart_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Remove a single item from the authenticated user's cart."""
    cart = get_or_create_cart(db, current_user.id)
    item = (
        db.query(CartItem)
        .filter(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .first()
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found",
        )

    db.delete(item)
    db.flush()
    remaining = db.query(CartItem).filter(CartItem.cart_id == cart.id).count()
    if remaining == 0:
        cart.restaurant_id = None
    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cart)
    return _build_cart_response(db, cart)


@router.delete("", response_model=CartOut)
def clear_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Clear all items from the authenticated user's cart."""
    cart = get_or_create_cart(db, current_user.id)
    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
    cart.restaurant_id = None
    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cart)
    return _build_cart_response(db, cart)
