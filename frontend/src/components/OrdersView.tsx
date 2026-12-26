import { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, Clock, PackageCheck, RefreshCw, XCircle } from 'lucide-react'
import { cancelOrder, listOrders } from '../lib/api'
import type { Order } from '../types/api'

interface OrdersViewProps {
  signedIn: boolean
  onOpenAuth: () => void
}

const LIFECYCLE_STEPS = [
  { key: 'PLACED', label: 'Placed' },
  { key: 'ACCEPTED', label: 'Accepted' },
  { key: 'PREPARING', label: 'Preparing' },
  { key: 'OUT_FOR_DELIVERY', label: 'On the way' },
  { key: 'DELIVERED', label: 'Delivered' },
]

export function OrdersView({ signedIn, onOpenAuth }: OrdersViewProps) {
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [cancellingId, setCancellingId] = useState<number | null>(null)

  const fetchOrders = useCallback(async () => {
    if (!signedIn) return
    try {
      const data = await listOrders()
      setOrders(data)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load orders')
    }
  }, [signedIn])

  useEffect(() => {
    if (!signedIn) return
    let cancelled = false
    listOrders()
      .then((data) => {
        if (!cancelled) {
          setOrders(data)
          setError(null)
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Could not load orders')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [signedIn])

  // Poll every 3 seconds while any order is in progress
  useEffect(() => {
    if (!signedIn) return
    const hasActive = orders.some(
      (o) => !['DELIVERED', 'CANCELLED'].includes(o.status),
    )
    if (!hasActive) return

    const timer = window.setInterval(() => {
      void fetchOrders()
    }, 3000)
    return () => window.clearInterval(timer)
  }, [signedIn, orders, fetchOrders])

  const handleCancel = async (orderId: number) => {
    setCancellingId(orderId)
    setError(null)
    try {
      const updated = await cancelOrder(orderId)
      setOrders((prev) => prev.map((o) => (o.id === orderId ? updated : o)))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not cancel order')
    } finally {
      setCancellingId(null)
    }
  }

  if (!signedIn) {
    return (
      <section className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
        <div className="rounded-2xl border border-stone-200 bg-white p-10 text-center shadow-2xs">
          <PackageCheck className="mx-auto h-10 w-10 text-emerald-600" />
          <h1 className="mt-3 font-['Plus_Jakarta_Sans'] text-xl font-bold text-stone-900">
            Track your orders
          </h1>
          <p className="mt-1 text-sm text-stone-500">
            Sign in to view live order status and past deliveries.
          </p>
          <button
            type="button"
            onClick={onOpenAuth}
            className="mt-5 rounded-full bg-emerald-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700"
          >
            Sign in
          </button>
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="font-['Plus_Jakarta_Sans'] text-2xl font-extrabold text-stone-900">
            Your Orders
          </h1>
          <p className="text-sm text-stone-500">
            Live status updates automatically as kitchens prepare your meal.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void fetchOrders()}
          className="inline-flex items-center gap-1.5 rounded-full border border-stone-200 bg-white px-3.5 py-2 text-xs font-semibold text-stone-700 hover:border-emerald-300"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="mb-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-4">
          <div className="h-40 animate-pulse rounded-2xl bg-white" />
          <div className="h-40 animate-pulse rounded-2xl bg-white" />
        </div>
      ) : orders.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-12 text-center text-sm text-stone-500">
          You haven&apos;t placed any orders yet.
        </div>
      ) : (
        <div className="space-y-5">
          {orders.map((order) => {
            const currentStepIdx = LIFECYCLE_STEPS.findIndex(
              (s) => s.key === order.status,
            )
            const isCancelled = order.status === 'CANCELLED'

            return (
              <article
                key={order.id}
                className="rounded-2xl border border-stone-200/80 bg-white p-5 shadow-2xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-stone-100 pb-3.5">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="font-['Plus_Jakarta_Sans'] text-base font-bold text-stone-900">
                        {order.restaurant_name}
                      </h2>
                      <span className="rounded-full bg-stone-100 px-2.5 py-0.5 text-[11px] font-semibold text-stone-600">
                        #{order.id}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-stone-500">
                      {order.delivery_address || 'Standard delivery'}
                      {order.eta_minutes ? ` · ETA ${order.eta_minutes} mins` : ''}
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-bold ${
                        isCancelled
                          ? 'bg-red-50 text-red-700'
                          : order.status === 'DELIVERED'
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-amber-50 text-amber-800'
                      }`}
                    >
                      {isCancelled ? (
                        <XCircle className="h-3.5 w-3.5" />
                      ) : order.status === 'DELIVERED' ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <Clock className="h-3.5 w-3.5" />
                      )}
                      {order.status.replaceAll('_', ' ')}
                    </span>

                    {order.cancellable && (
                      <button
                        type="button"
                        disabled={cancellingId === order.id}
                        onClick={() => void handleCancel(order.id)}
                        className="rounded-full border border-red-200 px-3 py-1 text-xs font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50"
                      >
                        {cancellingId === order.id ? 'Cancelling...' : 'Cancel'}
                      </button>
                    )}
                  </div>
                </div>

                {/* Progress Bar */}
                {!isCancelled && (
                  <div className="my-4 grid grid-cols-5 gap-1.5">
                    {LIFECYCLE_STEPS.map((step, idx) => {
                      const done = idx <= currentStepIdx
                      return (
                        <div key={step.key} className="space-y-1.5">
                          <div
                            className={`h-1.5 rounded-full transition-colors ${
                              done ? 'bg-emerald-600' : 'bg-stone-200'
                            }`}
                          />
                          <p
                            className={`text-[10px] font-semibold ${
                              done ? 'text-emerald-800' : 'text-stone-400'
                            }`}
                          >
                            {step.label}
                          </p>
                        </div>
                      )
                    })}
                  </div>
                )}

                <div className="mt-3 space-y-1 text-xs text-stone-600">
                  {order.items.map((item) => (
                    <div key={item.dish_id} className="flex justify-between">
                      <span>
                        {item.quantity} × {item.dish_name}
                      </span>
                      <span>₹{item.line_total.toFixed(0)}</span>
                    </div>
                  ))}
                  <div className="flex justify-between border-t border-stone-100 pt-2 text-sm font-bold text-stone-900">
                    <span>Total Paid</span>
                    <span>₹{order.total_amount.toFixed(0)}</span>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}
