import { useEffect, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { requestJson } from './api'
import { DishGallery, type Match } from './DishGallery'
import './MealGuide.css'

const scenes = {
  Breakfast: {
    title: 'Good morning.',
    line: 'Start the day with something warm, crisp or straight off the tawa.',
    photo: '/breakfast.webp',
  },
  Lunch: {
    title: 'Time for lunch.',
    line: 'Take a break for a fragrant bowl of rice or a hearty thali.',
    photo: '/biryani.webp',
  },
  'Evening snacks': {
    title: 'Chai break?',
    line: 'A little crunch, a squeeze of lime and something to share.',
    photo: '/snacks.webp',
  },
  Dinner: {
    title: 'Good evening.',
    line: 'Settle in with a comforting curry or a favourite from your neighbourhood.',
    photo: '/dinner.webp',
  },
  'Late night': {
    title: 'Still awake?',
    line: 'A late bite or a sweet finish to the day? See what’s open nearby.',
    photo: '/night.webp',
  },
}

type Picks = {
  meal: keyof typeof scenes
  refresh_in_seconds: number
  matches: Match[]
}

type Props = {
  token: string
  revision: number
  compact: boolean
  choose: (text: string) => void
}

export default function MealGuide({ token, revision, compact, choose }: Props) {
  const [picks, setPicks] = useState<Picks | null>(null)
  const [unavailable, setUnavailable] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    let pending = false

    async function refresh() {
      if (pending) return
      pending = true
      window.clearTimeout(timer)
      try {
        const data = await requestJson<Picks>('/api/suggestions', {
          signal: controller.signal,
          cache: 'no-store',
          headers: { Authorization: `Bearer ${token}` },
        })
        if (controller.signal.aborted) return
        setPicks(data)
        setUnavailable(false)
        timer = window.setTimeout(refresh, Math.max(1000, data.refresh_in_seconds * 1000))
      } catch {
        if (controller.signal.aborted) return
        setUnavailable(true)
        timer = window.setTimeout(refresh, 30000)
      } finally {
        pending = false
      }
    }

    function onVisible() {
      if (document.visibilityState === 'visible') void refresh()
    }
    document.addEventListener('visibilitychange', onVisible)
    void refresh()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [token, revision])

  const scene = picks && scenes[picks.meal]
  const recommendations = picks && !unavailable && (
    <section className="meal-picks">
      <h2>{picks.meal} near you</h2>
      {picks.matches.length ? (
        <DishGallery key={picks.meal} matches={picks.matches} choose={choose} />
      ) : (
        <p>No matches for your preferences and budget right now. Ask Genie for other options.</p>
      )}
    </section>
  )

  if (compact) {
    if (!scene || unavailable) return null
    return (
      <details className="meal-compact">
        <summary>
          <img src={scene.photo} alt="" />
          <span>{scene.title} <strong>{picks.meal} near you</strong></span>
          <ChevronDown size={17} />
        </summary>
        {recommendations}
      </details>
    )
  }

  return (
    <>
      <div className="welcome-banner" aria-live="polite">
        {scene && <img src={scene.photo} alt="" />}
        <h1>{scene?.title ?? 'What are you craving?'}</h1>
        <p>{scene?.line ?? 'Tell Genie what you like, your budget and when you need it.'}</p>
      </div>
      {unavailable ? <p role="status">Refreshing meal suggestions…</p> : recommendations}
    </>
  )
}
