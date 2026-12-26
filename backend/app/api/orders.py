"""Order preview, confirmation, placement, tracking, and cancellation endpoints."""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.food import (
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
)
from app.schemas.api import (
    OrderItemOut,
    OrderOut,
    OrderPreviewItemOut,
    OrderPreviewRequest,
    OrderPreviewResponse,
    PlaceOrderRequest,
)
from app.services.commerce import (
    calculate_eta_minutes,
    get_or_create_cart,
    get_or_create_profile,
    validate_budget,
    validate_dish_for_profile,
    validate_restaurant_open,
)
from app.services.order_simulator import (
    CANCELLABLE_STATUSES,
    cancel_order_progression,
    schedule_order_progression,
)

router = APIRouter(prefix="/orders", tags=["orders"])


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _to_order_out(db: Session, order: Order) -> OrderOut:
    restaurant = db.query(Restaurant).filter(Restaurant.id == order.restaurant_id).first()
    restaurant_name = restaurant.name if restaurant else order.restaurant_id
    items_out = [
        OrderItemOut(
            dish_id=item.dish_id,
            dish_name=item.dish_name or item.dish_id,
            quantity=item.quantity,
            unit_price=item.unit_price,
            line_total=round(item.unit_price * item.quantity, 2),
        )
        for item in order.items
    ]
    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=restaurant_name,
        confirmation_id=order.confirmation_id,
        status=order.status,
        total_amount=round(order.total_amount, 2),
        delivery_address=order.delivery_address,
        eta_minutes=order.eta_minutes,
        items=items_out,
        created_at=order.created_at,
        updated_at=order.updated_at,
        cancellable=order.status in CANCELLABLE_STATUSES,
    )


@router.post("/preview", response_model=OrderPreviewResponse, status_code=status.HTTP_201_CREATED)
def preview_order(
    payload: OrderPreviewRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewResponse:
    """Validate cart & safety rules and issue a single-use 5-minute confirmation ID."""
    cart = get_or_create_cart(db, current_user.id)
    if not cart.items or not cart.restaurant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your cart is empty.",
        )

    restaurant = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant for cart not found.",
        )
    validate_restaurant_open(restaurant)

    profile = get_or_create_profile(db, current_user.id)
    snapshot: list[dict] = []
    preview_items: list[OrderPreviewItemOut] = []
    total_price = 0.0
    max_prep = 0

    for item in cart.items:
        dish = db.query(Dish).filter(Dish.id == item.dish_id).first()
        if dish is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Dish '{item.dish_id}' is no longer available.",
            )
        validate_dish_for_profile(dish, profile)
        line_total = round(dish.price * item.quantity, 2)
        total_price += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        row = {
            "dish_id": dish.id,
            "name": dish.name,
            "quantity": item.quantity,
            "unit_price": dish.price,
            "line_total": line_total,
        }
        snapshot.append(row)
        preview_items.append(OrderPreviewItemOut(**row))

    total_price = round(total_price, 2)
    validate_budget(total_price, profile)

    eta_minutes = calculate_eta_minutes(restaurant, prep_minutes=max_prep or 20)
    address = (
        payload.delivery_address.strip()
        if payload and payload.delivery_address
        else profile.delivery_address
    )

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.order_confirmation_ttl_minutes)
    confirmation_id = f"cnf_{secrets.token_urlsafe(24)}"

    confirmation = OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=current_user.id,
        restaurant_id=restaurant.id,
        cart_snapshot=snapshot,
        total_price=total_price,
        eta_minutes=eta_minutes,
        delivery_address=address,
        status="PENDING",
        created_at=now,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return OrderPreviewResponse(
        confirmation_id=confirmation.confirmation_id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=preview_items,
        total_price=confirmation.total_price,
        eta_minutes=confirmation.eta_minutes,
        delivery_address=confirmation.delivery_address,
        status=confirmation.status,
        created_at=confirmation.created_at,
        expires_at=confirmation.expires_at,
    )


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Place an order using a valid, unconsumed, non-expired confirmation ID."""
    confirmation = (
        db.query(OrderConfirmation)
        .filter(OrderConfirmation.confirmation_id == payload.confirmation_id)
        .first()
    )
    if confirmation is None or confirmation.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid order confirmation ID.",
        )

    if confirmation.status == "USED" or confirmation.order_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This confirmation ID has already been used.",
        )

    now = datetime.now(timezone.utc)
    if confirmation.status == "EXPIRED" or _ensure_utc(confirmation.expires_at) <= now:
        confirmation.status = "EXPIRED"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order confirmation ID has expired. Please generate a new preview.",
        )

    restaurant = (
        db.query(Restaurant)
        .filter(Restaurant.id == confirmation.restaurant_id)
        .first()
    )
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    validate_restaurant_open(restaurant)

    profile = get_or_create_profile(db, current_user.id)
    recalculated_total = 0.0
    order_items: list[OrderItem] = []

    for snap in confirmation.cart_snapshot:
        dish = db.query(Dish).filter(Dish.id == snap["dish_id"]).first()
        if dish is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Dish '{snap['dish_id']}' is no longer available.",
            )
        validate_dish_for_profile(dish, profile)
        qty = int(snap["quantity"])
        recalculated_total += dish.price * qty
        order_items.append(
            OrderItem(
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=qty,
                unit_price=dish.price,
            )
        )

    recalculated_total = round(recalculated_total, 2)
    validate_budget(recalculated_total, profile)

    address = (
        payload.delivery_address.strip()
        if payload.delivery_address
        else confirmation.delivery_address or profile.delivery_address
    )

    order = Order(
        user_id=current_user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.confirmation_id,
        status="PLACED",
        total_amount=recalculated_total,
        delivery_address=address,
        eta_minutes=confirmation.eta_minutes,
        items=order_items,
    )
    db.add(order)
    db.flush()

    confirmation.status = "USED"
    confirmation.used_at = now
    confirmation.order_id = order.id

    cart = get_or_create_cart(db, current_user.id)
    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
    cart.restaurant_id = None
    cart.updated_at = now

    db.commit()
    db.refresh(order)

    schedule_order_progression(order.id)
    return _to_order_out(db, order)


@router.get("", response_model=list[OrderOut])
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrderOut]:
    """Return order history for the authenticated user."""
    orders = (
        db.query(Order)
        .filter(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .all()
    )
    return [_to_order_out(db, order) for order in orders]


@router.get("/{order_id}", response_model=OrderOut)
def get_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Track a specific order belonging to the authenticated user."""
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == current_user.id)
        .first()
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )
    return _to_order_out(db, order)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Cancel an order if it is still in PLACED or ACCEPTED status."""
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == current_user.id)
        .first()
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order cannot be cancelled once it is {order.status}.",
        )

    order.status = "CANCELLED"
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(order)

    cancel_order_progression(order.id)
    return _to_order_out(db, order)
