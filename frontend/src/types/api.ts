export interface HealthResponse {
  status: 'ok' | 'degraded'
  service: string
  version: string
  database: 'connected' | 'not_configured' | 'unreachable'
  dataset_loaded: boolean
}

export interface AuthResponse {
  token: string
  token_type: string
  user_id: number
  email: string
  full_name: string
}

export interface UserProfile {
  user_id: number
  email: string
  full_name: string
  diet: string
  allergens: string[]
  default_budget: number | null
  city: string | null
  delivery_address: string | null
  updated_at: string
}

export interface Restaurant {
  id: string
  name: string
  city: string
  cuisine: string
  description: string
  lat: number
  lng: number
  rating: number
  open_hours: string
  is_open: boolean
  price_band: number
  estimated_delivery_mins: number | null
}

export interface Dish {
  id: string
  restaurant_id: string
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg' | string
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  price: number
  prep_minutes: number
  rating: number
}

export interface RestaurantMenuResponse {
  restaurant: Restaurant
  dishes: Dish[]
  total_dishes: number
}

export interface CartItem {
  id: number
  dish_id: string
  name: string
  veg_type: string
  jain_friendly: boolean
  allergens: string[]
  unit_price: number
  quantity: number
  line_total: number
  prep_minutes: number
}

export interface Cart {
  id: number
  user_id: number
  restaurant: Restaurant | null
  items: CartItem[]
  total_items: number
  subtotal: number
  estimated_delivery_mins: number | null
}

export interface OrderPreviewItem {
  dish_id: string
  name: string
  quantity: number
  unit_price: number
  line_total: number
}

export interface OrderPreview {
  confirmation_id: string
  restaurant_id: string
  restaurant_name: string
  items: OrderPreviewItem[]
  total_price: number
  eta_minutes: number
  delivery_address: string | null
  status: string
  created_at: string
  expires_at: string
}

export interface OrderItem {
  dish_id: string
  dish_name: string
  quantity: number
  unit_price: number
  line_total: number
}

export interface Order {
  id: number
  user_id: number
  restaurant_id: string
  restaurant_name: string
  confirmation_id: string | null
  status: 'PLACED' | 'ACCEPTED' | 'PREPARING' | 'OUT_FOR_DELIVERY' | 'DELIVERED' | 'CANCELLED' | string
  total_amount: number
  delivery_address: string | null
  eta_minutes: number | null
  items: OrderItem[]
  created_at: string
  updated_at: string
  cancellable: boolean
}

export interface GenieToolEvent {
  tool: string
  ok: boolean
  summary: string
}

export interface GenieMessage {
  id: number
  role: 'user' | 'assistant' | string
  content: string
  tool_events: GenieToolEvent[]
  created_at: string
}

export interface GenieConversationSummary {
  id: number
  title: string
  memory_state: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface GenieConversationDetail extends GenieConversationSummary {
  messages: GenieMessage[]
}

export type GenieStreamEvent =
  | { type: 'tool_start'; tool: string; label: string }
  | { type: 'tool_result'; tool: string; ok: boolean; summary: string }
  | { type: 'cart_updated' }
  | { type: 'token'; text: string }
  | {
      type: 'done'
      conversation_id: number
      message_id: number
      memory_state: Record<string, unknown>
    }
  | { type: 'error'; message: string }
