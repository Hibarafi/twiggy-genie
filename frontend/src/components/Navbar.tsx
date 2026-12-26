import { MapPin, ShoppingBag, Sparkles, User } from 'lucide-react'
import type { UserProfile } from '../types/api'

export type NavTab = 'restaurants' | 'genie' | 'orders'

interface NavbarProps {
  activeTab: NavTab
  onChangeTab: (tab: NavTab) => void
  selectedCity: string
  onChangeCity: (city: string) => void
  profile: UserProfile | null
  onOpenAuth: () => void
  cartCount: number
  cartSubtotal: number
  onOpenCart: () => void
}

const CITIES = ['All Cities', 'Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']

export function Navbar({
  activeTab,
  onChangeTab,
  selectedCity,
  onChangeCity,
  profile,
  onOpenAuth,
  cartCount,
  cartSubtotal,
  onOpenCart,
}: NavbarProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-stone-200/80 bg-[#FAF9F6]/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-4">
          <button
            type="button"
            onClick={() => onChangeTab('restaurants')}
            className="flex items-center gap-2.5 text-left focus:outline-none"
          >
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-xs">
              <Sparkles className="h-4.5 w-4.5" />
            </span>
            <span className="font-['Plus_Jakarta_Sans'] text-lg font-bold tracking-tight text-stone-900">
              Twiggy <span className="text-emerald-600">Genie</span>
            </span>
          </button>

          <label className="hidden items-center gap-1.5 rounded-full border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 shadow-2xs sm:flex">
            <MapPin className="h-3.5 w-3.5 text-emerald-600" />
            <select
              aria-label="Select city"
              value={selectedCity}
              onChange={(e) => onChangeCity(e.target.value)}
              className="bg-transparent pr-1 font-medium text-stone-800 focus:outline-none"
            >
              {CITIES.map((city) => (
                <option key={city} value={city === 'All Cities' ? '' : city}>
                  {city}
                </option>
              ))}
            </select>
          </label>
        </div>

        <nav className="flex items-center gap-1 rounded-full border border-stone-200 bg-white p-1 text-sm shadow-2xs">
          <button
            type="button"
            onClick={() => onChangeTab('restaurants')}
            className={`rounded-full px-3.5 py-1.5 font-medium transition ${
              activeTab === 'restaurants'
                ? 'bg-emerald-600 text-white'
                : 'text-stone-600 hover:text-stone-900'
            }`}
          >
            Restaurants
          </button>
          <button
            type="button"
            onClick={() => onChangeTab('genie')}
            className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 font-medium transition ${
              activeTab === 'genie'
                ? 'bg-emerald-600 text-white'
                : 'text-stone-600 hover:text-stone-900'
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Ask Genie
          </button>
          <button
            type="button"
            onClick={() => onChangeTab('orders')}
            className={`rounded-full px-3.5 py-1.5 font-medium transition ${
              activeTab === 'orders'
                ? 'bg-emerald-600 text-white'
                : 'text-stone-600 hover:text-stone-900'
            }`}
          >
            Orders
          </button>
        </nav>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenAuth}
            className="flex items-center gap-2 rounded-full border border-stone-200 bg-white px-3.5 py-2 text-xs font-semibold text-stone-800 shadow-2xs transition hover:border-emerald-300"
          >
            <User className="h-3.5 w-3.5 text-emerald-600" />
            <span className="hidden sm:inline">
              {profile ? profile.full_name.split(' ')[0] : 'Sign in'}
            </span>
          </button>

          <button
            type="button"
            onClick={onOpenCart}
            className="flex items-center gap-2 rounded-full bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-emerald-700"
          >
            <ShoppingBag className="h-3.5 w-3.5" />
            <span>{cartCount}</span>
            {cartSubtotal > 0 && (
              <span className="hidden border-l border-emerald-400/50 pl-2 sm:inline">
                ₹{cartSubtotal.toFixed(0)}
              </span>
            )}
          </button>
        </div>
      </div>
    </header>
  )
}
