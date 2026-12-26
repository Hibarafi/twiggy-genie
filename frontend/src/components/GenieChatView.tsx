import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  Clock,
  Loader2,
  MessageSquarePlus,
  Minus,
  Plus,
  RotateCcw,
  Send,
  ShoppingBag,
  Sparkles,
  Trash2,
} from 'lucide-react'
import {
  deleteGenieConversation,
  getGenieConversation,
  listGenieConversations,
  streamGenieChat,
} from '../lib/api'
import { getCuisineImage } from '../lib/cuisineMedia'
import type {
  Cart,
  GenieConversationSummary,
  GenieMessage,
  GenieToolEvent,
} from '../types/api'

interface GenieChatViewProps {
  signedIn: boolean
  cart: Cart | null
  onOpenAuth: () => void
  onRefreshCart: () => Promise<void>
  onUpdateQty: (itemId: number, quantity: number) => Promise<void>
  onClearCart: () => Promise<void>
  onOpenCartDrawer: () => void
}

const STARTER_PROMPTS = [
  'Find vegetarian food under ₹300.',
  'Show me spicy food.',
  'Find Jain-friendly restaurants.',
  'I want something delivered in 30 minutes.',
  'Track my latest order.',
]

export function GenieChatView({
  signedIn,
  cart,
  onOpenAuth,
  onRefreshCart,
  onUpdateQty,
  onClearCart,
  onOpenCartDrawer,
}: GenieChatViewProps) {
  const [conversations, setConversations] = useState<GenieConversationSummary[]>([])
  const [activeConvId, setActiveConvId] = useState<number | null>(null)
  const [messages, setMessages] = useState<GenieMessage[]>([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [activeToolLabel, setActiveToolLabel] = useState<string | null>(null)
  const [liveToolEvents, setLiveToolEvents] = useState<GenieToolEvent[]>([])
  const [error, setError] = useState<string | null>(null)
  const [lastFailedPrompt, setLastFailedPrompt] = useState<string | null>(null)

  const bottomRef = useRef<HTMLDivElement | null>(null)

  const loadConversations = useCallback(async () => {
    if (!signedIn) return
    try {
      const list = await listGenieConversations()
      setConversations(list)
    } catch {
      // non-fatal
    }
  }, [signedIn])

  useEffect(() => {
    if (!signedIn) return
    let cancelled = false
    listGenieConversations()
      .then((list) => {
        if (!cancelled) setConversations(list)
      })
      .catch(() => {
        // non-fatal
      })
    return () => {
      cancelled = true
    }
  }, [signedIn])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streamingText, activeToolLabel])

  const handleSelectConversation = async (convId: number) => {
    setError(null)
    try {
      const detail = await getGenieConversation(convId)
      setActiveConvId(detail.id)
      setMessages(detail.messages)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load conversation')
    }
  }

  const handleNewChat = () => {
    setActiveConvId(null)
    setMessages([])
    setStreamingText('')
    setLiveToolEvents([])
    setError(null)
    setLastFailedPrompt(null)
  }

  const handleClearChat = async () => {
    if (activeConvId !== null) {
      try {
        await deleteGenieConversation(activeConvId)
      } catch {
        // ignore if already deleted
      }
    }
    handleNewChat()
    await loadConversations()
  }

  const sendPrompt = async (promptText: string) => {
    const trimmed = promptText.trim()
    if (!trimmed || streaming) return

    setError(null)
    setLastFailedPrompt(null)
    setStreaming(true)
    setStreamingText('')
    setActiveToolLabel(null)
    setLiveToolEvents([])

    const optimisticUserMsg: GenieMessage = {
      id: Date.now(),
      role: 'user',
      content: trimmed,
      tool_events: [],
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, optimisticUserMsg])
    setInput('')

    let accumulatedText = ''
    const collectedTools: GenieToolEvent[] = []
    let resolvedConvId = activeConvId

    try {
      await streamGenieChat(
        { conversation_id: activeConvId, message: trimmed },
        (event) => {
          if (event.type === 'tool_start') {
            setActiveToolLabel(event.label)
          } else if (event.type === 'tool_result') {
            setActiveToolLabel(null)
            const ev: GenieToolEvent = {
              tool: event.tool,
              ok: event.ok,
              summary: event.summary,
            }
            collectedTools.push(ev)
            setLiveToolEvents([...collectedTools])
          } else if (event.type === 'cart_updated') {
            void onRefreshCart()
          } else if (event.type === 'token') {
            accumulatedText += event.text
            setStreamingText(accumulatedText)
          } else if (event.type === 'done') {
            resolvedConvId = event.conversation_id
            setActiveConvId(event.conversation_id)
          } else if (event.type === 'error') {
            setError(event.message)
            setLastFailedPrompt(trimmed)
          }
        },
      )

      if (accumulatedText) {
        const assistantMsg: GenieMessage = {
          id: Date.now() + 1,
          role: 'assistant',
          content: accumulatedText,
          tool_events: collectedTools,
          created_at: new Date().toISOString(),
        }
        setMessages((prev) => [...prev, assistantMsg])
      }
      setStreamingText('')
      setLiveToolEvents([])
      if (resolvedConvId !== null) {
        void loadConversations()
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reach Genie')
      setLastFailedPrompt(trimmed)
    } finally {
      setStreaming(false)
      setActiveToolLabel(null)
    }
  }

  if (!signedIn) {
    return (
      <section className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
        <div className="rounded-2xl border border-stone-200 bg-white p-10 text-center shadow-2xs">
          <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600">
            <Sparkles className="h-6 w-6" />
          </span>
          <h1 className="mt-4 font-['Plus_Jakarta_Sans'] text-xl font-bold text-stone-900">
            Meet Genie, your personal food assistant
          </h1>
          <p className="mt-1.5 text-sm text-stone-600">
            Sign in so Genie can remember your dietary preferences, block allergens, check your
            budget, and manage your cart safely.
          </p>
          <button
            type="button"
            onClick={onOpenAuth}
            className="mt-5 rounded-full bg-emerald-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700"
          >
            Sign in to chat
          </button>
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Conversational Chat */}
        <div className="flex h-[calc(100vh-8.5rem)] min-h-[540px] flex-col overflow-hidden rounded-2xl border border-stone-200/80 bg-white shadow-2xs lg:col-span-8">
          {/* Chat Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 px-5 py-3.5">
            <div className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-600 text-white">
                <Bot className="h-4.5 w-4.5" />
              </span>
              <div>
                <h1 className="font-['Plus_Jakarta_Sans'] text-base font-bold text-stone-900">
                  Genie Assistant
                </h1>
                <p className="text-[11px] text-stone-500">
                  Searches menus, respects allergies &amp; confirms before ordering
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {conversations.length > 0 && (
                <select
                  aria-label="Conversation history"
                  value={activeConvId ?? ''}
                  onChange={(e) => {
                    const val = e.target.value
                    if (val) void handleSelectConversation(Number(val))
                  }}
                  className="max-w-44 rounded-lg border border-stone-200 bg-[#FAF9F6] px-2.5 py-1.5 text-xs text-stone-700 focus:border-emerald-500 focus:outline-none"
                >
                  <option value="" disabled>
                    History ({conversations.length})
                  </option>
                  {conversations.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title}
                    </option>
                  ))}
                </select>
              )}
              <button
                type="button"
                onClick={handleNewChat}
                className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-stone-700 hover:border-emerald-300"
              >
                <MessageSquarePlus className="h-3.5 w-3.5" />
                New
              </button>
              <button
                type="button"
                onClick={() => void handleClearChat()}
                className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-stone-500 hover:border-red-200 hover:text-red-600"
                title="Clear conversation"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear
              </button>
            </div>
          </div>

          {/* Messages Scroll Area */}
          <div className="flex-1 overflow-y-auto bg-[#FAF9F6]/60 px-5 py-5 space-y-4">
            {messages.length === 0 && !streaming ? (
              <div className="mx-auto max-w-lg py-10 text-center">
                <p className="font-['Plus_Jakarta_Sans'] text-lg font-bold text-stone-900">
                  What are you craving today?
                </p>
                <p className="mt-1 text-xs text-stone-500">
                  Tell Genie your budget, spice level, or allergies—every preference stays active
                  across the chat.
                </p>
                <div className="mt-6 flex flex-wrap justify-center gap-2">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => void sendPrompt(prompt)}
                      className="rounded-full border border-stone-200 bg-white px-3.5 py-2 text-xs font-medium text-stone-700 shadow-2xs transition hover:border-emerald-400 hover:bg-emerald-50/60 hover:text-emerald-800"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex flex-col ${
                    msg.role === 'user' ? 'items-end' : 'items-start'
                  }`}
                >
                  {msg.role === 'assistant' && msg.tool_events.length > 0 && (
                    <div className="mb-1.5 flex flex-wrap gap-1.5">
                      {msg.tool_events.map((ev, idx) => (
                        <span
                          key={idx}
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                            ev.ok
                              ? 'bg-emerald-50 text-emerald-700'
                              : 'bg-amber-50 text-amber-800'
                          }`}
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          {ev.summary}
                        </span>
                      ))}
                    </div>
                  )}

                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                      msg.role === 'user'
                        ? 'bg-emerald-600 text-white'
                        : 'border border-stone-200/80 bg-white text-stone-800 shadow-2xs'
                    }`}
                  >
                    {msg.content}
                  </div>
                  <span className="mt-1 px-1 text-[10px] text-stone-400">
                    {new Date(msg.created_at).toLocaleTimeString([], {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                </div>
              ))
            )}

            {/* Live streaming & tool execution indicator */}
            {streaming && (
              <div className="flex flex-col items-start space-y-2">
                {liveToolEvents.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {liveToolEvents.map((ev, idx) => (
                      <span
                        key={idx}
                        className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700"
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        {ev.summary}
                      </span>
                    ))}
                  </div>
                )}

                {activeToolLabel && (
                  <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-white px-3 py-1.5 text-xs font-medium text-emerald-700 shadow-2xs">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    {activeToolLabel}
                  </div>
                )}

                {streamingText ? (
                  <div className="max-w-[85%] rounded-2xl border border-stone-200/80 bg-white px-4 py-3 text-sm leading-relaxed text-stone-800 shadow-2xs whitespace-pre-wrap">
                    {streamingText}
                  </div>
                ) : (
                  !activeToolLabel && (
                    <div className="inline-flex items-center gap-1.5 rounded-2xl border border-stone-200/80 bg-white px-4 py-3 text-xs text-stone-500">
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-600" />
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-600 [animation-delay:120ms]" />
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-600 [animation-delay:240ms]" />
                    </div>
                  )
                )}
              </div>
            )}

            {error && (
              <div className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800">
                <span className="inline-flex items-center gap-2">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  {error}
                </span>
                {lastFailedPrompt && (
                  <button
                    type="button"
                    onClick={() => void sendPrompt(lastFailedPrompt)}
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-white px-2.5 py-1 text-xs font-semibold text-red-700 shadow-2xs hover:bg-red-100"
                  >
                    <RotateCcw className="h-3 w-3" />
                    Retry
                  </button>
                )}
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          {/* Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              void sendPrompt(input)
            }}
            className="flex items-center gap-2 border-t border-stone-100 bg-white px-4 py-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={streaming}
              placeholder="Ask Genie for food, budget filters, or order updates..."
              className="flex-1 rounded-xl border border-stone-200 bg-[#FAF9F6] px-4 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:border-emerald-500 focus:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </form>
        </div>

        {/* Right: Live Synchronized Cart Panel */}
        <aside className="flex flex-col rounded-2xl border border-stone-200/80 bg-white p-5 shadow-2xs lg:col-span-4">
          <div className="flex items-center justify-between border-b border-stone-100 pb-3.5">
            <div className="flex items-center gap-2">
              <ShoppingBag className="h-4.5 w-4.5 text-emerald-600" />
              <h2 className="font-['Plus_Jakarta_Sans'] text-base font-bold text-stone-900">
                Live Cart
              </h2>
            </div>
            {cart && cart.total_items > 0 && (
              <button
                type="button"
                onClick={() => void onClearCart()}
                className="text-xs font-semibold text-stone-400 hover:text-red-600"
              >
                Clear
              </button>
            )}
          </div>

          {!cart || cart.items.length === 0 ? (
            <div className="flex flex-1 flex-col items-center justify-center py-12 text-center">
              <ShoppingBag className="h-8 w-8 text-stone-300" />
              <p className="mt-3 text-sm font-semibold text-stone-700">Your cart is empty</p>
              <p className="mt-1 text-xs text-stone-500">
                Ask Genie to add dishes and they&apos;ll appear here in real time.
              </p>
            </div>
          ) : (
            <div className="flex flex-1 flex-col justify-between pt-4">
              <div className="space-y-4">
                {cart.restaurant && (
                  <div className="flex items-center gap-3 rounded-xl bg-[#FAF9F6] p-3">
                    <img
                      src={getCuisineImage(cart.restaurant.cuisine)}
                      alt={cart.restaurant.name}
                      className="h-11 w-11 rounded-lg object-cover"
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-stone-900">
                        {cart.restaurant.name}
                      </p>
                      <p className="inline-flex items-center gap-1 text-xs text-stone-500">
                        <Clock className="h-3 w-3 text-emerald-600" />
                        Est. {cart.estimated_delivery_mins ?? 25} mins
                      </p>
                    </div>
                  </div>
                )}

                <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
                  {cart.items.map((item) => (
                    <div
                      key={item.id}
                      className="flex items-center justify-between gap-2 border-b border-stone-100 pb-2.5"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-xs font-semibold text-stone-900">
                          {item.name}
                        </p>
                        <p className="text-[11px] text-stone-500">
                          ₹{item.unit_price} × {item.quantity} = ₹{item.line_total.toFixed(0)}
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5 rounded-lg border border-stone-200 bg-[#FAF9F6] px-1.5 py-0.5">
                        <button
                          type="button"
                          onClick={() => void onUpdateQty(item.id, item.quantity - 1)}
                          className="p-0.5 text-stone-600 hover:text-stone-900"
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
                          className="p-0.5 text-stone-600 hover:text-stone-900"
                          aria-label="Increase"
                        >
                          <Plus className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="mt-4 border-t border-stone-100 pt-4 space-y-3">
                <div className="flex items-center justify-between text-sm">
                  <span className="text-stone-600">Subtotal ({cart.total_items} items)</span>
                  <span className="font-bold text-stone-900">₹{cart.subtotal.toFixed(0)}</span>
                </div>
                <button
                  type="button"
                  onClick={onOpenCartDrawer}
                  className="w-full rounded-xl bg-emerald-600 py-2.5 text-sm font-bold text-white shadow-xs transition hover:bg-emerald-700"
                >
                  Review &amp; Place Order
                </button>
              </div>
            </div>
          )}
        </aside>
      </div>
    </section>
  )
}
