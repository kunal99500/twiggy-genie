import { ArrowRight, ArrowUpRight, Utensils } from 'lucide-react'
import DishPhoto from './DishPhoto'
import './Welcome.css'

const dishes = ['Masala Dosa', 'Paneer Butter Masala', 'Hyderabadi Chicken Biryani',
  'Pani Puri', 'Gulab Jamun']

export default function Welcome({ open }: { open: (signup: boolean, dish?: string) => void }) {
  return (
    <main className="landing">
      <nav aria-label="Account">
        <div className="brand"><span><Utensils size={21} /></span>Twiggy Genie</div>
        <button type="button" onClick={() => open(false)}>Sign in</button>
        <button className="primary" type="button" onClick={() => open(true)}>Create account</button>
      </nav>
      <section className="landing-hero">
        <div>
          <h1>What’s on<br />your <em>mind?</em></h1>
          <p>Tell Genie what you’re craving in English or Hinglish. Find dishes that fit your budget and share a cart with friends.</p>
          <button type="button" onClick={() => open(true)}>Start ordering <ArrowRight size={19} /></button>
        </div>
      </section>
      <section className="landing-menu">
        <h2>Explore the menu</h2>
        <div>
          {dishes.map(dish => (
            <button key={dish} type="button" onClick={() => open(false, dish)}>
              <DishPhoto name={dish} />
              <span>{dish}<ArrowUpRight size={17} /></span>
            </button>
          ))}
        </div>
      </section>
    </main>
  )
}
