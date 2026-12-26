import { useEffect, useRef, useState, type ReactNode } from 'react'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { getRiderRoute, type OrderTracking, type PlacedOrder, type RiderRoute } from './api'
import OrderSummary from './OrderSummary'
import { buildPath } from './riderMotion'
import './RiderMap.css'

type Props = {
  token: string
  order: PlacedOrder
  statusLabel: string
  cancelButton: ReactNode
  cancelError: string
  tracking: OrderTracking | null
}

function RouteCanvas({ route, tracking }: {
  route: RiderRoute
  tracking: OrderTracking | null
}) {
  const container = useRef<HTMLDivElement>(null)
  const rider = useRef<L.Marker | null>(null)
  const positionAt = useRef<ReturnType<typeof buildPath> | null>(null)

  useEffect(() => {
    if (!container.current) return

    const map = L.map(container.current)

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map)

    L.polyline(route.path, {
      color: '#b83b15',
      weight: 5,
      dashArray: route.source === 'direct' ? '8 10' : undefined,
    }).addTo(map)

    route.stops.forEach((point, index) => {
      const last = index === route.stops.length - 1

      L.circleMarker(point, {
        radius: 7,
        color: 'white',
        fillColor: last ? '#14764b' : '#254b91',
        fillOpacity: 1,
      }).addTo(map).bindTooltip(last ? 'Delivery point' : `Pickup ${index + 1}`)
    })

    const bounds = L.latLngBounds([...route.path, ...route.stops])
    function fitRoute() {
      map.fitBounds(bounds, { padding: [32, 32], maxZoom: 16, animate: false })
    }
    fitRoute()
    map.on('resize', fitRoute)

    positionAt.current = buildPath(route.path)

    rider.current = L.marker(route.path[0], {
      icon: L.divIcon({
        className: 'rider-pin',
        html: '<span>➤</span>',
        iconSize: [32, 32],
        iconAnchor: [16, 16],
      }),
      title: 'Simulated rider',
    }).addTo(map)

    return () => {
      rider.current = null
      positionAt.current = null
      map.off('resize', fitRoute)
      map.remove()
    }
  }, [route])

  useEffect(() => {
    const moving = tracking?.status === 'OUT_FOR_DELIVERY'
    const start = Date.parse(tracking?.delivery_started_at ?? '')
    const end = Date.parse(tracking?.simulated_delivery_at ?? '')

    function draw() {
      if (!rider.current || !positionAt.current) return

      const progress = tracking?.status === 'DELIVERED' ? 1
        : moving && end > start ? (Date.now() - start) / (end - start) : 0

      const { position, angle } = positionAt.current(progress)

      rider.current.setLatLng(position)

      const arrow = rider.current.getElement()?.querySelector('span')
      if (arrow) arrow.style.transform = `rotate(${angle}deg)`
    }

    draw()

    if (!moving) return

    const timer = window.setInterval(draw, 100)
    return () => window.clearInterval(timer)
  }, [tracking])

  return (
    <div
      className="route-canvas"
      ref={container}
      aria-label="Delivery route map"
    />
  )
}

export default function RiderMap({ token, order, tracking, statusLabel, cancelButton, cancelError }: Props) {
  const orderId = order.order_id
  const cancelled = tracking?.status === 'CANCELLED'
  const dialog = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(true)
  const [route, setRoute] = useState<RiderRoute | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    dialog.current?.showModal()
  }, [orderId])

  useEffect(() => {
    if (!open || route || cancelled) return

    const controller = new AbortController()

    getRiderRoute(token, orderId, controller.signal)
      .then(data => {
        if (!controller.signal.aborted) setRoute(data)
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setError('Map unavailable. Close and try again.')
        }
      })

    return () => controller.abort()
  }, [open, route, token, orderId, cancelled])

  return (
    <>
      <button
        type="button"
        className="map-button"
        onClick={() => {
          setError('')
          dialog.current?.showModal()
          setOpen(true)
        }}
      >
        {cancelled ? 'View receipt' : 'View map'}
      </button>

      <dialog
        ref={dialog}
        className="rider-dialog"
        aria-label="Rider tracking"
        onClose={() => setOpen(false)}
      >
        <div className="map-heading">
          <div>
            <strong role="status">{statusLabel}</strong>
            {!cancelled && tracking?.status !== 'DELIVERED' && (
              <span>ETA {tracking?.remaining_eta_minutes ?? order.eta_minutes} min</span>
            )}
          </div>
          <button type="button" onClick={() => dialog.current?.close()}>
            Close
          </button>
        </div>

        {open && route && !cancelled && (
          <>
            <RouteCanvas route={route} tracking={tracking} />

            <p>Simulated rider · Blue markers show pickups. Green marks the delivery point.</p>

            <p>
              {route.source === 'geoapify'
                ? 'Motorcycle route by Geoapify'
                : 'Dashed line shows a direct estimate. Road routing is unavailable.'}
            </p>

            {route.estimated_destination && (
              <p>Approximate delivery area. No verified delivery pin.</p>
            )}
          </>
        )}

        {open && !cancelled && !route && !error && <p role="status">Loading route…</p>}
        {!cancelled && error && <p role="alert">{error}</p>}
        <section className="order-receipt" aria-label="Order details">
          <div className="receipt-heading">
            <h2>Order details</h2>
            <strong>{cancelled ? 'Amount due ₹0' : `Total payable ₹${order.total}`}</strong>
          </div>
          <p>Order #{orderId.slice(0, 8)}{order.placed_at && ' · ' +
            new Date(order.placed_at).toLocaleString('en-IN', {
              dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
            })}</p>
          <p><strong>Deliver to</strong> {order.delivery_address} · {order.delivery_city}</p>
          {order.receipt && <OrderSummary cart={order.receipt} receipt />}
          {cancelled && <p>Order cancelled. No payment is due.</p>}
        </section>
        {cancelButton && <div className="receipt-actions">{cancelButton}</div>}
        {cancelError && !cancelled && <p role="alert">{cancelError}</p>}
      </dialog>
    </>
  )
}
