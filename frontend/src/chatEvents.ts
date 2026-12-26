import type { Match } from './DishGallery'
import type { Cart } from './api'

export type OrderPreview = {
  cart: Cart
  delivery_address: string | null
  delivery_city: string
  location_is_estimate: boolean
  eta_minutes: number
}

export type ChatEvent =
  | { type: 'conversation'; conversation_id: string }
  | { type: 'token'; text: string }
  | { type: 'tool_call'; name: string; run_id: string }
  | {
      type: 'tool_result'
      name: string
      run_id: string
      status: string
      result: {
        matches?: Match[]
        cart?: Cart
        receipt?: Cart | null
        placed_at?: string | null
        delivery_address?: string | null
        delivery_city?: string
        location_is_estimate?: boolean
        status?: string
        order_id?: string | null
        total?: number
        eta_minutes?: number
        cancel_until?: string | null
      }
    }
  | { type: 'final'; message: string; awaiting_confirmation: boolean; extra_confirmation?: boolean; address_required?: boolean }
  | { type: 'error'; message: string }

export async function* chatEvents(
  token: string,
  message: string,
  conversationId: string | null,
  signal: AbortSignal,
) {
  const response = await fetch('/api/genie/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ message, conversation_id: conversationId }),
    signal,
  })

  if (response.status === 401) {
    throw new Error('Session expired. Sign out and sign in again.')
  }
  if (!response.ok || !response.body) {
    throw new Error('Could not connect to Genie.')
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break

      buffer += value
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() ?? ''

      for (const frame of frames) {
        const lines = frame.split(/\r?\n/)
        const type = lines.find(line => line.startsWith('event:'))?.slice(6).trim()
        const data = lines.find(line => line.startsWith('data:'))?.slice(5).trim()
        if (!type || !data || type === 'usage') continue

        const event: ChatEvent = { ...JSON.parse(data), type }
        if (event.type === 'error') throw new Error(event.message)
        yield event
        if (event.type === 'final') return
      }
    }
    throw new Error('The reply was interrupted. Check your cart before retrying.')
  } finally {
    await reader.cancel()
  }
}
