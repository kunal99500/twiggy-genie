import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import { MapPin, LocateFixed, Search, X, ArrowLeft, ChevronDown } from 'lucide-react'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { getLocation, resolveLocation, saveLocation, saveWrittenAddress, type DeliveryPoint, type Point } from './api'
import './DeliveryPin.css'

type Props = {
  token: string
  trigger: React.RefObject<HTMLButtonElement | null>
  onRefresh: () => void
  onAddressChange: (missing: boolean) => void
  onSavedAddresses: () => void
}

function currentLocation(): Promise<GeolocationCoordinates> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('Location is unavailable. Enter your address manually.'))
      return
    }

    navigator.geolocation.getCurrentPosition(
      position => resolve(position.coords),
      () => reject(new Error('Could not get your location. Enter your address manually.')),
      { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 },
    )
  })
}

export default function DeliveryPin({ token, onRefresh, trigger, onAddressChange, onSavedAddresses }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const canvas = useRef<HTMLDivElement>(null)
  const lookup = useRef<AbortController | null>(null)

  const [address, setAddress] = useState('')
  const [current, setCurrent] = useState<DeliveryPoint | null>(null)
  const [typedStreet, setTypedStreet] = useState('')
  const [location, setLocation] = useState<DeliveryPoint | null>(null)
  const [matches, setMatches] = useState<DeliveryPoint[]>([])
  const [pin, setPin] = useState<Point | null>(null)
  const [manualPin, setManualPin] = useState(false)
  const [busy, setBusy] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    getLocation(token, controller.signal)
      .then(point => {
        if (!controller.signal.aborted) {
          setCurrent(point)
          onAddressChange(!point.address?.trim())
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setCurrent(null)
      })

    return () => {
      controller.abort()
      lookup.current?.abort()
    }
  }, [token, onAddressChange])

  function selectMatch(result: DeliveryPoint, needsPin = false) {
    setManualPin(needsPin)
    setLocation(result)
    setPin(needsPin ? null : [result.latitude, result.longitude])
    setMatches([])
    setError('')

    if (dialog.current) dialog.current.scrollTop = 0
  }

  async function findLocation(mode: 'manual' | 'device' | 'map') {
    if (busy) return

    const controller = new AbortController()
    const { signal } = controller
    lookup.current = controller

    setTypedStreet(mode === 'manual' && /\b\d{6}\b/.test(address) ? address.trim() : '')
    setBusy(true)
    setMatches([])
    setError('')

    try {
      if (mode === 'map') {
        const start = await getLocation(token, signal)

        if (!signal.aborted) {
          selectMatch({ ...start, address: address.trim() }, true)
        }

        return
      }

      const coords = mode === 'device' ? await currentLocation() : null

      if (signal.aborted) return

      const results = await resolveLocation(
        token,
        coords
          ? { latitude: coords.latitude, longitude: coords.longitude }
          : { address: address.trim() },
        signal,
      )

      if (signal.aborted) return

      if (results.length === 0) {
        setError('No address found. Choose a point on the map.')
      } else if (results.length === 1 && !results[0].is_estimate) {
        selectMatch(results[0])
      } else {
        setMatches(results)
      }
    } catch (err) {
      if (!signal.aborted) {
        setError(err instanceof Error ? err.message : 'Location lookup failed.')
      }
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }

  useEffect(() => {
    if (!location || !canvas.current) return

    const start: Point = [location.latitude, location.longitude]
    const zoom = manualPin ? 14 : 18
    const map = L.map(canvas.current).setView(start, zoom)

    const frame = requestAnimationFrame(() => {
      map.invalidateSize()
      map.setView(start, zoom, { animate: false })
    })

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map)

    const marker = L.circleMarker(start, {
      radius: 9,
      color: 'white',
      fillColor: '#b83b15',
      fillOpacity: 1,
    })

    if (!manualPin) marker.addTo(map)

    map.on('click', event => {
      const point: Point = [event.latlng.lat, event.latlng.lng]
      marker.setLatLng(point).addTo(map)
      setPin(point)
    })

    return () => {
      cancelAnimationFrame(frame)
      map.remove()
    }
  }, [location, manualPin])

  function reset() {
    lookup.current?.abort()
    setBusy(false)
    setError('')
    setMatches([])
    setManualPin(false)
    setLocation(null)
    setPin(null)
  }

  async function saveAddress(fullAddress: string, selectedPin?: Point) {
    setSaving(true)
    setError('')
    try {
      const point = selectedPin
        ? await saveLocation(token, selectedPin, fullAddress)
        : await saveWrittenAddress(token, fullAddress)
      setCurrent(point)
      onAddressChange(false)
      setSaved(true)
      dialog.current?.close()
      onRefresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save your address.')
    } finally {
      setSaving(false)
    }
  }

  async function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()

    if (!pin || saving) return

    const fields = new FormData(event.currentTarget)

    if (!String(fields.get('street')).trim()) {
      setError('Enter your street address.')
      return
    }

    const fullAddress = ['flat', 'building', 'floor', 'street', 'landmark']
      .map(name => String(fields.get(name) ?? '').trim())
      .filter(Boolean)
      .join(', ')

    await saveAddress(fullAddress, pin)
  }

  return (
    <div className="delivery-pin">
      <button ref={trigger} type="button" className="location-trigger" aria-label="Delivery address"
        onClick={() => dialog.current?.showModal()}>
        <MapPin size={19} />
        <span>
          <strong>{current?.city ?? 'Delivery address'}</strong>
          <small>{current?.address || 'Add delivery address'}</small>
        </span>
        <ChevronDown size={15} />
      </button>

      <dialog
        ref={dialog}
        aria-label="Delivery address"
        onClose={reset}
        onCancel={event => {
          if (saving) event.preventDefault()
        }}
      >
        <div className="dialog-heading">
          <h2>{location ? 'Delivery details' : 'Delivery address'}</h2>
          <button type="button" aria-label="Close" disabled={saving}
            onClick={() => dialog.current?.close()}>
            <X size={20} />
          </button>
        </div>

        {!location ? (
          <form
            onSubmit={event => {
              event.preventDefault()
              void findLocation('manual')
            }}
          >
            {current && (
              <p className="current-address">
                <strong>{current.city}</strong>
                {current.address ? <span>{current.address}</span> :
                  <span>Enter and save your delivery address before placing an order.</span>}
                {current.is_estimate && <span>Set a pin for a more accurate delivery estimate.</span>}
              </p>
            )}
            {saved && <p role="status">Address saved. Ask Genie for a new preview.</p>}
            <button type="button" className="secondary" disabled={busy || saving}
              onClick={() => { dialog.current?.close(); onSavedAddresses() }}>
              Choose a saved address
            </button>
            <label htmlFor="manual-address">Full delivery address</label>

            <textarea
              rows={2}
              id="manual-address"
              placeholder="Flat, building, street, locality and PIN code"
              value={address}
              onChange={event => {
                setAddress(event.target.value)
                setMatches([])
                setError('')
              }}
              required
              minLength={3}
              maxLength={500}
              disabled={busy || saving}
            />

            <button type="button" className="primary"
              disabled={busy || saving || address.trim().length < 3}
              onClick={() => void saveAddress(address.trim())}>
              {saving ? 'Saving…' : 'Save address'}
            </button>
            <button className="secondary" type="submit" disabled={busy || saving || address.trim().length < 3}>
              <Search size={17} />
              Find address
            </button>

            <button
              type="button"
              disabled={busy || saving}
              onClick={() => findLocation('device')}
            >
              <LocateFixed size={18} /> Use current location
            </button>

            {busy && <p role="status">Finding your location…</p>}

            {error && <p role="alert">{error}</p>}

            {!busy && !saving && address.trim().length >= 3 && (
              <button type="button" onClick={() => findLocation('map')}>
                <MapPin size={18} />
                Choose point on map
              </button>
            )}

            {matches.length > 0 && (
              <strong>{matches[0].is_estimate ? 'Check these suggested locations' : 'Choose your address'}</strong>
            )}

            {matches.map((match, index) => (
              <button
                key={index}
                type="button"
                onClick={() => selectMatch(match)}
              >
                <MapPin size={17} />{match.address}
              </button>
            ))}
          </form>
        ) : (
          <form onSubmit={save}>
            {(typedStreet || location.is_estimate) && !manualPin && (
              <p>Map result: {location.address}. Check the pin before saving.</p>
            )}

            <label>
              Street address
              <textarea
                rows={2}
                name="street"
                defaultValue={typedStreet || location.address || ''}
                required
                maxLength={250}
              />
            </label>

            <div className="form-pair">
              <label>
                Flat or house number
                <input name="flat" required maxLength={40} pattern=".*\S.*" />
              </label>
              <label>
                Building or society
                <input name="building" maxLength={80} />
              </label>
            </div>

            <div className="form-pair">
              <label>
                Floor
                <input name="floor" maxLength={20} />
              </label>
              <label>
                Landmark
                <input name="landmark" maxLength={80} />
              </label>
            </div>

            <p>
              {pin
                ? 'Check the pin and tap the map to adjust it.'
                : `Zoom in and tap your delivery point in ${location.city} to enable Save address.`}
            </p>

            <div className="pin-map" ref={canvas} />

            <button className="primary" type="submit" disabled={!pin || saving}>
              {saving ? 'Saving…' : 'Save address'}
            </button>

            <button type="button" disabled={saving} onClick={reset}>
              <ArrowLeft size={17} /> Back
            </button>
          </form>
        )}

        {location && error && <p role="alert">{error}</p>}
      </dialog>
    </div>
  )
}
