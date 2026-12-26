import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import { Check, Copy, Link2, LogOut, Plus, Search, Share2, Users, Utensils, X } from 'lucide-react'
import { ApiError, requestJson, type Cart } from './api'
import DishPhoto from './DishPhoto'
import './GroupCart.css'

type Invite = { id: string; expires_at: string }
type Basket = {
  cart?: Cart
  version: number
  total: number
  pricing: Cart['pricing']
  items: {
    name: string
    contributor: string
    quantity: number
    price: number
    unit_price: number
    restaurant: string
    selected_spice_level: number | null
    removed_ingredients: string[]
  }[]
}
type Dish = {
  id: string
  name: string
  restaurant: string
  price: number
  diet: string
  spice: number
  allergens: string[]
}

function groupRequest<T>(token: string, path: string, options: RequestInit = {}) {
  return requestJson<T>('/api/groups' + path, {
    ...options,
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    cache: 'no-store',
  })
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : 'Could not update the shared cart.'
}

function useGroupSync(
  token: string,
  path: string | null,
  onUpdate: (basket: Basket) => void,
  onClosed: (message: string) => void,
) {
  const handlers = useRef({ onUpdate, onClosed })
  useEffect(() => {
    handlers.current = { onUpdate, onClosed }
  }, [onUpdate, onClosed])

  useEffect(() => {
    if (!path) return
    const groupPath = path
    const controller = new AbortController()
    const { signal } = controller
    let retry: number | undefined
    let refreshing = false
    let queued = false

    function stop(error: unknown) {
      if (signal.aborted) return
      if (error instanceof ApiError && [401, 403, 404, 409, 410, 422].includes(error.status)) {
        handlers.current.onClosed(error.message)
        controller.abort()
      }
    }

    async function refresh() {
      if (refreshing) {
        queued = true
        return
      }
      refreshing = true
      try {
        const basket = await groupRequest<Basket>(token, groupPath, { signal })
        if (!signal.aborted) handlers.current.onUpdate(basket)
      } catch (err) {
        stop(err)
      } finally {
        refreshing = false
        if (queued && !signal.aborted) {
          queued = false
          void refresh()
        }
      }
    }

    async function connect() {
      try {
        const response = await fetch('/api/groups' + path + '/events', {
          headers: { Authorization: `Bearer ${token}` }, cache: 'no-store', signal,
        })
        if (!response.ok || !response.body) throw new Error('Live updates unavailable')
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
        let buffer = ''
        while (!signal.aborted) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += value
          const frames = buffer.split(/\r?\n\r?\n/)
          buffer = frames.pop() ?? ''
          if (frames.some(frame => frame.startsWith('event: refresh'))) void refresh()
        }
      } catch (err) {
        stop(err)
      }
      if (!signal.aborted) {
        void refresh()
        retry = window.setTimeout(connect, 5000)
      }
    }

    void connect()
    return () => {
      controller.abort()
      window.clearTimeout(retry)
    }
  }, [token, path])
}

function inviteUrl(id: string) {
  const base = import.meta.env.VITE_PUBLIC_APP_URL || window.location.origin
  const url = new URL('/', base)
  url.searchParams.set('group', id)
  return url
}

