import { useState } from 'react'
import { CheckCircle2, Clock, Minus, Plus, ShoppingBag, Trash2, X } from 'lucide-react'
import { placeOrder, previewOrder } from '../lib/api'
import type { Cart, Order, OrderPreview } from '../types/api'

interface CartDrawerProps {
  open: boolean
  onClose: () => void
  cart: Cart | null
  signedIn: boolean
  defaultAddress: string | null
  onOpenAuth: () => void
  onUpdateQty: (itemId: number, quantity: number) => Promise<void>
  onClearCart: () => Promise<void>
  onOrderPlaced: (order: Order) => Promise<void>
}

export function CartDrawer({
  open,
  onClose,
  cart,
  signedIn,
  defaultAddress,
  onOpenAuth,
  onUpdateQty,
  onClearCart,
  onOrderPlaced,
}: CartDrawerProps) {
  const [preview, setPreview] = useState<OrderPreview | null>(null)
  const [address, setAddress] = useState(defaultAddress ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!open) return null

  const handlePreview = async () => {
    setError(null)
    setBusy(true)
    try {
      const res = await previewOrder(address || defaultAddress || undefined)
      setPreview(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not preview order')
    } finally {
      setBusy(false)
    }
  }

  const handleConfirmOrder = async () => {
    if (!preview) return
    setError(null)
    setBusy(true)
    try {
      const order = await placeOrder(
        preview.confirmation_id,
        address || preview.delivery_address || undefined,
      )
      setPreview(null)
      await onOrderPlaced(order)
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not place order')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-stone-900/40 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-md flex-col bg-[#FAF9F6] shadow-2xl">
        <div className="flex items-center justify-between border-b border-stone-200 bg-white px-5 py-4">
          <div className="flex items-center gap-2">
            <ShoppingBag className="h-5 w-5 text-emerald-600" />
            <h2 className="font-['Plus_Jakarta_Sans'] text-lg font-bold text-stone-900">
              {preview ? 'Confirm Your Order' : 'Your Cart'}
            </h2>
          </div>
          <button
            type="button"
            onClick={() => {
              setPreview(null)
              setError(null)
              onClose()
            }}
            className="rounded-lg p-1.5 text-stone-400 hover:bg-stone-100 hover:text-stone-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          {error && (
            <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-800">
              {error}
            </div>
          )}

          {!signedIn ? (
            <div className="rounded-2xl border border-stone-200 bg-white p-8 text-center">
              <p className="text-sm font-semibold text-stone-800">
                Sign in to start your order
              </p>
              <p className="mt-1 text-xs text-stone-500">
                Your cart, dietary preferences, and budget safety checks are tied to your
                account.
              </p>
              <button
                type="button"
                onClick={() => {
                  onClose()
                  onOpenAuth()
                }}
                className="mt-4 rounded-full bg-emerald-600 px-5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Sign in / Create account
              </button>
            </div>
          ) : !cart || cart.items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-10 text-center">
              <p className="text-sm font-semibold text-stone-800">Your cart is empty</p>
              <p className="mt-1 text-xs text-stone-500">
                Pick a restaurant and add dishes to get started.
              </p>
            </div>
          ) : preview ? (
            <div className="space-y-4">
              <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
                <div className="flex items-center gap-2 text-emerald-800">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span className="text-xs font-bold">
                    Safety checks passed · Confirmation expires in 5 mins
                  </span>
                </div>
                <p className="mt-1.5 text-[11px] font-mono text-emerald-700">
                  ID: {preview.confirmation_id}
                </p>
              </div>

              <div className="rounded-2xl border border-stone-200 bg-white p-4 space-y-2.5">
                <p className="text-sm font-bold text-stone-900">{preview.restaurant_name}</p>
                {preview.items.map((item) => (
                  <div
                    key={item.dish_id}
                    className="flex items-center justify-between text-xs text-stone-700"
                  >
                    <span>
                      {item.quantity} × {item.name}
                    </span>
                    <span className="font-semibold">₹{item.line_total.toFixed(0)}</span>
                  </div>
                ))}
                <div className="flex items-center justify-between border-t border-stone-100 pt-2.5 text-sm font-bold text-stone-900">
                  <span>Total</span>
                  <span>₹{preview.total_price.toFixed(0)}</span>
                </div>
                <div className="flex items-center gap-1.5 text-xs text-stone-500">
                  <Clock className="h-3.5 w-3.5 text-emerald-600" />
                  Estimated delivery in {preview.eta_minutes} mins
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-stone-600">
                  Delivery Address
                </label>
                <input
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder={defaultAddress || 'Enter street, landmark, flat no...'}
                  className="mt-1 w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm focus:border-emerald-500 focus:outline-none"
                />
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              {cart.restaurant && (
                <div className="flex items-center justify-between rounded-2xl border border-stone-200 bg-white px-4 py-3">
                  <div>
                    <p className="text-sm font-bold text-stone-900">
                      {cart.restaurant.name}
                    </p>
                    <p className="text-xs text-stone-500">
                      Est. {cart.estimated_delivery_mins ?? 25} mins
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void onClearCart()}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-stone-400 hover:text-red-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Clear
                  </button>
                </div>
              )}

              <div className="space-y-2.5">
                {cart.items.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between gap-3 rounded-2xl border border-stone-200 bg-white p-3.5"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-stone-900">
                        {item.name}
                      </p>
                      <p className="text-xs text-stone-500">
                        ₹{item.unit_price} each · ₹{item.line_total.toFixed(0)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 rounded-xl border border-stone-200 bg-[#FAF9F6] px-2 py-1">
                      <button
                        type="button"
                        onClick={() => void onUpdateQty(item.id, item.quantity - 1)}
                        className="rounded p-1 text-stone-600 hover:bg-white"
                        aria-label="Decrease"
                      >
                        <Minus className="h-3 w-3" />
                      </button>
                      <span className="min-w-4 text-center text-xs font-bold">
                        {item.quantity}
                      </span>
                      <button
                        type="button"
                        onClick={() => void onUpdateQty(item.id, item.quantity + 1)}
                        className="rounded p-1 text-stone-600 hover:bg-white"
                        aria-label="Increase"
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {signedIn && cart && cart.items.length > 0 && (
          <div className="border-t border-stone-200 bg-white p-5">
            {preview ? (
              <div className="flex gap-2.5">
                <button
                  type="button"
                  onClick={() => setPreview(null)}
                  className="flex-1 rounded-xl border border-stone-200 py-3 text-sm font-semibold text-stone-700 hover:bg-stone-50"
                >
                  Back
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleConfirmOrder()}
                  className="flex-2 rounded-xl bg-emerald-600 py-3 text-sm font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-50"
                >
                  {busy ? 'Placing order...' : `Place Order · ₹${preview.total_price.toFixed(0)}`}
                </button>
              </div>
            ) : (
              <div>
                <div className="mb-3 flex items-center justify-between text-sm">
                  <span className="text-stone-600">Subtotal ({cart.total_items} items)</span>
                  <span className="font-bold text-stone-900">₹{cart.subtotal.toFixed(0)}</span>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handlePreview()}
                  className="w-full rounded-xl bg-emerald-600 py-3 text-sm font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-50"
                >
                  {busy ? 'Checking order...' : 'Review Order'}
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
