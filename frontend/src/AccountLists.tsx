import { useEffect, useState, type SubmitEvent } from 'react'
import { ArrowUpRight, MapPin, Plus, Trash2 } from 'lucide-react'
import { accountRequest, type PastOrder, type SavedAddress, type Settings } from './api'
import DishPhoto from './DishPhoto'

type Token = { token: string }
type History = { orders: PastOrder[]; has_more: boolean }

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Please try again.'
}

export function OrderHistory({ token, choose }: Token & { choose: (message: string) => void }) {
  const [history, setHistory] = useState<History | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    accountRequest<History>(token, 'orders/history', { signal: controller.signal })
      .then(setHistory)
      .catch(err => { if (!controller.signal.aborted) setError(errorMessage(err)) })
    return () => controller.abort()
  }, [token])

  async function more() {
    if (!history || loading) return
    setLoading(true)
    setError('')
    try {
      const next = await accountRequest<History>(token, 'orders/history?offset=' + history.orders.length)
      setHistory({ orders: [...history.orders, ...next.orders], has_more: next.has_more })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="order-history">
      <h2>Previous orders</h2>
      {error && <p role="alert">{error}</p>}
      {!history && !error && <p role="status">Loading orders…</p>}
      {history?.orders.length === 0 && <p>Your first order will appear here once you place it.</p>}
      {history?.orders.map(order => (
        <article className="account-card" key={order.order_id}>
          <div className="past-head">
            {order.items[0] && <DishPhoto name={order.items[0].name} />}
            <div>
              <strong>{Array.from(new Set(order.items.map(item => item.restaurant))).join(', ')}</strong>
              <small>{new Date(order.placed_at).toLocaleString('en-IN', {
                dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
              })}</small>
              <small>{order.status.replaceAll('_', ' ').toLowerCase()}</small>
            </div>
            <strong>₹{order.total}</strong>
          </div>
          {order.items.map((item, index) => (
            <div className="account-line" key={index}>
              <span>{item.quantity} × {item.name}</span><span>₹{item.unit_price * item.quantity}</span>
            </div>
          ))}
          <details>
            <summary>Order details</summary>
            <p>{order.delivery_address || order.delivery_city}</p>
            {order.pricing && (
              <div className="account-line">
                <span>Platform ₹{order.pricing.platform_fee} · GST ₹{order.pricing.gst}</span>
                <span>Delivery ₹{order.pricing.delivery_fee}</span>
              </div>
            )}
            <small>Order {order.order_id}</small>
          </details>
          <button className="secondary" type="button" onClick={() => choose(
            'Find these dishes again and show current prices: ' +
            order.items.map(item => item.quantity + ' × ' + item.name + ' from ' + item.restaurant).join(', ')
          )}>Find again <ArrowUpRight size={16} /></button>
        </article>
      ))}
      {history?.has_more && <button type="button" disabled={loading} onClick={more}>Show older orders</button>}
    </section>
  )
}

export function AddressBook({ token, settings, onSaved, edit }: Token & {
  settings: Settings
  onSaved: () => void
  edit: () => void
}) {
  const [saved, setSaved] = useState<SavedAddress[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [remove, setRemove] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    accountRequest<SavedAddress[]>(token, 'addresses', { signal: controller.signal })
      .then(setSaved)
      .catch(err => { if (!controller.signal.aborted) setError(errorMessage(err)) })
    return () => controller.abort()
  }, [token])

  async function action(path: string, method: 'POST' | 'DELETE', label?: string) {
    setBusy(true)
    setError('')
    try {
      await accountRequest(token, path, { method, body: label ? JSON.stringify({ label }) : undefined })
      if (path.endsWith('/use')) {
        onSaved()
      } else {
        setSaved(await accountRequest<SavedAddress[]>(token, 'addresses'))
      }
      setRemove(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const label = String(new FormData(event.currentTarget).get('label')).trim()
    if (label) void action('addresses', 'POST', label)
  }

  return (
    <section>
      <h2>Saved addresses</h2>
      <article className="account-card">
        <strong><MapPin size={17} /> Current delivery address</strong>
        <p>{settings.profile.address || 'Set your address'} · {settings.profile.city}</p>
        <button type="button" className="secondary" onClick={edit} disabled={busy}>Change address</button>
        {settings.profile.address && !saved.some(row => row.active) && (
          <form className="address-save" onSubmit={save}>
            <input name="label" aria-label="Address label" placeholder="Home, Work…" maxLength={40} required />
            <button className="primary" type="submit" disabled={busy}><Plus size={16} />Save address</button>
          </form>
        )}
      </article>
      {error && <p role="alert">{error}</p>}
      {saved.map(row => (
        <article key={row.id} className="account-card">
          <strong>{row.label} {row.active && '· In use'}</strong>
          <p>{row.address} · {row.city}</p>
          <small>{row.pinned ? 'Map pin saved' : 'Estimated location'}</small>
          <div className="address-actions">
            {!row.active && (
              <button className="secondary" type="button" disabled={busy}
                onClick={() => action('addresses/' + row.id + '/use', 'POST')}>Use address</button>
            )}
            {remove === row.id ? (
              <>
                <button type="button" disabled={busy}
                  onClick={() => action('addresses/' + row.id, 'DELETE')}>Confirm removal</button>
                <button type="button" onClick={() => setRemove(null)}>Cancel</button>
              </>
            ) : (
              <button type="button" aria-label={'Remove ' + row.label} disabled={busy}
                onClick={() => setRemove(row.id)}><Trash2 size={16} />Remove</button>
            )}
          </div>
        </article>
      ))}
    </section>
  )
}
