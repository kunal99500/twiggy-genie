import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import {
  ArrowUp, ArrowUpRight, Clock3, Flame, Leaf, LogOut, ShoppingBag, Sparkles, Utensils,
} from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { chatEvents, type OrderPreview } from './chatEvents'
import OrderSummary from './OrderSummary'
import CartPanel from './CartPanel'
import OrderPanel from './OrderPanel'
import type { Cart, PlacedOrder } from './api'
import './Chat.css'
import GroupCart, { InviteFriends } from './GroupCart'
import { Dictation, ReadAloud } from './Voice'
import { DishGallery, type Match } from './DishGallery'
import DeliveryPin from './DeliveryPin'
import MealGuide from './MealGuide'
import ProfileSettings from './ProfileSettings'

const cartTools = new Set([
  'add_to_cart',
  'update_cart_item',
  'remove_cart_item',
  'place_order',
  'view_cart',
  'preview_order',
])

const prompts = [
  { title: 'Spicy under ₹300', icon: Flame, text: 'Show me spicy food under ₹300 including fees.' },
  { title: 'Vegetarian picks', icon: Leaf, text: 'Suggest vegetarian dishes that fit my preferences.' },
  { title: 'Within 30 minutes', icon: Clock3, text: 'Show me food that can arrive within 30 minutes.' },
]

const replyElements = [
  'p', 'strong', 'em', 'ul', 'ol', 'li', 'blockquote', 'code', 'pre',
  'table', 'thead', 'tbody', 'tr', 'td', 'th', 'hr', 'br', 'del',
]

type Props = {
  group: string | null
  initialDish: string
  token: string
  onSignOut: () => void
}

type Turn = {
  question: string
  reply: string
  tools: Record<string, string>
  preview?: OrderPreview
  addressRequired?: boolean
  matches?: Match[]
}

export default function Chat(props: Props) {
  if (props.group) return <GroupCart {...props} group={props.group} />
  return <Conversation {...props} />
}

