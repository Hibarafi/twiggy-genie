import type {
  AuthResponse,
  Cart,
  GenieConversationDetail,
  GenieConversationSummary,
  GenieStreamEvent,
  HealthResponse,
  Order,
  OrderPreview,
  Restaurant,
  RestaurantMenuResponse,
  UserProfile,
} from '../types/api'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '/api'
const TOKEN_STORAGE_KEY = 'twiggy_genie_token'

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY)
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY)
  }
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  authRequired = false,
): Promise<T> {
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const token = getStoredToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  } else if (authRequired) {
    throw new Error('Please sign in to continue.')
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  })

  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const errBody = (await response.json()) as { detail?: string }
      if (errBody.detail) {
        message = errBody.detail
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message)
  }

  return (await response.json()) as T
}

export function checkBackendHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiFetch<HealthResponse>('/health', { method: 'GET', signal })
}

export function signup(payload: {
  email: string
  password: string
  full_name: string
  diet?: string
  allergens?: string[]
  default_budget?: number | null
  city?: string | null
  delivery_address?: string | null
}): Promise<AuthResponse> {
  return apiFetch<AuthResponse>('/auth/signup', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function login(payload: { email: string; password: string }): Promise<AuthResponse> {
  return apiFetch<AuthResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getProfile(): Promise<UserProfile> {
  return apiFetch<UserProfile>('/profile', { method: 'GET' }, true)
}

export function updateProfile(payload: {
  full_name?: string
  diet?: string
  allergens?: string[]
  default_budget?: number | null
  city?: string | null
  delivery_address?: string | null
}): Promise<UserProfile> {
  return apiFetch<UserProfile>(
    '/profile',
    {
      method: 'PUT',
      body: JSON.stringify(payload),
    },
    true,
  )
}

export interface RestaurantFilters {
  city?: string
  cuisine?: string
  is_open?: boolean
  min_rating?: number
  max_price_band?: number
  veg_only?: boolean
  jain_only?: boolean
  q?: string
  limit?: number
}

export function listRestaurants(filters: RestaurantFilters = {}): Promise<Restaurant[]> {
  const params = new URLSearchParams()
  if (filters.city) params.set('city', filters.city)
  if (filters.cuisine) params.set('cuisine', filters.cuisine)
  if (filters.is_open !== undefined) params.set('is_open', String(filters.is_open))
  if (filters.min_rating !== undefined) params.set('min_rating', String(filters.min_rating))
  if (filters.max_price_band !== undefined) {
    params.set('max_price_band', String(filters.max_price_band))
  }
  if (filters.veg_only) params.set('veg_only', 'true')
  if (filters.jain_only) params.set('jain_only', 'true')
  if (filters.q) params.set('q', filters.q)
  if (filters.limit) params.set('limit', String(filters.limit))

  const qs = params.toString()
  return apiFetch<Restaurant[]>(`/restaurants${qs ? `?${qs}` : ''}`)
}

export interface MenuFilters {
  veg_type?: string
  jain_friendly?: boolean
  max_spice_level?: number
  max_price?: number
  exclude_allergens?: string[]
}

export function getRestaurantMenu(
  restaurantId: string,
  filters: MenuFilters = {},
): Promise<RestaurantMenuResponse> {
  const params = new URLSearchParams()
  if (filters.veg_type) params.set('veg_type', filters.veg_type)
  if (filters.jain_friendly) params.set('jain_friendly', 'true')
  if (filters.max_spice_level !== undefined) {
    params.set('max_spice_level', String(filters.max_spice_level))
  }
  if (filters.max_price !== undefined) params.set('max_price', String(filters.max_price))
  if (filters.exclude_allergens?.length) {
    params.set('exclude_allergens', filters.exclude_allergens.join(','))
  }
  const qs = params.toString()
  return apiFetch<RestaurantMenuResponse>(
    `/restaurants/${encodeURIComponent(restaurantId)}/menu${qs ? `?${qs}` : ''}`,
  )
}

export function getCart(): Promise<Cart> {
  return apiFetch<Cart>('/cart', { method: 'GET' }, true)
}

export function addCartItem(dishId: string, quantity = 1): Promise<Cart> {
  return apiFetch<Cart>(
    '/cart/items',
    {
      method: 'POST',
      body: JSON.stringify({ dish_id: dishId, quantity }),
    },
    true,
  )
}

export function updateCartItem(itemId: number, quantity: number): Promise<Cart> {
  return apiFetch<Cart>(
    `/cart/items/${itemId}`,
    {
      method: 'PUT',
      body: JSON.stringify({ quantity }),
    },
    true,
  )
}

export function deleteCartItem(itemId: number): Promise<Cart> {
  return apiFetch<Cart>(`/cart/items/${itemId}`, { method: 'DELETE' }, true)
}

export function clearCart(): Promise<Cart> {
  return apiFetch<Cart>('/cart', { method: 'DELETE' }, true)
}

export function previewOrder(deliveryAddress?: string): Promise<OrderPreview> {
  return apiFetch<OrderPreview>(
    '/orders/preview',
    {
      method: 'POST',
      body: JSON.stringify({ delivery_address: deliveryAddress || null }),
    },
    true,
  )
}

export function placeOrder(
  confirmationId: string,
  deliveryAddress?: string,
): Promise<Order> {
  return apiFetch<Order>(
    '/orders',
    {
      method: 'POST',
      body: JSON.stringify({
        confirmation_id: confirmationId,
        delivery_address: deliveryAddress || null,
      }),
    },
    true,
  )
}

export function listOrders(): Promise<Order[]> {
  return apiFetch<Order[]>('/orders', { method: 'GET' }, true)
}

export function getOrder(orderId: number): Promise<Order> {
  return apiFetch<Order>(`/orders/${orderId}`, { method: 'GET' }, true)
}

export function cancelOrder(orderId: number): Promise<Order> {
  return apiFetch<Order>(`/orders/${orderId}/cancel`, { method: 'POST' }, true)
}

export function listGenieConversations(): Promise<GenieConversationSummary[]> {
  return apiFetch<GenieConversationSummary[]>('/genie/conversations', { method: 'GET' }, true)
}

export function getGenieConversation(conversationId: number): Promise<GenieConversationDetail> {
  return apiFetch<GenieConversationDetail>(
    `/genie/conversations/${conversationId}`,
    { method: 'GET' },
    true,
  )
}

export function deleteGenieConversation(conversationId: number): Promise<void> {
  const token = getStoredToken()
  return fetch(`${API_BASE_URL}/genie/conversations/${conversationId}`, {
    method: 'DELETE',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  }).then((res) => {
    if (!res.ok) throw new Error(`Failed to delete conversation (${res.status})`)
  })
}

export async function streamGenieChat(
  payload: { conversation_id?: number | null; message: string },
  onEvent: (event: GenieStreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getStoredToken()
  if (!token) {
    throw new Error('Please sign in to chat with Genie.')
  }

  const response = await fetch(`${API_BASE_URL}/genie/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
    signal,
  })

  if (!response.ok || !response.body) {
    let message = `Genie request failed (${response.status})`
    try {
      const errBody = (await response.json()) as { detail?: string }
      if (errBody.detail) message = errBody.detail
    } catch {
      // ignore non-JSON body
    }
    throw new Error(message)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n\n')
    buffer = lines.pop() ?? ''

    for (const chunk of lines) {
      const trimmed = chunk.trim()
      if (!trimmed.startsWith('data:')) continue
      const jsonStr = trimmed.slice(5).trim()
      if (!jsonStr) continue
      const parsed = JSON.parse(jsonStr) as GenieStreamEvent
      onEvent(parsed)
    }
  }
}
