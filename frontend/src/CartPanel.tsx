import { useEffect, useImperativeHandle, useState, type Ref } from 'react'
import { ArrowRight, Package, RefreshCw, ShoppingBag } from 'lucide-react'
import OrderSummary from './OrderSummary'
import { getCart, removeCartItem, type Cart } from './api'

type Props = {
  token: string
  ref: Ref<{ syncCart: (updated?: Cart) => void }>
  revision: number
  onRefresh: () => void
  onEditing: (editing: boolean) => void
  onHistory: () => void
  onReview: () => void
  missingAddress: boolean
  onAddress: () => void
  busy: boolean
}

export default function CartPanel({ token, ref, revision, onRefresh, onReview, onHistory, onEditing, missingAddress, onAddress, busy }: Props) {
  const [removing, setRemoving] = useState<string | null>(null)
  const [result, setResult] = useState<{
    revision: number
    cart: Cart | null
    error: string
  } | null>(null)
  const loading = result?.revision !== revision
  const cart = result?.cart
  const error = loading ? '' : result?.error

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    getCart(token, signal)
      .then(data => {
        if (!signal.aborted) setResult({ revision, cart: data, error: '' })
      })
      .catch(err => {
        if (signal.aborted) return
        const message = err instanceof Error ? err.message : 'Could not load your cart.'
        setResult(previous => ({ revision, cart: previous?.cart ?? null, error: message }))
      })

    return () => controller.abort()
  }, [token, revision])

  useImperativeHandle(ref, () => ({ syncCart }))

  function syncCart(updated?: Cart) {
    if (updated && cart && updated.cart_version <= cart.cart_version) return
    if (!updated || loading || removing) {
      onRefresh()
      return
    }
    setResult({ revision, cart: updated, error: '' })
    onEditing(true)
    onEditing(false)
  }

  async function remove(itemId: string) {
    if (busy || loading || removing) return
    setRemoving(itemId)
    onEditing(true)
    try {
      const updated = await removeCartItem(token, itemId)
      setResult({ revision, cart: updated, error: '' })
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Could not remove the item.'
      setResult(previous => ({ revision, cart: previous?.cart ?? null, error: message }))
    } finally {
      setRemoving(null)
      onEditing(false)
    }
  }

  return (
    <aside className="cart" id="cart-panel" aria-label="Your cart">
      <div className="cart-heading">
        <h2>Your cart</h2>
        <button type="button" onClick={onRefresh} disabled={loading || !!removing}>
          <RefreshCw size={15} />{loading ? 'Updating…' : 'Refresh'}
        </button>
      </div>

      <button className="cart-history" type="button" onClick={onHistory} disabled={busy}>
        <Package size={18} />Previous orders <ArrowRight size={16} />
      </button>
      {error && (
        <p role="alert">
          {error} {cart && 'Showing the last saved totals.'}
        </p>
      )}

      {loading && !cart && <p role="status">Loading your cart…</p>}

      {cart && cart.items.length === 0 && (
        <div className="empty-cart">
          <span><ShoppingBag size={34} strokeWidth={1.6} /></span>
          <h3>Your cart is empty</h3>
          <p>Ask Genie to add a dish and it’ll appear here.</p>
        </div>
      )}

      {cart && cart.items.length > 0 && (
        <>
          <OrderSummary cart={cart} onRemove={remove} removing={removing}
            disabled={busy || loading || !!error || !!removing} />
          {missingAddress && <p>Save a delivery address before placing your order.</p>}
          <button type="button" className="primary review" disabled={busy || loading || !!error || !!removing}
            onClick={missingAddress ? onAddress : onReview}>
            {missingAddress ? 'Add delivery address' : 'Review order'} <ArrowRight size={18} />
          </button>
        </>
      )}
    </aside>
  )
}
