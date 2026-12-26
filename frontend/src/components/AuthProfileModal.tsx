import { useState } from 'react'
import { LogOut, X } from 'lucide-react'
import { login, setStoredToken, signup, updateProfile } from '../lib/api'
import type { UserProfile } from '../types/api'

interface AuthProfileModalProps {
  open: boolean
  onClose: () => void
  profile: UserProfile | null
  onAuthenticated: () => Promise<void>
  onSignedOut: () => void
}

const DIET_OPTIONS = [
  { value: 'any', label: 'No restriction' },
  { value: 'veg', label: 'Vegetarian' },
  { value: 'jain', label: 'Jain-friendly' },
  { value: 'egg', label: 'Eggetarian' },
  { value: 'nonveg', label: 'Non-veg' },
]

const ALLERGEN_CHOICES = ['peanuts', 'tree_nut', 'gluten', 'dairy', 'soy', 'shellfish']
const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']

export function AuthProfileModal({
  open,
  onClose,
  profile,
  onAuthenticated,
  onSignedOut,
}: AuthProfileModalProps) {
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState(profile?.full_name ?? '')
  const [diet, setDiet] = useState(profile?.diet ?? 'any')
  const [allergens, setAllergens] = useState<string[]>(profile?.allergens ?? [])
  const [budget, setBudget] = useState(
    profile?.default_budget ? String(profile.default_budget) : '',
  )
  const [city, setCity] = useState(profile?.city ?? 'Bengaluru')
  const [address, setAddress] = useState(profile?.delivery_address ?? '')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!open) return null

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item],
    )
  }

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      const res =
        mode === 'login'
          ? await login({ email, password })
          : await signup({
              email,
              password,
              full_name: fullName || email.split('@')[0],
              diet,
              allergens,
              default_budget: budget ? Number(budget) : null,
              city,
              delivery_address: address || null,
            })
      setStoredToken(res.token)
      await onAuthenticated()
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setSubmitting(false)
    }
  }

  const handleProfileSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await updateProfile({
        full_name: fullName || undefined,
        diet,
        allergens,
        default_budget: budget ? Number(budget) : undefined,
        city,
        delivery_address: address || undefined,
      })
      await onAuthenticated()
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update profile')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/40 p-4 backdrop-blur-xs">
      <div className="w-full max-w-md rounded-2xl border border-stone-200 bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-stone-100 pb-3">
          <h2 className="font-['Plus_Jakarta_Sans'] text-lg font-bold text-stone-900">
            {profile
              ? 'Your Dietary Profile'
              : mode === 'login'
                ? 'Sign in to Twiggy Genie'
                : 'Create your account'}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-stone-400 hover:bg-stone-100 hover:text-stone-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-700">
            {error}
          </div>
        )}

        {profile ? (
          <form onSubmit={handleProfileSave} className="mt-4 space-y-4">
            <div>
              <label className="block text-xs font-semibold text-stone-600">Name</label>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder={profile.full_name}
                className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-stone-600">Diet</label>
                <select
                  value={diet}
                  onChange={(e) => setDiet(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                >
                  {DIET_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-stone-600">
                  Max Budget (₹)
                </label>
                <input
                  type="number"
                  min={50}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="No limit"
                  className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-stone-600">
                Allergens to block
              </label>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {ALLERGEN_CHOICES.map((item) => (
                  <button
                    key={item}
                    type="button"
                    onClick={() => toggleAllergen(item)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                      allergens.includes(item)
                        ? 'border-emerald-600 bg-emerald-50 text-emerald-800'
                        : 'border-stone-200 bg-white text-stone-600'
                    }`}
                  >
                    {item.replace('_', ' ')}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-stone-600">City</label>
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-stone-600">
                  Delivery Address
                </label>
                <input
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Street, area..."
                  className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={() => {
                  setStoredToken(null)
                  onSignedOut()
                  onClose()
                }}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-stone-500 hover:text-red-600"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-xl bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                {submitting ? 'Saving...' : 'Save Preferences'}
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleAuthSubmit} className="mt-4 space-y-3.5">
            {mode === 'signup' && (
              <div>
                <label className="block text-xs font-semibold text-stone-600">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-stone-600">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-stone-600">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              />
            </div>

            {mode === 'signup' && (
              <div className="grid grid-cols-2 gap-3 pt-1">
                <div>
                  <label className="block text-xs font-semibold text-stone-600">Diet</label>
                  <select
                    value={diet}
                    onChange={(e) => setDiet(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                  >
                    {DIET_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-stone-600">
                    Budget (₹)
                  </label>
                  <input
                    type="number"
                    min={50}
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    placeholder="Optional"
                    className="mt-1 w-full rounded-xl border border-stone-200 bg-[#FAF9F6] px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-emerald-600 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-50"
            >
              {submitting
                ? 'Please wait...'
                : mode === 'login'
                  ? 'Sign in'
                  : 'Create account'}
            </button>

            <p className="text-center text-xs text-stone-500">
              {mode === 'login' ? 'New to Twiggy Genie?' : 'Already have an account?'}{' '}
              <button
                type="button"
                onClick={() => {
                  setMode(mode === 'login' ? 'signup' : 'login')
                  setError(null)
                }}
                className="font-semibold text-emerald-700 hover:underline"
              >
                {mode === 'login' ? 'Create an account' : 'Sign in'}
              </button>
            </p>
          </form>
        )}
      </div>
    </div>
  )
}
