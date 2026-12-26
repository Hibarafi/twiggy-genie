import { useCallback, useEffect, useState } from 'react'
import { AuthProfileModal } from './components/AuthProfileModal'
import { CartDrawer } from './components/CartDrawer'
import { GenieChatView } from './components/GenieChatView'
import { Navbar, type NavTab } from './components/Navbar'
import { OrdersView } from './components/OrdersView'
import { RestaurantDiscovery } from './components/RestaurantDiscovery'
import { RestaurantMenu } from './components/RestaurantMenu'
import {
  addCartItem,
  clearCart,
  getCart,
  getProfile,
  getStoredToken,
  listRestaurants,
  updateCartItem,
} from './lib/api'
import type { Cart, Dish, Restaurant, UserProfile } from './types/api'

export function App() {
  const [activeTab, setActiveTab] = useState<NavTab>('restaurants')
  const [selectedCity, setSelectedCity] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [openOnly, setOpenOnly] = useState(false)
  const [vegOnly, setVegOnly] = useState(false)
  const [jainOnly, setJainOnly] = useState(false)
  const [minRating, setMinRating] = useState<number | undefined>(undefined)
  const [maxPriceBand, setMaxPriceBand] = useState<number | undefined>(undefined)

  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [loadingRestaurants, setLoadingRestaurants] = useState(true)
  const [restaurantsError, setRestaurantsError] = useState<string | null>(null)
  const [selectedRestaurant, setSelectedRestaurant] = useState<Restaurant | null>(null)

  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [cart, setCart] = useState<Cart | null>(null)
  const [authModalOpen, setAuthModalOpen] = useState(false)
  const [cartDrawerOpen, setCartDrawerOpen] = useState(false)
  const [menuError, setMenuError] = useState<string | null>(null)

  const syncUserSession = useCallback(async () => {
    if (!getStoredToken()) {
      setProfile(null)
      setCart(null)
      return
    }
    try {
      const [userProf, userCart] = await Promise.all([getProfile(), getCart()])
      setProfile(userProf)
      setCart(userCart)
    } catch {
      setProfile(null)
      setCart(null)
    }
  }, [])

  const fetchRestaurants = useCallback(async () => {
    setLoadingRestaurants(true)
    setRestaurantsError(null)
    try {
      const data = await listRestaurants({
        city: selectedCity || undefined,
        q: searchQuery.trim() || undefined,
        is_open: openOnly ? true : undefined,
        veg_only: vegOnly || undefined,
        jain_only: jainOnly || undefined,
        min_rating: minRating,
        max_price_band: maxPriceBand,
        limit: 120,
      })
      setRestaurants(data)
    } catch (err) {
      setRestaurantsError(
        err instanceof Error ? err.message : 'Could not load restaurants',
      )
    } finally {
      setLoadingRestaurants(false)
    }
  }, [selectedCity, searchQuery, openOnly, vegOnly, jainOnly, minRating, maxPriceBand])

  useEffect(() => {
    if (!getStoredToken()) return
    let cancelled = false
    Promise.all([getProfile(), getCart()])
      .then(([userProf, userCart]) => {
        if (!cancelled) {
          setProfile(userProf)
          setCart(userCart)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setProfile(null)
          setCart(null)
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchRestaurants()
    }, 180)
    return () => window.clearTimeout(timer)
  }, [fetchRestaurants])

  const handleAddDish = async (dish: Dish) => {
    if (!profile) {
      setAuthModalOpen(true)
      return
    }
    try {
      const updated = await addCartItem(dish.id, 1)
      setCart(updated)
      setMenuError(null)
    } catch (err) {
      setMenuError(err instanceof Error ? err.message : 'Could not add dish to cart')
    }
  }

  const handleUpdateQty = async (cartItemId: number, quantity: number) => {
    try {
      const updated = await updateCartItem(cartItemId, quantity)
      setCart(updated)
      setMenuError(null)
    } catch (err) {
      setMenuError(err instanceof Error ? err.message : 'Could not update cart')
    }
  }

  const handleClearCart = async () => {
    const updated = await clearCart()
    setCart(updated)
  }

  const handleResetFilters = () => {
    setSelectedCity('')
    setSearchQuery('')
    setOpenOnly(false)
    setVegOnly(false)
    setJainOnly(false)
    setMinRating(undefined)
    setMaxPriceBand(undefined)
  }

  return (
    <div className="min-h-screen bg-[#FAF9F6] text-stone-900">
      <Navbar
        activeTab={activeTab}
        onChangeTab={(tab) => {
          setActiveTab(tab)
          if (tab === 'orders') setSelectedRestaurant(null)
        }}
        selectedCity={selectedCity}
        onChangeCity={(city) => {
          setSelectedCity(city)
          setSelectedRestaurant(null)
        }}
        profile={profile}
        onOpenAuth={() => setAuthModalOpen(true)}
        cartCount={cart?.total_items ?? 0}
        cartSubtotal={cart?.subtotal ?? 0}
        onOpenCart={() => setCartDrawerOpen(true)}
      />

      {activeTab === 'orders' ? (
        <OrdersView
          signedIn={profile !== null}
          onOpenAuth={() => setAuthModalOpen(true)}
        />
      ) : activeTab === 'genie' ? (
        <GenieChatView
          signedIn={profile !== null}
          cart={cart}
          onOpenAuth={() => setAuthModalOpen(true)}
          onRefreshCart={syncUserSession}
          onUpdateQty={handleUpdateQty}
          onClearCart={handleClearCart}
          onOpenCartDrawer={() => setCartDrawerOpen(true)}
        />
      ) : selectedRestaurant ? (
        <RestaurantMenu
          restaurant={selectedRestaurant}
          cart={cart}
          onBack={() => {
            setSelectedRestaurant(null)
            setMenuError(null)
          }}
          onAddDish={handleAddDish}
          onUpdateQty={handleUpdateQty}
          actionError={menuError}
          onClearError={() => setMenuError(null)}
        />
      ) : (
        <RestaurantDiscovery
          restaurants={restaurants}
          loading={loadingRestaurants}
          error={restaurantsError}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          openOnly={openOnly}
          onToggleOpenOnly={() => setOpenOnly((p) => !p)}
          vegOnly={vegOnly}
          onToggleVegOnly={() => setVegOnly((p) => !p)}
          jainOnly={jainOnly}
          onToggleJainOnly={() => setJainOnly((p) => !p)}
          minRating={minRating}
          onToggleTopRated={() => setMinRating((p) => (p === 4 ? undefined : 4))}
          maxPriceBand={maxPriceBand}
          onToggleBudget={() => setMaxPriceBand((p) => (p === 2 ? undefined : 2))}
          onResetFilters={handleResetFilters}
          onRetry={() => void fetchRestaurants()}
          onSelectRestaurant={(r) => {
            setMenuError(null)
            setSelectedRestaurant(r)
          }}
        />
      )}

      <AuthProfileModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        profile={profile}
        onAuthenticated={syncUserSession}
        onSignedOut={() => {
          setProfile(null)
          setCart(null)
        }}
      />

      <CartDrawer
        open={cartDrawerOpen}
        onClose={() => setCartDrawerOpen(false)}
        cart={cart}
        signedIn={profile !== null}
        defaultAddress={profile?.delivery_address ?? null}
        onOpenAuth={() => setAuthModalOpen(true)}
        onUpdateQty={handleUpdateQty}
        onClearCart={handleClearCart}
        onOrderPlaced={async () => {
          await syncUserSession()
          setSelectedRestaurant(null)
          setActiveTab('orders')
        }}
      />
    </div>
  )
}

export default App
