import { useEffect, useState } from 'react'
import { cancelOrder, trackOrder, type OrderTracking, type PlacedOrder } from './api'
import './OrderPanel.css'
import RiderMap from './RiderMap'

type Props = {
  token: string
  order: PlacedOrder
}

const labels = {
  PLACED: 'Order placed',
  ACCEPTED: 'Restaurant accepted',
  PREPARING: 'Preparing your food',
  OUT_FOR_DELIVERY: 'Out for delivery',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}

export default function OrderPanel({ token, order }: Props) {
  const [tracking, setTracking] = useState<OrderTracking | null>(null)
  const [now, setNow] = useState(Date.now)
  const [cancelling, setCancelling] = useState(false)
  const [trackingError, setTrackingError] = useState('')
  const [cancelError, setCancelError] = useState('')

  const status = tracking?.status ?? 'PLACED'
  const finished = status === 'DELIVERED' || status === 'CANCELLED'
  const deadline = Date.parse(tracking?.cancel_until ?? order.cancel_until)
  const seconds = Math.max(0, Math.ceil((deadline - now) / 1000))
  const canCancel = status === 'PLACED' && seconds > 0 && (tracking?.can_cancel ?? true)

  useEffect(() => {
    if (!canCancel) return

    const timer = window.setInterval(() => setNow(Date.now()), 200)
    return () => window.clearInterval(timer)
  }, [canCancel])

  useEffect(() => {
    if (finished || cancelling) return

    const controller = new AbortController()
    let timer: number | undefined

    async function poll() {
      try {
        const latest = await trackOrder(token, order.order_id, controller.signal)
        if (controller.signal.aborted) return

        setTracking(latest)
        setTrackingError('')

        if (latest.status === 'DELIVERED' || latest.status === 'CANCELLED') {
          return
        }
      } catch {
        if (controller.signal.aborted) return
        setTrackingError('Tracking unavailable. Retrying…')
      }

      timer = window.setTimeout(poll, 2500)
    }

    void poll()

    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [token, order.order_id, finished, cancelling])

  async function cancel() {
    if (cancelling || !canCancel || Date.now() >= deadline) return

    setCancelling(true)
    setCancelError('')

    try {
      const result = await cancelOrder(token, order.order_id)
      setTracking(result)
      setTrackingError('')
    } catch (error) {
      setCancelError(
        error instanceof Error ? error.message : 'Could not confirm cancellation.',
      )
    } finally {
      setCancelling(false)
      setNow(Date.now())
    }
  }

  const cancelButton = (canCancel || cancelling) && (
    <button className="cancel-order" type="button" onClick={cancel} disabled={cancelling}>
      {cancelling ? 'Cancelling…' : `Cancel order · ${seconds}s`}
    </button>
  )

  return (
    <aside className="order-panel" aria-label="Latest order">
      <div className="order-details">
        <strong role="status">{labels[status]}</strong>
        <span>₹{order.total} · #{order.order_id.slice(0, 8)}</span>

        {!finished && (
          <span>ETA {tracking?.remaining_eta_minutes ?? order.eta_minutes} min</span>
        )}
      </div>
      <RiderMap token={token} order={order} tracking={tracking}
        statusLabel={labels[status]} cancelButton={cancelButton} cancelError={cancelError} />
      {cancelButton}

      {order.delivery_address && (
        <p className="order-address">
          <strong>Deliver to</strong> {order.delivery_address} · {order.delivery_city}
        </p>
      )}
      {trackingError && <p role="alert">{trackingError}</p>}
      {cancelError && !finished && <p role="alert">{cancelError}</p>}
    </aside>
  )
}