function Conversation({ token, onSignOut, initialDish }: Props) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [draft, setDraft] = useState(initialDish ? `Show me ${initialDish} near me.` : '')
  const [approval, setApproval] = useState<'order' | 'extra' | null>(null)
  const [editingCart, setEditingCart] = useState(false)
  const [busy, setBusy] = useState(false)
  const [missingAddress, setMissingAddress] = useState(false)
  const [profileRevision, setProfileRevision] = useState(0)
  const [cartRevision, setCartRevision] = useState(0)
  const [order, setOrder] = useState<PlacedOrder | null>(null)
  const [showCart, setShowCart] = useState(false)
  const conversation = useRef<string | null>(null)
  const request = useRef<AbortController | null>(null)
  const cartPanel = useRef<{ syncCart: (updated?: Cart) => void }>(null)
  const profile = useRef<{ showOrders: () => void; showAddresses: () => void }>(null)
  const delivery = useRef<HTMLButtonElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const history = useRef<HTMLDivElement>(null)

  useEffect(() => {
    return () => request.current?.abort()
  }, [])

  useEffect(() => {
    const panel = history.current
    if (panel) panel.scrollTop = turns.length ? panel.scrollHeight : 0
  }, [turns])

  function refreshCart() {
    setApproval(null)
    setCartRevision(previous => previous + 1)
  }

  function cartEditing(editing: boolean) {
    setEditingCart(editing)
    if (editing) {
      setApproval(null)
      setTurns(previous => previous.map(turn => turn.preview ? { ...turn, preview: undefined } : turn))
    }
  }

  function profileSaved() {
    conversation.current = null
    setTurns([])
    setDraft('')
    setShowCart(false)
    setProfileRevision(value => value + 1)
    refreshCart()
  }

  function prepareMessage(text: string) {
    setDraft(text)
    setShowCart(false)
    composer.current?.focus()
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    void send(draft)
  }

  async function send(text: string) {
    const message = text.trim()
    if (!message || busy || editingCart || request.current) return

    setApproval(null)

    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setShowCart(false)
    setDraft('')

    const initial: Turn = { question: message, reply: '', tools: {} }
    setTurns(previous => [...previous, initial])
    let turn = initial

    function update(changes: Partial<Turn>) {
      turn = { ...turn, ...changes }
      const snapshot = turn
      setTurns(previous => [...previous.slice(0, -1), snapshot])
    }

    let preview: OrderPreview | undefined
    try {
      for await (const item of chatEvents(token, message, conversation.current, controller.signal)) {
        if (item.type === 'conversation') conversation.current = item.conversation_id
        if (item.type === 'token') update({ reply: turn.reply + item.text })
        if (item.type === 'final') {
          update({
            reply: item.message,
            preview: item.awaiting_confirmation ? preview : undefined,
            addressRequired: item.address_required,
          })
          if (item.address_required) setMissingAddress(true)
          if (item.awaiting_confirmation) {
            setApproval(item.extra_confirmation ? 'extra' : 'order')
          }
        }

        if (item.type === 'tool_call' || item.type === 'tool_result') {
          if (item.type === 'tool_result' && item.status === 'success' && cartTools.has(item.name)) {
            refreshCart()
          }

          if (item.type === 'tool_result' && item.status === 'success' && item.result.matches) {
            update({ matches: item.result.matches })
          }

          if (item.type === 'tool_result' && item.name === 'preview_order' && item.status === 'success') {
            const result = item.result
            if (result.cart && result.delivery_city && typeof result.eta_minutes === 'number') {
              preview = {
                cart: result.cart,
                delivery_address: result.delivery_address ?? null,
                delivery_city: result.delivery_city,
                location_is_estimate: result.location_is_estimate ?? true,
                eta_minutes: result.eta_minutes,
              }
            }
          }

          if (item.type === 'tool_result' && item.name === 'place_order' && item.status === 'success') {
            const result = item.result
            if (
              result.status === 'PLACED' &&
              result.order_id &&
              result.cancel_until &&
              typeof result.total === 'number' &&
              typeof result.eta_minutes === 'number'
            ) {
              setOrder({
                order_id: result.order_id,
                receipt: result.receipt ?? undefined,
                placed_at: result.placed_at ?? undefined,
                delivery_address: result.delivery_address ?? null,
                delivery_city: result.delivery_city ?? '',
                total: result.total,
                eta_minutes: result.eta_minutes,
                cancel_until: result.cancel_until,
              })
            }
          }

          const status = item.type === 'tool_call' ? 'Running…'
            : item.status === 'success' ? 'Done' : 'Failed'
          const label = item.name.replaceAll('_', ' ') + ' · ' + status
          update({ tools: { ...turn.tools, [item.run_id]: label } })
        }
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        refreshCart()
        update({ reply: error instanceof Error ? error.message : 'Connection interrupted.' })
      }
    } finally {
      request.current = null
      setBusy(false)
    }
  }

  return (
    <main className={showCart ? 'chat showing-cart' : 'chat'}>
      <div className="chat-top">
        <header>
          <div className="brand"><span><Utensils size={21} /></span>Twiggy Genie</div>
          <DeliveryPin onAddressChange={setMissingAddress}
            onSavedAddresses={() => profile.current?.showAddresses()}
            trigger={delivery} key={profileRevision} token={token} onRefresh={() => {
            setProfileRevision(value => value + 1)
            setTurns(previous => previous.map(turn => ({ ...turn, addressRequired: false, preview: undefined })))
            refreshCart()
          }} />
          <InviteFriends key={order?.order_id} token={token} disabled={busy || editingCart}
            syncCart={updated => cartPanel.current?.syncCart(updated)} />
          <ProfileSettings ref={profile} token={token} disabled={busy || editingCart} onSaved={profileSaved}
            onChoose={prepareMessage} onEditAddress={() => delivery.current?.click()} />
          <button
            type="button"
            className="cart-toggle"
            aria-controls="cart-panel"
            aria-expanded={showCart}
            onClick={() => setShowCart(previous => !previous)}
          >
            <ShoppingBag size={17} />{showCart ? 'Chat' : 'Cart'}
          </button>
          <button className="sign-out" type="button" onClick={onSignOut} aria-label="Sign out">
            <LogOut size={18} /><span>Sign out</span>
          </button>
        </header>
        {order && <OrderPanel key={order.order_id} token={token} order={order} />}
      </div>

      <div className="history" ref={history} role="log" aria-label="Conversation">
        <section className="welcome">
          <MealGuide token={token} revision={profileRevision} compact={turns.length > 0}
            choose={prepareMessage} />
        </section>
        {turns.length === 0 && (
          <section className="welcome">
            <h2>Try asking Genie</h2>
            <div className="prompts">
              {prompts.map(({ title, icon: Icon, text }) => (
                <button key={title} type="button" onClick={() => prepareMessage(text)}>
                  <span><Icon size={21} /></span>
                  {title}
                  <ArrowUpRight size={17} />
                </button>
              ))}
            </div>
          </section>
        )}
        {turns.map((turn, index) => (
          <article key={index}>
            <p className="question">{turn.question}</p>
            <div className="answer">
              <span className="genie-icon"><Sparkles size={18} /></span>
              <div>
                <strong>Genie</strong>
                {(!busy || index !== turns.length - 1) && <ReadAloud text={turn.reply} />}
                {Object.keys(turn.tools).length > 0 && (
                  <div className="tool-log">
                    {Object.entries(turn.tools).map(([id, label]) => (
                      <small key={id}>{label}</small>
                    ))}
                  </div>
                )}
                {turn.preview ? (
                  <div className="preview">
                    <div className="preview-heading">
                      <h3>Order preview</h3>
                      <span><Clock3 size={15} />{turn.preview.eta_minutes} min</span>
                    </div>
                    <p className="preview-address">
                      <strong>Deliver to</strong> {turn.preview.delivery_address} · {turn.preview.delivery_city}
                    </p>
                    <button type="button" className="secondary" disabled={busy}
                      onClick={() => delivery.current?.click()}>Change address</button>
                    {turn.preview.location_is_estimate && (
                      <p className="estimate">Delivery fees and ETA use your city centre estimate. Set a pin for a more precise quote.</p>
                    )}
                    <OrderSummary cart={turn.preview.cart} />
                  </div>
                ) : (
                  <div className="reply">
                    <Markdown
                      remarkPlugins={[remarkGfm]}
                      allowedElements={replyElements}
                      unwrapDisallowed
                      skipHtml
                    >
                      {turn.reply || 'Thinking…'}
                    </Markdown>
                    {turn.addressRequired && missingAddress && (
                      <button type="button" className="primary" onClick={() => delivery.current?.click()}>
                        Add delivery address
                      </button>
                    )}
                    {turn.matches && !busy && <DishGallery matches={turn.matches} choose={prepareMessage} />}
                  </div>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>

      <CartPanel token={token} revision={cartRevision} onRefresh={refreshCart}
        ref={cartPanel}
        onEditing={cartEditing} onHistory={() => profile.current?.showOrders()}
        missingAddress={missingAddress} onAddress={() => delivery.current?.click()}
        onReview={() => void send('Please preview my current cart.')} busy={busy} />

      <div className="composer">
        {approval && !busy && (
          <button type="button" className="primary confirm" onClick={() => void send('yes')}>
            {approval === 'extra' ? 'Yes, confirm the higher total' : 'Yes, place order'}
          </button>
        )}
        <form onSubmit={submit}>
          <Dictation disabled={busy} onText={text => prepareMessage([draft, text].filter(Boolean).join(' '))} />
          <textarea
            ref={composer}
            name="message"
            aria-label="Message Genie"
            autoComplete="off"
            placeholder="Ask Genie…"
            value={draft}
            onChange={event => setDraft(event.target.value)}
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault()
                event.currentTarget.form?.requestSubmit()
              }
            }}
            rows={1}
            maxLength={2000}
            required
          />
          <button className="primary send" type="submit" disabled={busy || editingCart || !draft.trim()}
            aria-label={busy ? 'Sending' : 'Send'}>
            <ArrowUp size={20} strokeWidth={2.5} />
          </button>
        </form>
      </div>
    </main>
  )
}
