import { useEffect, useState } from 'react'
import { ArrowLeft, Clock, Flame, Minus, Plus, Star } from 'lucide-react'
import { getRestaurantMenu } from '../lib/api'
import { getCuisineImage } from '../lib/cuisineMedia'
import type { Cart, Dish, Restaurant } from '../types/api'

interface RestaurantMenuProps {
  restaurant: Restaurant
  cart: Cart | null
  onBack: () => void
  onAddDish: (dish: Dish) => Promise<void>
  onUpdateQty: (cartItemId: number, quantity: number) => Promise<void>
  actionError: string | null
  onClearError: () => void
}

export function RestaurantMenu({
  restaurant,
  cart,
  onBack,
  onAddDish,
  onUpdateQty,
  actionError,
  onClearError,
}: RestaurantMenuProps) {
  const [dishes, setDishes] = useState<Dish[]>([])
  const [loading, setLoading] = useState(true)
  const [vegFilter, setVegFilter] = useState<string>('')
  const [jainOnly, setJainOnly] = useState(false)
  const [maxPrice, setMaxPrice] = useState<string>('')
  const [busyDishId, setBusyDishId] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    getRestaurantMenu(restaurant.id, {
      veg_type: vegFilter || undefined,
      jain_friendly: jainOnly || undefined,
      max_price: maxPrice ? Number(maxPrice) : undefined,
    })
      .then((res) => {
        if (!cancelled) setDishes(res.dishes)
      })
      .catch(() => {
        if (!cancelled) setDishes([])
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [restaurant.id, vegFilter, jainOnly, maxPrice])

  const getCartItem = (dishId: string) =>
    cart?.items.find((item) => item.dish_id === dishId)

  const handleAdd = async (dish: Dish) => {
    onClearError()
    setBusyDishId(dish.id)
    try {
      await onAddDish(dish)
    } finally {
      setBusyDishId(null)
    }
  }

  return (
    <section className="mx-auto max-w-4xl px-4 py-6 sm:px-6">
      <button
        type="button"
        onClick={onBack}
        className="mb-4 inline-flex items-center gap-1.5 text-sm font-semibold text-stone-600 hover:text-emerald-700"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to restaurants
      </button>

      {/* Restaurant Header Card */}
      <div className="overflow-hidden rounded-2xl border border-stone-200/80 bg-white shadow-2xs">
        <div className="relative h-48 w-full bg-stone-100 sm:h-56">
          <img
            src={getCuisineImage(restaurant.cuisine)}
            alt={restaurant.name}
            className="h-full w-full object-cover"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-stone-950/70 via-stone-950/20 to-transparent" />
          <div className="absolute bottom-4 left-5 right-5 flex flex-wrap items-end justify-between gap-3 text-white">
            <div>
              <span className="inline-block rounded-full bg-white/20 px-2.5 py-0.5 text-[11px] font-semibold backdrop-blur-xs">
                {restaurant.cuisine} · {restaurant.city}
              </span>
              <h1 className="mt-1.5 font-['Plus_Jakarta_Sans'] text-2xl font-extrabold sm:text-3xl">
                {restaurant.name}
              </h1>
            </div>
            <div className="flex items-center gap-3 text-xs font-semibold">
              <span className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 text-stone-900">
                <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                {restaurant.rating.toFixed(1)}
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-white/90 px-2.5 py-1 text-stone-900">
                <Clock className="h-3.5 w-3.5 text-emerald-600" />
                {restaurant.estimated_delivery_mins ?? 25} mins
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-xs text-stone-600">
          <span>Hours: {restaurant.open_hours}</span>
          <span
            className={`font-semibold ${
              restaurant.is_open ? 'text-emerald-700' : 'text-red-600'
            }`}
          >
            {restaurant.is_open ? 'Accepting orders now' : 'Currently closed'}
          </span>
        </div>
      </div>

      {actionError && (
        <div className="mt-4 flex items-center justify-between rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800">
          <span>{actionError}</span>
          <button
            type="button"
            onClick={onClearError}
            className="ml-3 font-semibold underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Menu Filters */}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {[
            { value: '', label: 'All' },
            { value: 'veg', label: 'Veg' },
            { value: 'egg', label: 'Egg' },
            { value: 'nonveg', label: 'Non-Veg' },
          ].map((opt) => (
            <button
              key={opt.label}
              type="button"
              onClick={() => setVegFilter(opt.value)}
              className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                vegFilter === opt.value
                  ? 'border-emerald-600 bg-emerald-600 text-white'
                  : 'border-stone-200 bg-white text-stone-700 hover:border-emerald-300'
              }`}
            >
              {opt.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setJainOnly((prev) => !prev)}
            className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
              jainOnly
                ? 'border-emerald-600 bg-emerald-600 text-white'
                : 'border-stone-200 bg-white text-stone-700 hover:border-emerald-300'
            }`}
          >
            Jain friendly
          </button>
        </div>

        <input
          type="number"
          min={50}
          value={maxPrice}
          onChange={(e) => setMaxPrice(e.target.value)}
          placeholder="Max price ₹"
          className="w-32 rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs text-stone-900 placeholder:text-stone-400 focus:border-emerald-500 focus:outline-none"
        />
      </div>

      {/* Dish List */}
      <div className="mt-5 space-y-3">
        {loading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <div
              key={i}
              className="h-24 animate-pulse rounded-2xl border border-stone-200/70 bg-white"
            />
          ))
        ) : dishes.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-10 text-center text-sm text-stone-500">
            No dishes match your menu filters.
          </div>
        ) : (
          dishes.map((dish) => {
            const existing = getCartItem(dish.id)
            return (
              <div
                key={dish.id}
                className="flex items-center justify-between gap-4 rounded-2xl border border-stone-200/80 bg-white p-4 shadow-2xs transition hover:border-emerald-200"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <VegIndicator vegType={dish.veg_type} />
                    <h3 className="font-['Plus_Jakarta_Sans'] text-base font-bold text-stone-900 truncate">
                      {dish.name}
                    </h3>
                    {dish.jain_friendly && (
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                        Jain
                      </span>
                    )}
                  </div>

                  <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-stone-500">
                    <span className="font-semibold text-stone-900">₹{dish.price}</span>
                    <span>{dish.prep_minutes} min prep</span>
                    <span className="inline-flex items-center gap-0.5">
                      <Flame className="h-3 w-3 text-amber-500" />
                      Spice {dish.spice_level}/5
                    </span>
                    <span className="inline-flex items-center gap-0.5">
                      <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                      {dish.rating.toFixed(1)}
                    </span>
                  </div>

                  {dish.allergens.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {dish.allergens.map((allergen) => (
                        <span
                          key={allergen}
                          className="rounded-md bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800"
                        >
                          Contains {allergen.replace('_', ' ')}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="shrink-0">
                  {existing ? (
                    <div className="flex items-center gap-2 rounded-xl border border-emerald-600 bg-emerald-50 px-2 py-1 text-emerald-800">
                      <button
                        type="button"
                        onClick={() => void onUpdateQty(existing.id, existing.quantity - 1)}
                        className="rounded p-1 hover:bg-emerald-100"
                        aria-label="Decrease quantity"
                      >
                        <Minus className="h-3.5 w-3.5" />
                      </button>
                      <span className="min-w-5 text-center text-sm font-bold">
                        {existing.quantity}
                      </span>
                      <button
                        type="button"
                        onClick={() => void onUpdateQty(existing.id, existing.quantity + 1)}
                        className="rounded p-1 hover:bg-emerald-100"
                        aria-label="Increase quantity"
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      disabled={!restaurant.is_open || busyDishId === dish.id}
                      onClick={() => void handleAdd(dish)}
                      className="rounded-xl border border-emerald-600 bg-white px-4 py-2 text-xs font-bold text-emerald-700 transition hover:bg-emerald-600 hover:text-white disabled:cursor-not-allowed disabled:border-stone-200 disabled:text-stone-400"
                    >
                      {busyDishId === dish.id ? 'Adding...' : '+ Add'}
                    </button>
                  )}
                </div>
              </div>
            )
          })
        )}
      </div>
    </section>
  )
}

function VegIndicator({ vegType }: { vegType: string }) {
  const color =
    vegType === 'veg'
      ? 'border-emerald-600 text-emerald-600'
      : vegType === 'egg'
        ? 'border-amber-600 text-amber-600'
        : 'border-red-600 text-red-600'
  const dot =
    vegType === 'veg'
      ? 'bg-emerald-600'
      : vegType === 'egg'
        ? 'bg-amber-600'
        : 'bg-red-600'
  return (
    <span
      className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-xs border ${color}`}
      title={vegType}
    >
      <span className={`h-2 w-2 rounded-full ${dot}`} />
    </span>
  )
}
