import { Clock, Search, Star } from 'lucide-react'
import { getCuisineImage } from '../lib/cuisineMedia'
import type { Restaurant } from '../types/api'

interface RestaurantDiscoveryProps {
  restaurants: Restaurant[]
  loading: boolean
  error: string | null
  searchQuery: string
  onSearchChange: (q: string) => void
  openOnly: boolean
  onToggleOpenOnly: () => void
  vegOnly: boolean
  onToggleVegOnly: () => void
  jainOnly: boolean
  onToggleJainOnly: () => void
  minRating: number | undefined
  onToggleTopRated: () => void
  maxPriceBand: number | undefined
  onToggleBudget: () => void
  onResetFilters: () => void
  onRetry: () => void
  onSelectRestaurant: (restaurant: Restaurant) => void
}

export function RestaurantDiscovery({
  restaurants,
  loading,
  error,
  searchQuery,
  onSearchChange,
  openOnly,
  onToggleOpenOnly,
  vegOnly,
  onToggleVegOnly,
  jainOnly,
  onToggleJainOnly,
  minRating,
  onToggleTopRated,
  maxPriceBand,
  onToggleBudget,
  onResetFilters,
  onRetry,
  onSelectRestaurant,
}: RestaurantDiscoveryProps) {
  return (
    <section className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      {/* Warm, focused discovery header */}
      <div className="mb-7">
        <h1 className="font-['Plus_Jakarta_Sans'] text-2xl font-extrabold tracking-tight text-stone-900 sm:text-3xl">
          Fresh meals near you
        </h1>
        <p className="mt-1 text-sm text-stone-600">
          Browse verified local kitchens with transparent pricing and real delivery times.
        </p>

        {/* Search & Filter Row */}
        <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-stone-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search restaurants or cuisines (e.g. Dosa, Biryani, Chinese)..."
              className="w-full rounded-xl border border-stone-200 bg-white py-2.5 pl-10 pr-4 text-sm text-stone-900 shadow-2xs placeholder:text-stone-400 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap gap-2">
            <FilterChip active={openOnly} onClick={onToggleOpenOnly} label="Open now" />
            <FilterChip active={vegOnly} onClick={onToggleVegOnly} label="Veg options" />
            <FilterChip active={jainOnly} onClick={onToggleJainOnly} label="Jain friendly" />
            <FilterChip
              active={minRating === 4}
              onClick={onToggleTopRated}
              label="4.0+ rated"
            />
            <FilterChip
              active={maxPriceBand === 2}
              onClick={onToggleBudget}
              label="Budget ₹₹"
            />
          </div>
        </div>
      </div>

      {/* Error State */}
      {error && (
        <div className="mb-6 flex items-center justify-between rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <span>{error}</span>
          <button
            type="button"
            onClick={onRetry}
            className="rounded-lg bg-white px-3 py-1 text-xs font-semibold text-red-700 shadow-2xs hover:bg-red-100"
          >
            Retry
          </button>
        </div>
      )}

      {/* Loading Skeleton */}
      {loading ? (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              className="overflow-hidden rounded-2xl border border-stone-200/70 bg-white shadow-2xs"
            >
              <div className="h-44 animate-pulse bg-stone-200/70" />
              <div className="space-y-2.5 p-4">
                <div className="h-4 w-2/3 animate-pulse rounded bg-stone-200" />
                <div className="h-3 w-1/2 animate-pulse rounded bg-stone-100" />
              </div>
            </div>
          ))}
        </div>
      ) : restaurants.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-stone-300 bg-white px-6 py-14 text-center">
          <p className="text-base font-semibold text-stone-800">
            No restaurants match your current filters
          </p>
          <p className="mt-1 text-sm text-stone-500">
            Try clearing a filter or switching cities to see more kitchens.
          </p>
          <button
            type="button"
            onClick={onResetFilters}
            className="mt-4 rounded-full bg-emerald-600 px-5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
          >
            Reset filters
          </button>
        </div>
      ) : (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {restaurants.map((restaurant) => (
            <button
              key={restaurant.id}
              type="button"
              onClick={() => onSelectRestaurant(restaurant)}
              className="group overflow-hidden rounded-2xl border border-stone-200/80 bg-white text-left shadow-2xs transition duration-200 hover:-translate-y-0.5 hover:shadow-md focus:outline-none"
            >
              <div className="relative h-44 w-full overflow-hidden bg-stone-100">
                <img
                  src={getCuisineImage(restaurant.cuisine)}
                  alt={`${restaurant.name} - ${restaurant.cuisine}`}
                  loading="lazy"
                  className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                />
                <div className="absolute left-3 top-3 flex items-center gap-1.5">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold shadow-xs ${
                      restaurant.is_open
                        ? 'bg-white/95 text-emerald-700'
                        : 'bg-stone-900/80 text-white'
                    }`}
                  >
                    {restaurant.is_open ? 'Open' : 'Closed'}
                  </span>
                </div>
                <span className="absolute bottom-3 right-3 inline-flex items-center gap-1 rounded-full bg-white/95 px-2.5 py-1 text-xs font-bold text-stone-900 shadow-xs">
                  <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                  {restaurant.rating.toFixed(1)}
                </span>
              </div>

              <div className="p-4">
                <div className="flex items-start justify-between gap-2">
                  <h2 className="font-['Plus_Jakarta_Sans'] text-base font-bold text-stone-900 line-clamp-1">
                    {restaurant.name}
                  </h2>
                  <span className="shrink-0 text-xs font-semibold text-stone-500">
                    {'₹'.repeat(restaurant.price_band)}
                  </span>
                </div>
                <p className="mt-0.5 text-xs font-medium text-stone-500">
                  {restaurant.cuisine} · {restaurant.city}
                </p>
                <div className="mt-3 flex items-center justify-between border-t border-stone-100 pt-2.5 text-xs text-stone-600">
                  <span className="inline-flex items-center gap-1 font-medium">
                    <Clock className="h-3.5 w-3.5 text-emerald-600" />
                    {restaurant.estimated_delivery_mins ?? 25} mins
                  </span>
                  <span className="text-stone-400">{restaurant.open_hours}</span>
                </div>
              </div>
            </button>
          ))}
        </div>
      )}
    </section>
  )
}

function FilterChip({
  active,
  onClick,
  label,
}: {
  active: boolean
  onClick: () => void
  label: string
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
        active
          ? 'border-emerald-600 bg-emerald-600 text-white shadow-2xs'
          : 'border-stone-200 bg-white text-stone-700 hover:border-emerald-300'
      }`}
    >
      {label}
    </button>
  )
}
