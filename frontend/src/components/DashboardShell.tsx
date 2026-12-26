import { useState } from 'react'
import {
  Activity,
  Bot,
  Database,
  RefreshCw,
  Search,
  Send,
  Server,
  ShoppingBag,
  Sparkles,
} from 'lucide-react'
import type { HealthResponse } from '../types/api'

interface DashboardShellProps {
  initialPrompt?: string
  health: HealthResponse | null
  healthError: string | null
  checkingHealth: boolean
  onRefreshHealth: () => void
}

export function DashboardShell({
  initialPrompt = '',
  health,
  healthError,
  checkingHealth,
  onRefreshHealth,
}: DashboardShellProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [genieInput, setGenieInput] = useState(initialPrompt)
  const [submittedIntent, setSubmittedIntent] = useState<string | null>(
    initialPrompt ? initialPrompt : null,
  )

  const handleGenieSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!genieInput.trim()) return
    setSubmittedIntent(genieInput.trim())
    setGenieInput('')
  }

  return (
    <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8 animate-fade-slide-up">
      {/* System Readiness Strip */}
      <section className="mb-6 grid gap-4 sm:grid-cols-3">
        <div className="flex items-center justify-between rounded-2xl border border-zinc-200/80 bg-white p-4 shadow-2xs">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
              <Server className="h-5 w-5" />
            </span>
            <div>
              <p className="text-xs font-medium text-zinc-500">FastAPI Backend</p>
              <p className="text-sm font-semibold text-zinc-900">
                {health ? `Healthy (${health.version})` : 'Not Running Yet'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onRefreshHealth}
            disabled={checkingHealth}
            className="rounded-lg border border-zinc-200 p-2 text-zinc-500 transition hover:border-emerald-300 hover:text-emerald-700 disabled:opacity-50"
            title="Retry /api/health"
          >
            <RefreshCw className={`h-4 w-4 ${checkingHealth ? 'animate-spin' : ''}`} />
          </button>
        </div>

        <div className="flex items-center gap-3 rounded-2xl border border-zinc-200/80 bg-white p-4 shadow-2xs">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
            <Database className="h-5 w-5" />
          </span>
          <div>
            <p className="text-xs font-medium text-zinc-500">PostgreSQL &amp; Dataset</p>
            <p className="text-sm font-semibold text-zinc-900">
              {health?.dataset_loaded ? 'Dataset Loaded' : 'Awaiting Dataset & DB'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3 rounded-2xl border border-zinc-200/80 bg-white p-4 shadow-2xs">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-zinc-100 text-zinc-600">
            <Activity className="h-5 w-5" />
          </span>
          <div>
            <p className="text-xs font-medium text-zinc-500">MCP &amp; SSE Stream</p>
            <p className="text-sm font-semibold text-zinc-900">Ready for Integration</p>
          </div>
        </div>
      </section>

      {healthError && (
        <div className="mb-6 rounded-2xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900">
          Backend health check (<code className="font-mono">GET /api/health</code>) could not reach
          FastAPI yet ({healthError}). Start the backend once Python and PostgreSQL are installed.
        </div>
      )}

      {/* Main Dashboard Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Restaurant & Menu Catalog */}
        <section className="lg:col-span-8 space-y-5">
          <div className="rounded-2xl border border-zinc-200/80 bg-white p-5 shadow-xs">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-xl font-bold text-zinc-900">Restaurants &amp; Dishes</h2>
                <p className="text-xs text-zinc-500">
                  Live catalog backed by PostgreSQL (no mock data generated)
                </p>
              </div>
              <div className="relative w-full sm:w-64">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter restaurants or dishes..."
                  className="w-full rounded-xl border border-zinc-200 bg-[#FAF9F6] py-2 pl-9 pr-3 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-emerald-500 focus:outline-none"
                />
              </div>
            </div>

            {/* Honest Empty State — No Fake Data */}
            <div className="mt-6 flex flex-col items-center justify-center rounded-2xl border border-dashed border-zinc-300 bg-[#FAF9F6] px-6 py-14 text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-100 text-emerald-700 animate-float-slow">
                <Database className="h-6 w-6" />
              </div>
              <h3 className="text-base font-bold text-zinc-900">
                Dataset not yet connected
              </h3>
              <p className="mt-1.5 max-w-md text-sm text-zinc-600">
                Twiggy Genie will display real restaurants and dishes here as soon as the dataset is
                placed in the workspace and loaded into PostgreSQL.
              </p>
              {searchQuery && (
                <p className="mt-3 rounded-full bg-white px-3 py-1 text-xs font-medium text-zinc-500 border border-zinc-200">
                  Active filter: &ldquo;{searchQuery}&rdquo;
                </p>
              )}
            </div>
          </div>
        </section>

        {/* Right: Genie AI Assistant & Cart/Order Panel */}
        <aside className="lg:col-span-4 space-y-5">
          {/* Genie Assistant Card */}
          <div className="flex flex-col rounded-2xl border border-zinc-200/80 bg-white p-5 shadow-xs">
            <div className="flex items-center gap-2.5 border-b border-zinc-100 pb-3.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-600 text-white">
                <Sparkles className="h-4 w-4" />
              </span>
              <div>
                <h2 className="text-base font-bold text-zinc-900">Twiggy Genie AI</h2>
                <p className="text-xs text-zinc-500">Gemini + MCP Tool Calling</p>
              </div>
            </div>

            <div className="my-4 min-h-36 space-y-3 rounded-xl bg-[#FAF9F6] p-3.5 text-sm">
              <div className="flex items-start gap-2.5">
                <Bot className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                <p className="text-zinc-600">
                  Ask me for meal recommendations, dietary filters, or order tracking once the
                  FastAPI &amp; MCP server are connected.
                </p>
              </div>

              {submittedIntent && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 p-3 text-xs text-emerald-950">
                  <p className="font-semibold text-emerald-800">Queued Intent:</p>
                  <p className="mt-1">&ldquo;{submittedIntent}&rdquo;</p>
                  <p className="mt-2 text-emerald-700">
                    Waiting for backend Gemini + MCP endpoint to resolve against real dataset.
                  </p>
                </div>
              )}
            </div>

            <form onSubmit={handleGenieSubmit} className="flex gap-2">
              <input
                type="text"
                value={genieInput}
                onChange={(e) => setGenieInput(e.target.value)}
                placeholder="Ask Genie..."
                className="flex-1 rounded-xl border border-zinc-200 bg-[#FAF9F6] px-3.5 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-emerald-500 focus:outline-none"
              />
              <button
                type="submit"
                className="inline-flex items-center justify-center rounded-xl bg-emerald-600 px-3.5 py-2 text-white transition hover:bg-emerald-700"
                aria-label="Send prompt to Genie"
              >
                <Send className="h-4 w-4" />
              </button>
            </form>
          </div>

          {/* Cart & Live Order Tracking Shell */}
          <div className="rounded-2xl border border-zinc-200/80 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between border-b border-zinc-100 pb-3">
              <div className="flex items-center gap-2">
                <ShoppingBag className="h-4 w-4 text-emerald-600" />
                <h2 className="text-base font-bold text-zinc-900">Your Order</h2>
              </div>
              <span className="rounded-full bg-zinc-100 px-2.5 py-0.5 text-xs font-semibold text-zinc-600">
                0 items
              </span>
            </div>
            <p className="mt-4 text-center text-xs text-zinc-500 py-4">
              Your cart is empty. Select dishes once the menu dataset is connected.
            </p>
          </div>
        </aside>
      </div>
    </main>
  )
}
