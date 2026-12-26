import { lazy, Suspense, useEffect, useState, type SubmitEvent } from 'react'
import { login, profileFields, signup, restoreSession, logout, accountRequest } from './api'
import { ArrowRight, Eye, EyeOff, Utensils } from 'lucide-react'
import ForgotPassword from './ForgotPassword'
import Welcome from './Welcome'
import SignupFields from './SignupFields'
const Chat = lazy(() => import('./Chat'))

type Session = {
  token: string
  remember: boolean
  code?: string
}

export default function App() {
  const [restoring, setRestoring] = useState(true)
  const [recovering, setRecovering] = useState(false)
  const [message, setMessage] = useState('')
  const [session, setSession] = useState<Session | null>(null)
  const group = new URLSearchParams(window.location.search).get('group')
  const [welcome, setWelcome] = useState(!group)
  const [dish, setDish] = useState('')
  const [creating, setCreating] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    restoreSession(controller.signal).then(token => {
      if (token && !controller.signal.aborted) setSession({ token, remember: true })
    }).catch(() => {
      if (!controller.signal.aborted) setError('Could not restore your session. Please sign in.')
    }).finally(() => {
      if (!controller.signal.aborted) setRestoring(false)
    })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!session?.remember) return
    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      try {
        const token = await restoreSession(controller.signal)
        if (!controller.signal.aborted) setSession(token ? { ...session, token } : null)
      } catch {
        if (!controller.signal.aborted) setError('Could not refresh the session. Please sign in again.')
      }
    }, 55 * 60 * 1000)
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [session])

  async function signOut() {
    try {
      await logout()
      setSession(null)
      setDish('')
      setCreating(false)
      setWelcome(!group)
      setError('')
      setMessage('')
    } catch {
      setError('Sign-out failed. Check the connection and try again.')
    }
  }

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return

    const fields = new FormData(event.currentTarget)
    const email = String(fields.get('email')).trim()
    const password = String(fields.get('password'))
    setBusy(true)
    setError('')

    let created = false
    try {
      if (creating) {
        await signup(email, password, profileFields(fields))
        created = true
        setCreating(false)
      }

      const remember = fields.has('remember')
      const token = await login(email, password, remember)
      let code: string | undefined
      if (created) {
        const recovery = await accountRequest<{ code: string }>(token, 'auth/recovery/code', {
          method: 'POST', body: JSON.stringify({ current_password: password }),
        }).catch(() => null)
        code = recovery?.code
      }
      setSession({ token, remember, code })
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Please try again.'
      setError(created ? 'Account created. Please sign in.' : message)
    } finally {
      setBusy(false)
    }
  }

  if (restoring) return <p className="loading-chat" role="status">Opening Genie…</p>

  if (welcome && !session) {
    return <Welcome open={(signup, choice) => {
      setCreating(signup)
      setDish(choice ?? '')
      setWelcome(false)
    }} />
  }

  if (session) {
    return (
      <Suspense fallback={<p className="loading-chat" role="status">Opening Genie…</p>}>
        {error && <p role="alert" className="session-error">{error}</p>}
        <Chat token={session.token} group={group} initialDish={dish} onSignOut={signOut} />
        {session.code && (
          <dialog ref={element => { if (element && !element.open) element.showModal() }}
            className="profile-dialog code-dialog" onClose={() => setSession({ ...session, code: undefined })}>
            <h2>Save your recovery code</h2>
            <p>Keep this code somewhere private. You can use it once to reset your password.</p>
            <code>{session.code}</code>
            <button className="primary" onClick={event => event.currentTarget.closest('dialog')?.close()}>
              Continue to Genie
            </button>
          </dialog>
        )}
      </Suspense>
    )
  }

  return (
    <main className={creating ? 'auth registering' : 'auth'}>
      <div className="auth-photo">
        <div className="brand"><span><Utensils size={21} /></span>Twiggy Genie</div>
        <h1>Good food,<br />just a chat away.</h1>
      </div>

      <div className="auth-body">
        {recovering ? <ForgotPassword back={notice => {
          setRecovering(false)
          setMessage(notice ?? '')
        }} /> : <form key={creating ? 'signup' : 'login'} onSubmit={handleSubmit}>
          {!group && <button className="auth-back" type="button" disabled={busy}
            onClick={() => { setWelcome(true); setShowPassword(false); setError('') }}>
            ← Home
          </button>}
          <h2>{creating ? 'Create your account' : 'Welcome back'}</h2>
          <p>{group ? 'Sign in or create an account to join the shared cart.' : dish
            ? `Sign in to find ${dish} near you.` : creating ? 'Set your delivery preferences to get started.' : 'Sign in to order with Genie.'}</p>

          <label htmlFor="email">Email</label>
          <input id="email" name="email" type="email" autoComplete="username"
            placeholder="you@example.com" required />

          <label htmlFor="password">Password</label>
          <div className="password-field">
            <input
              id="password"
              name="password"
              type={showPassword ? 'text' : 'password'}
              required
              minLength={creating ? 8 : undefined}
              maxLength={128}
              placeholder={creating ? 'At least 8 characters' : 'Enter your password'}
              autoComplete={creating ? 'new-password' : 'current-password'}
            />
            <button type="button" aria-label={showPassword ? 'Hide password' : 'Show password'}
              onClick={() => setShowPassword(previous => !previous)}>
              {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
            </button>
          </div>

          {creating && <SignupFields />}
          <div className="login-options">
            <label><input type="checkbox" name="remember" />Keep me signed in</label>
            {!creating && <button type="button" disabled={busy} onClick={() => {
              setError('')
              setMessage('')
              setRecovering(true)
            }}>Forgot password?</button>}
          </div>
          {message && <p role="status">{message}</p>}
          {error && <p role="alert">{error}</p>}

          <button className="primary" type="submit" disabled={busy}>
            {busy ? 'Please wait…' : creating ? 'Create account' : 'Sign in'}
            <ArrowRight size={18} />
          </button>

          <div className="switch-row">
            {creating ? 'Already have an account?' : 'New to Twiggy Genie?'}
            <button type="button" className="switch" disabled={busy}
              onClick={() => {
                setCreating(!creating)
                setShowPassword(false)
                setError('')
              }}>
              {creating ? 'Sign in' : 'Create account'}
            </button>
          </div>
        </form>}
      </div>
    </main>
  )
}