export function InviteFriends({ token, syncCart, disabled }: {
  token: string
  syncCart: (cart?: Cart) => void
  disabled: boolean
}) {
  const [invite, setInvite] = useState<Invite | null>(null)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const link = useRef<HTMLTextAreaElement>(null)
  const initialLookup = useRef<AbortController | null>(null)
  const url = invite ? inviteUrl(invite.id) : null
  const local = url && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)

  useEffect(() => {
    const controller = new AbortController()
    initialLookup.current = controller
    groupRequest<{ invite: Invite | null }>(token, '/current', { signal: controller.signal })
      .then(data => {
        if (!controller.signal.aborted) setInvite(data.invite)
      })
      .catch(() => {
        // Opening the invitation retries against the server.
      })
    return () => controller.abort()
  }, [token])

  useGroupSync(token, invite ? '/' + invite.id : null, data => {
    if (data.cart) syncCart(data.cart)
  }, message => {
    setInvite(null)
    setCopied(false)
    setError(message)
    syncCart()
  })

  async function createInvite() {
    initialLookup.current?.abort()
    setBusy(true)
    setError('')
    try {
      setInvite(await groupRequest<Invite>(token, '', { method: 'POST' }))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  function open() {
    setError('')
    setCopied(false)
    dialog.current?.showModal()
    if (!invite && !busy) void createInvite()
  }

  async function endSharing() {
    if (!invite) return
    setBusy(true)
    setError('')
    try {
      await groupRequest(token, '/' + invite.id, { method: 'DELETE' })
      setInvite(null)
      dialog.current?.close()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  async function copy() {
    if (!url || !link.current) return
    setError('')
    try {
      await navigator.clipboard.writeText(url.href)
      setCopied(true)
    } catch {
      link.current.select()
      setError('Copy the selected link using Ctrl+C or your device’s Copy option.')
    }
  }

  async function share() {
    if (!url) return
    try {
      await navigator.share({ title: 'Join my Twiggy Genie order', url: url.href })
    } catch (err) {
      if (!(err instanceof DOMException && err.name === 'AbortError')) {
        setError('Sharing is unavailable. Use Copy link instead.')
      }
    }
  }

  return (
    <>
      <button type="button" className="invite-trigger" aria-label="Invite friends"
        aria-haspopup="dialog" disabled={disabled} onClick={open}>
        <Users size={18} /><span>Invite friends</span>
        {invite && <i aria-label="Group order active" />}
      </button>
      <dialog ref={dialog} className="invite-dialog" aria-labelledby="invite-title">
        <div className="invite-heading">
          <div className="invite-icon"><Users size={25} /></div>
          <button type="button" aria-label="Close invitation" onClick={() => dialog.current?.close()}>
            <X size={19} />
          </button>
        </div>
        <h2 id="invite-title">Invite friends</h2>
        <p>Share this link with friends or family in your city. Everyone can add dishes and see the bill. Only you can place the order.</p>
        {invite && url ? (
          <>
            <label htmlFor="invite-url"><Link2 size={17} />Group order link</label>
            <textarea id="invite-url" rows={2} ref={link} readOnly value={url.href}
              aria-label="Invitation link" onFocus={event => event.currentTarget.select()}
              onClick={event => event.currentTarget.select()} />
            <div className="invite-actions">
              <button type="button" className="primary" disabled={busy} onClick={copy}>
                {copied ? <Check size={18} /> : <Copy size={18} />}{copied ? 'Copied' : 'Copy link'}
              </button>
              {typeof navigator.share === 'function' && (
                <button className="secondary" type="button" disabled={busy} onClick={share}>
                  <Share2 size={17} />Share
                </button>
              )}
            </div>
            {local && <p className="local-link">This link opens on this computer only. Use your hosted app URL to invite people on other devices.</p>}
            <div className="invite-footer">
              <small>Ends at {new Date(invite.expires_at).toLocaleTimeString('en-IN', {
                hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata',
              })} IST or when you place the order.</small>
              <button type="button" disabled={busy} onClick={endSharing}>End sharing</button>
            </div>
          </>
        ) : busy ? <p role="status">Creating your link…</p> :
          <button type="button" className="primary" onClick={createInvite}>Create a new link</button>}
        {error && <p role="alert">{error}</p>}
      </dialog>
    </>
  )
}

export default function GroupCart({ token, group, onSignOut }: {
  token: string
  group: string
  onSignOut: () => void
}) {
  const [basket, setBasket] = useState<Basket | null>(null)
  const [menu, setMenu] = useState<Dish[]>([])
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const path = '/' + encodeURIComponent(group)

  const [ended, setEnded] = useState(false)

  function showBasket(data: Basket) {
    setBasket(previous => previous && previous.version > data.version ? previous : data)
  }

  useGroupSync(token, ended ? null : path, showBasket, message => {
    setEnded(true)
    setError(message)
    setNotice('')
    setBasket(null)
    setMenu([])
  })

  useEffect(() => {
    if (ended) return
    const controller = new AbortController()
    groupRequest<Dish[]>(token, path + '/menu?q=' + encodeURIComponent(query),
      { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setMenu(data) })
      .catch(err => {
        if (!controller.signal.aborted) setError(errorText(err))
      })
    return () => controller.abort()
  }, [token, path, query, ended])

  async function add(dish: Dish) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const result = await groupRequest<Basket>(token, path + '/items', {
        method: 'POST', body: JSON.stringify({ dish_id: dish.id }),
      })
      showBasket(result)
      setNotice(dish.name + ' added to the group cart.')
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  function search(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const term = String(new FormData(event.currentTarget).get('q')).trim()
    if (query !== term) {
      setMenu([])
      setQuery(term)
    }
  }

  return (
    <main className="landing group-page">
      <nav aria-label="Group order">
        <div className="brand"><span><Utensils size={21} /></span>Twiggy Genie</div>
        <a href="/">My cart</a>
        <button type="button" onClick={onSignOut}><LogOut size={16} />Sign out</button>
      </nav>
      <h1>Group order</h1>
      {!ended && <p>Everyone can see the shared cart. Only the host can review and place the order.</p>}
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {!basket && !ended && !error && <p role="status">Opening shared cart…</p>}
      {!ended && basket && (
        <div className="group-layout">
          <section>
            <form onSubmit={search}>
              <input name="q" aria-label="Find a dish" placeholder="Search dishes" maxLength={80} />
              <button className="primary" type="submit"><Search size={17} />Search</button>
            </form>
            <div className="group-menu">
              {menu.map(dish => (
                <article key={dish.id}>
                  <DishPhoto name={dish.name} />
                  <strong>{dish.name}</strong>
                  <small>{dish.restaurant} · {dish.diet} · Spice {dish.spice}/5</small>
                  {dish.allergens.length > 0 && <small>Contains {dish.allergens.join(', ')}</small>}
                  <button type="button" className="secondary" onClick={() => add(dish)} disabled={busy}>
                    <Plus size={16} />Add ₹{dish.price}
                  </button>
                </article>
              ))}
            </div>
            {!menu.length && <p>Try another dish or clear your search.</p>}
          </section>
          <aside aria-label="Shared cart" aria-live="polite">
            <h2>Shared cart</h2>
            {!basket.items.length && <p>Choose a dish to start the cart.</p>}
            {basket.items.map((item, index) => (
              <div className="shared-line" key={index}>
                <p>{item.quantity} × {item.name}<strong>₹{item.price}</strong></p>
                <small>{item.contributor} · {item.restaurant} · ₹{item.unit_price} each</small>
                {item.selected_spice_level != null && <small>Spice {item.selected_spice_level}/5</small>}
                {!!item.removed_ingredients.length && <small>Without {item.removed_ingredients.join(', ')}</small>}
              </div>
            ))}
            {basket.items.length > 0 && (
              <div className="shared-bill">
                <p>Food subtotal<strong>₹{basket.pricing.food_subtotal}</strong></p>
                <p>Platform fee<strong>₹{basket.pricing.platform_fee}</strong></p>
                <p>GST<strong>₹{basket.pricing.gst}</strong></p>
                <p>Delivery<strong>₹{basket.pricing.delivery_fee}</strong></p>
              </div>
            )}
            <p>Total with fees<strong>₹{basket.total}</strong></p>
          </aside>
        </div>
      )}
    </main>
  )
}
