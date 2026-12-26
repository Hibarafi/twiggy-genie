"""Request and response schemas for auth, profile, restaurants, and dishes."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=120)
    diet: str = "any"
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = Field(default=None, gt=0)
    city: str | None = None
    delivery_address: str | None = None


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthResponse(BaseModel):
    token: str
    token_type: str = "bearer"
    user_id: int
    email: str
    full_name: str


class EvalTokenRequest(BaseModel):
    diet: str = "any"
    allergens: list[str] = Field(default_factory=list)
    city: str | None = None
    budget: float | None = Field(default=None, gt=0)
    delivery_address: str | None = None


class EvalTokenResponse(BaseModel):
    token: str


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    email: str
    full_name: str
    diet: str
    allergens: list[str]
    default_budget: float | None
    city: str | None
    delivery_address: str | None
    updated_at: datetime


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: float | None = Field(default=None, gt=0)
    city: str | None = None
    delivery_address: str | None = None


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    estimated_delivery_mins: int | None = None


class DishOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: float
    prep_minutes: int
    rating: float


class RestaurantMenuResponse(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]
    total_dishes: int


class CartItemAddRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=20)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=20)


class CartItemOut(BaseModel):
    id: int
    dish_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    unit_price: float
    quantity: int
    line_total: float
    prep_minutes: int


class CartOut(BaseModel):
    id: int
    user_id: int
    restaurant: RestaurantOut | None = None
    items: list[CartItemOut]
    total_items: int
    subtotal: float
    estimated_delivery_mins: int | None = None


class OrderPreviewRequest(BaseModel):
    delivery_address: str | None = None


class OrderPreviewItemOut(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float
    line_total: float


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    items: list[OrderPreviewItemOut]
    total_price: float
    eta_minutes: int
    delivery_address: str | None
    status: str
    created_at: datetime
    expires_at: datetime


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=8, max_length=128)
    delivery_address: str | None = None


class OrderItemOut(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: float
    line_total: float


class OrderOut(BaseModel):
    id: int
    user_id: int
    restaurant_id: str
    restaurant_name: str
    confirmation_id: str | None
    status: str
    total_amount: float
    delivery_address: str | None
    eta_minutes: int | None
    items: list[OrderItemOut]
    created_at: datetime
    updated_at: datetime
    cancellable: bool
