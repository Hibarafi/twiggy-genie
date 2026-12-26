import { useState } from 'react'
import { ArrowRight, Bot, Clock, ShieldCheck, Sparkles, Utensils } from 'lucide-react'

interface LandingHeroProps {
  onOpenDashboard: (initialPrompt?: string) => void
}

const SAMPLE_PROMPTS = [
  'Comforting vegetarian dinner under ₹350',
  'Fast delivery South Indian breakfast nearby',
  'High-protein meal with low spice',
]

export function LandingHero({ onOpenDashboard }: LandingHeroProps) {
  const [prompt, setPrompt] = useState('')

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    onOpenDashboard(prompt.trim() || undefined)
  }

  return (
    <main className="mx-auto max-w-7xl px-4 pb-20 pt-10 sm:px-6 sm:pt-16 lg:px-8">
      {/* Hero Section */}
      <section className="relative overflow-hidden rounded-3xl border border-emerald-900/10 bg-white px-6 py-12 shadow-[0_20px_50px_-24px_rgba(22,163,74,0.18)] sm:px-12 sm:py-16">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full bg-emerald-100/70 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-28 -left-20 h-72 w-72 rounded-full bg-amber-100/50 blur-3xl"
        />

        <div className="relative mx-auto max-w-3xl text-center animate-fade-slide-up">
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-4 py-1.5 text-xs font-semibold text-emerald-800 shadow-2xs">
            <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
            Powered by Gemini Function Calling &amp; MCP Streamable HTTP
          </div>

          <h1 className="text-4xl font-extrabold tracking-tight text-zinc-900 sm:text-5xl lg:text-6xl">
            Tell the Genie what you crave.{' '}
            <span className="bg-gradient-to-r from-emerald-600 to-teal-500 bg-clip-text text-transparent">
              Ordered in seconds.
            </span>
          </h1>

          <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-zinc-600 sm:text-lg">
            Twiggy Genie turns natural-language cravings, dietary preferences, and budget
            constraints into curated restaurant matches and live-tracked orders.
          </p>

          {/* Natural-Language Prompt Bar */}
          <form onSubmit={handleSubmit} className="mt-8">
            <div className="flex flex-col gap-2.5 rounded-2xl border border-zinc-200 bg-[#FAF9F6] p-2 shadow-sm transition focus-within:border-emerald-500 focus-within:ring-4 focus-within:ring-emerald-500/10 sm:flex-row sm:items-center">
              <div className="flex flex-1 items-center gap-3 px-3 py-2">
                <Bot className="h-5 w-5 shrink-0 text-emerald-600" />
                <input
                  type="text"
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  placeholder="Describe what you're in the mood for..."
                  className="w-full bg-transparent text-sm text-zinc-900 placeholder:text-zinc-400 focus:outline-none sm:text-base"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-600 px-6 py-3 text-sm font-semibold text-white shadow-sm shadow-emerald-600/20 transition hover:bg-emerald-700 active:scale-[0.99]"
              >
                Ask Genie
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </form>

          {/* Sample Intent Chips */}
          <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
            <span className="text-xs font-medium text-zinc-400">Try an intent:</span>
            {SAMPLE_PROMPTS.map((sample) => (
              <button
                key={sample}
                type="button"
                onClick={() => onOpenDashboard(sample)}
                className="rounded-full border border-zinc-200 bg-white px-3.5 py-1.5 text-xs font-medium text-zinc-600 transition hover:border-emerald-300 hover:bg-emerald-50 hover:text-emerald-800"
              >
                {sample}
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* Feature Cards */}
      <section className="mt-10 grid gap-6 md:grid-cols-3">
        <article className="rounded-2xl border border-zinc-200/80 bg-white p-6 shadow-xs transition duration-200 hover:-translate-y-0.5 hover:shadow-md">
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
            <Utensils className="h-5 w-5" />
          </div>
          <h2 className="text-lg font-bold text-zinc-900">Real Dataset Grounding</h2>
          <p className="mt-2 text-sm leading-relaxed text-zinc-600">
            Built to query verified restaurant and dish records stored in PostgreSQL—zero
            hallucinated menus or prices.
          </p>
        </article>

        <article className="rounded-2xl border border-zinc-200/80 bg-white p-6 shadow-xs transition duration-200 hover:-translate-y-0.5 hover:shadow-md">
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <h2 className="text-lg font-bold text-zinc-900">Secure MCP Tooling</h2>
          <p className="mt-2 text-sm leading-relaxed text-zinc-600">
            All Gemini API keys stay strictly on the backend, orchestrating structured tools over
            the official Python MCP SDK.
          </p>
        </article>

        <article className="rounded-2xl border border-zinc-200/80 bg-white p-6 shadow-xs transition duration-200 hover:-translate-y-0.5 hover:shadow-md">
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
            <Clock className="h-5 w-5" />
          </div>
          <h2 className="text-lg font-bold text-zinc-900">Live SSE Order Updates</h2>
          <p className="mt-2 text-sm leading-relaxed text-zinc-600">
            Real-time order state transitions streamed from FastAPI via Server-Sent Events straight
            to your dashboard.
          </p>
        </article>
      </section>
    </main>
  )
}
