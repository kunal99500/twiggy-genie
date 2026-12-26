import { useState } from 'react'
import { ArrowUpRight } from 'lucide-react'
import DishPhoto from './DishPhoto'

export type Match = {
  dish: {
    id: string
    name: string
    veg_type: string
    spice_level: number
    jain_friendly: boolean
    allergens: string[]
    ingredients: string[] | null
  }
  restaurant: { name: string }
  pricing: { total: number }
  eta_minutes: number
}

type Props = { matches: Match[]; choose: (text: string) => void }

export function DishGallery({ matches, choose }: Props) {
  const [expanded, setExpanded] = useState(false)
  return (
    <>
      <div className="dish-gallery">
        {matches.slice(0, expanded ? matches.length : 3).map(({ dish, restaurant, pricing, eta_minutes }) => (
          <button type="button" key={dish.id} onClick={() => choose(
            `Tell me about ${dish.name} from ${restaurant.name} (dish ${dish.id}).`
          )}>
            <DishPhoto name={dish.name} />
            <strong>{dish.name}</strong>
            <small>{restaurant.name}</small>
            <small>{dish.veg_type} · Spice {dish.spice_level}/5{dish.jain_friendly && ' · Jain'}</small>
            {dish.allergens.length > 0 && <small>Contains {dish.allergens.join(', ')}</small>}
            <span>₹{pricing.total} · {eta_minutes} min <ArrowUpRight size={15} /></span>
          </button>
        ))}
      </div>
      {matches.length > 3 && <button type="button" onClick={() => setExpanded(!expanded)}>
        {expanded ? 'Show fewer' : 'Show more dishes'}
      </button>}
    </>
  )
}
