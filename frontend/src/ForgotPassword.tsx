import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import { requestJson } from './api'

type Props = { back: (message?: string) => void }

export default function ForgotPassword({ back }: Props) {
  const emailInput = useRef<HTMLInputElement>(null)
  const [emailEnabled, setEmailEnabled] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    requestJson<{ email_enabled: boolean }>('/api/auth/recovery/options', { signal: controller.signal })
      .then(data => setEmailEnabled(data.email_enabled))
      .catch(() => setEmailEnabled(false))
    return () => controller.abort()
  }, [])

  async function sendEmail() {
    const email = emailInput.current
    if (!email?.reportValidity()) return
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const data = await requestJson<{ message: string }>('/api/auth/recovery/email', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email.value }),
      })
      setMessage(`${data.message} Check your inbox and spam folder. The code expires in 15 minutes.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not request a code.')
    } finally {
      setBusy(false)
    }
  }

  async function reset(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    if (fields.get('password') !== fields.get('confirm')) {
      setError('The passwords do not match.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await requestJson('/api/auth/recovery/reset', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: fields.get('email'), code: fields.get('code'), new_password: fields.get('password'),
        }),
      })
      back('Password updated. Sign in with your new password.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not reset your password.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={reset}>
      <button type="button" className="auth-back" onClick={() => back()} disabled={busy}>← Back to sign in</button>
      <h2>Reset password</h2>
      <p>{emailEnabled ? 'Enter your account email and select Email me a code, or use a saved recovery code.' :
        'Enter the recovery code you saved in Profile → Security. Email recovery is unavailable.'}</p>
      <label htmlFor="recovery-email">Email</label>
      <input ref={emailInput} id="recovery-email" type="email" name="email" autoComplete="username" required />
      {emailEnabled && <button type="button" className="secondary" disabled={busy} onClick={sendEmail}>Email me a code</button>}
      {message && <p role="status">{message}</p>}
      <label htmlFor="recovery-code">Recovery code</label>
      <input id="recovery-code" name="code" required autoComplete="one-time-code" autoCapitalize="none" spellCheck={false} />
      <label htmlFor="reset-password">New password</label>
      <input id="reset-password" name="password" type="password" required minLength={8} maxLength={128}
        autoComplete="new-password" />
      <label htmlFor="reset-confirm">Confirm new password</label>
      <input id="reset-confirm" name="confirm" type="password" required minLength={8} maxLength={128}
        autoComplete="new-password" />
      {error && <p role="alert">{error}</p>}
      <button type="submit" disabled={busy} className="primary">Reset password</button>
    </form>
  )
}
