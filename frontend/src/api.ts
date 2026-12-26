export type Account = {
  id: string
  email: string | null
}

type LoginResponse = {
  access_token: string
  token_type: string
}

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export async function requestJson<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetch(path, options)
  const data = await response.json().catch(() => null)

  if (!response.ok) {
    const message = typeof data?.detail === 'string'
      ? data.detail
      : `Request failed (${response.status})`

    throw new ApiError(message, response.status)
  }

  if (data === null) {
    throw new Error('The server returned an invalid response.')
  }

  return data
}

export async function login(email: string, password: string, remember: boolean): Promise<string> {
  const result = await requestJson<LoginResponse>('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: email.trim(), password, remember }),
  })

  return result.access_token
}

export function getAccount(token: string): Promise<Account> {
  return requestJson<Account>('/api/auth/me', {
    headers: { Authorization: `Bearer ${token}` },
  })
}

export type SignupProfile = {
  city: string
  address: string
  diet: string
  allergens: string[]
  budget: number
}

export function profileFields(fields: FormData): SignupProfile {
  return {
    city: String(fields.get('city')),
    address: String(fields.get('address')).trim(),
    diet: String(fields.get('diet')),
    allergens: fields.getAll('allergens').map(String),
    budget: Number(fields.get('budget')),
  }
}

export type Settings = { email: string | null; profile: SignupProfile }

export function getSettings(token: string, signal: AbortSignal) {
  return requestJson<Settings>('/api/auth/profile', {
    signal, cache: 'no-store', headers: { Authorization: `Bearer ${token}` },
  })
}

export function saveSettings(token: string, settings: Settings, current: string, password: string) {
  return requestJson<Settings>('/api/auth/profile', {
    method: 'PUT',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...settings,
      current_password: current || undefined,
      new_password: password || undefined,
    }),
  })
}

export function signup(email: string, password: string, profile: SignupProfile) {
  return requestJson<Account>('/api/auth/signup', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, profile }),
  })
}

export type Cart = {
  cart_version: number
  items: {
    item_id: string
    guest_label?: string | null
    dish_name: string
    restaurant_name?: string
    selected_spice_level?: number | null
    removed_ingredients?: string[]
    special_instructions?: string | null
    quantity: number
    unit_price: number
    line_total: number
  }[]
  pricing: {
    food_subtotal: number
    platform_fee: number
    gst: number
    delivery_fee: number
    total: number
  }
  above_default_budget: boolean
  requires_extra_confirmation: boolean
}

export function getCart(token: string, signal: AbortSignal) {
  return requestJson<Cart>('/api/cart', {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  })
}

export function removeCartItem(token: string, itemId: string) {
  return requestJson<Cart>(`/api/cart/items/${encodeURIComponent(itemId)}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  })
}

export type PlacedOrder = {
  receipt?: Cart
  placed_at?: string
  order_id: string
  delivery_address: string | null
  delivery_city: string
  total: number
  eta_minutes: number
  cancel_until: string
}

export type OrderTracking = PlacedOrder & {
  status:
    | 'PLACED'
    | 'ACCEPTED'
    | 'PREPARING'
    | 'OUT_FOR_DELIVERY'
    | 'DELIVERED'
    | 'CANCELLED'
  delivery_started_at: string
  simulated_delivery_at: string
  remaining_eta_minutes: number
  can_cancel: boolean
}

export function trackOrder(token: string, orderId: string, signal: AbortSignal) {
  return requestJson<OrderTracking>(`/api/orders/${orderId}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  })
}

export function cancelOrder(token: string, orderId: string) {
  return requestJson<OrderTracking>(`/api/orders/${orderId}/cancel`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  })
}

export type Point = [number, number]

export type RiderRoute = {
  stops: Point[]
  path: Point[]
  source: 'geoapify' | 'direct'
  estimated_destination: boolean
}

export function getRiderRoute(
  token: string,
  orderId: string,
  signal: AbortSignal,
) {
  return requestJson<RiderRoute>(`/api/orders/${orderId}/route`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  })
}
export type DeliveryPoint = {
  city: string
  address: string | null
  latitude: number
  longitude: number
  is_estimate: boolean
}

type Coordinates = {
  latitude: number
  longitude: number
}

export function resolveLocation(
  token: string,
  input: { address: string } | Coordinates,
  signal: AbortSignal,
) {
  return requestJson<DeliveryPoint[]>('/api/location/resolve', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(input),
    signal,
  })
}

export function saveWrittenAddress(token: string, address: string) {
  return requestJson<DeliveryPoint>('/api/location/address', {
    method: 'PUT',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ address }),
  })
}

export function saveLocation(token: string, pin: Point, address: string) {
  return requestJson<DeliveryPoint>('/api/location', {
    method: 'PUT',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      latitude: pin[0],
      longitude: pin[1],
      address,
    }),
  })
}
export function getLocation(token: string, signal: AbortSignal) {
  return requestJson<DeliveryPoint>('/api/location', {
    headers: { Authorization: `Bearer ${token}` },
    cache: 'no-store',
    signal,
  })
}


export async function restoreSession(signal: AbortSignal) {
  const result = await requestJson<{ access_token: string | null }>('/api/auth/session', {
    method: 'POST', signal, cache: 'no-store',
  })
  return result.access_token
}

export function logout() {
  return requestJson('/api/auth/logout', { method: 'POST' })
}

export function accountRequest<T>(token: string, path: string, options: RequestInit = {}) {
  return requestJson<T>('/api/' + path, {
    ...options,
    cache: 'no-store',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
  })
}

export type SavedAddress = {
  id: string
  label: string
  city: string
  address: string
  active: boolean
  pinned: boolean
}

export type PastOrder = {
  order_id: string
  status: OrderTracking['status']
  placed_at: string
  total: number
  delivery_address: string | null
  delivery_city: string
  pricing: Cart['pricing'] | null
  items: { name: string; quantity: number; unit_price: number; restaurant: string }[]
}
