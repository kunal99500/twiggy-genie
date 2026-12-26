import { Trash2 } from 'lucide-react'
import DishPhoto from './DishPhoto'
import type { Cart } from './api'

type Props = {
  cart: Cart
  onRemove?: (itemId: string) => void
  disabled?: boolean
  removing?: string | null
  receipt?: boolean
}

export default function OrderSummary({ cart, onRemove, disabled, removing, receipt }: Props) {
  const { pricing } = cart

  return (
    <>
      <ul className="cart-items">
        {cart.items.map(item => (
          <li key={item.item_id}>
            <DishPhoto name={item.dish_name} />
            <div>
              <strong>{item.dish_name}</strong>
              {item.guest_label && <small className="guest-label">Added by {item.guest_label}</small>}
              {receipt && item.restaurant_name && <small>{item.restaurant_name}</small>}
              {receipt && item.selected_spice_level != null && <small>Spice {item.selected_spice_level}/5</small>}
              {receipt && !!item.removed_ingredients?.length && (
                <small>Without {item.removed_ingredients.join(', ')}</small>
              )}
              {receipt && item.special_instructions && <small>{item.special_instructions}</small>}
              <small>{item.quantity} × ₹{item.unit_price}</small>
            </div>
            <strong>₹{item.line_total}</strong>
            {onRemove && (
              <button type="button" className="remove-item"
                aria-label={`Remove ${item.dish_name}${item.guest_label ? ' added by ' + item.guest_label : ''} from cart`}
                title="Remove item" disabled={disabled}
                onClick={() => onRemove(item.item_id)}>
                {removing === item.item_id ? 'Removing…' : <Trash2 size={18} />}
              </button>
            )}
          </li>
        ))}
      </ul>

      <dl className="bill">
        <div><dt>Food subtotal</dt><dd>₹{pricing.food_subtotal}</dd></div>
        <div><dt>Platform fee</dt><dd>₹{pricing.platform_fee}</dd></div>
        <div><dt>GST</dt><dd>₹{pricing.gst}</dd></div>
        <div><dt>Delivery</dt><dd>₹{pricing.delivery_fee}</dd></div>
        <div className="total"><dt>Total</dt><dd>₹{pricing.total}</dd></div>
      </dl>

      {!receipt && cart.above_default_budget && <p>Above your default budget.</p>}
      {!receipt && cart.requires_extra_confirmation && <p>One extra approval is required.</p>}
    </>
  )
}
