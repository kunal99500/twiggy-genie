import { useEffect, useImperativeHandle, useRef, useState, type Ref, type SubmitEvent } from 'react'
import { ChevronRight, Leaf, MapPin, Package, ShieldCheck, UserRound, X } from 'lucide-react'
import { AddressBook, OrderHistory } from './AccountLists'
import { accountRequest, getSettings, profileFields, saveSettings, type Settings } from './api'
import SignupFields from './SignupFields'
import './ProfileSettings.css'

const pages = [
  { name: 'Overview', icon: UserRound },
  { name: 'Orders', icon: Package },
  { name: 'Addresses', icon: MapPin },
  { name: 'Preferences', icon: Leaf },
  { name: 'Security', icon: ShieldCheck },
] as const

type Page = typeof pages[number]['name']
type Props = {
  ref: Ref<{ showOrders: () => void; showAddresses: () => void }>
  onChoose: (message: string) => void
  onEditAddress: () => void
  token: string
  disabled: boolean
  onSaved: () => void
}

export default function ProfileSettings({ token, disabled, onSaved, onChoose, onEditAddress, ref }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const loading = useRef<AbortController | null>(null)
  const [page, setPage] = useState<Page>('Overview')
  const [code, setCode] = useState('')
  const [settings, setSettings] = useState<Settings | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)

  useEffect(() => () => loading.current?.abort(), [])

  useImperativeHandle(ref, () => ({
    showOrders: () => void open('Orders'),
    showAddresses: () => void open('Addresses'),
  }))

  async function open(initial: Page) {
    setPage(initial)
    setCode('')
    setSaved(false)
    setSettings(null)
    setError('')
    dialog.current?.showModal()
    const controller = new AbortController()
    loading.current = controller
    try {
      const data = await getSettings(token, controller.signal)
      if (!controller.signal.aborted) setSettings(data)
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(err instanceof Error ? err.message : 'Could not load your profile.')
      }
    }
  }

  function navigate(next: Page) {
    setCode('')
    setError('')
    setPage(next)
    dialog.current?.querySelector('.account-body')?.scrollTo(0, 0)
  }

  async function generateCode(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const current = new FormData(event.currentTarget).get('current_password')
    setSaving(true)
    setError('')
    try {
      const result = await accountRequest<{ code: string }>(token, 'auth/recovery/code', {
        method: 'POST', body: JSON.stringify({ current_password: current }),
      })
      setCode(result.code)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not generate a recovery code.')
    } finally {
      setSaving(false)
    }
  }

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!settings || saving) return
    const fields = new FormData(event.currentTarget)
    const email = page === 'Security' ? String(fields.get('email')).trim() : settings.email
    const password = String(fields.get('new_password') ?? '')
    const current = String(fields.get('current_password') ?? '')
    if (password !== String(fields.get('confirm_password') ?? '')) {
      setError('The new passwords do not match.')
      return
    }
    if ((email !== settings.email || password) && !current) {
      setError('Enter your current password to change your email or password.')
      return
    }
    setSaving(true)
    setError('')
    try {
      await saveSettings(token, { email, profile: page === 'Preferences' ? profileFields(fields) : settings.profile }, current, password)
      onSaved()
      dialog.current?.close()
      setSaved(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save your profile.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <button className="profile-trigger" type="button" aria-label="Profile settings"
        onClick={() => open('Overview')} disabled={disabled}>
        <UserRound size={18} /><span>Profile</span>
      </button>
      {saved && <span className="profile-notice" role="status" onAnimationEnd={() => setSaved(false)}>
        Profile saved
      </span>}
      <dialog ref={dialog} className="profile-dialog" aria-labelledby="profile-title"
        onCancel={event => { if (saving) event.preventDefault() }}
        onClose={() => { loading.current?.abort(); setSettings(null); setCode('') }}>
        <div className="profile-heading">
          <h2 id="profile-title">Profile settings</h2>
          <button type="button" aria-label="Close profile" disabled={saving}
            onClick={() => dialog.current?.close()}><X size={20} /></button>
        </div>
        {settings ? (
          <div className="account-layout">
            <nav aria-label="Profile sections">
              {pages.filter(item => settings.email || item.name !== 'Security').map(({ name, icon: Icon }) => (
                <button key={name} type="button" disabled={saving}
                  aria-current={page === name ? 'page' : undefined} onClick={() => navigate(name)}>
                  <Icon size={18} />{name}
                </button>
              ))}
            </nav>
            <div className="account-body">
              {page === 'Overview' && (
                <section>
                  <div className="account-identity">
                    <span>{settings.email?.[0]?.toUpperCase() ?? 'G'}</span>
                    <div><h2>My account</h2><p>{settings.email ?? 'Guest account'}</p></div>
                  </div>
                  <button className="account-card" type="button" onClick={() => navigate('Orders')}>
                    <Package size={21} /><span>Previous orders<small>View receipts and find dishes again</small></span>
                    <ChevronRight size={18} />
                  </button>
                  <button className="account-card" type="button" onClick={() => navigate('Addresses')}>
                    <MapPin size={21} /><span>{settings.profile.city}<small>{settings.profile.address || 'Set your address'}</small></span>
                    <ChevronRight size={18} />
                  </button>
                  <button className="account-card" type="button" onClick={() => navigate('Preferences')}>
                    <Leaf size={21} /><span>Food preferences
                      <small>{settings.profile.diet === 'veg' ? 'Vegetarian' : settings.profile.diet === 'jain' ? 'Jain' :
                        settings.profile.diet === 'eggetarian' ? 'Vegetarian with eggs' : 'Non-vegetarian'}
                      {' · '}₹{settings.profile.budget} budget
                      {settings.profile.allergens.length > 0 && ' · ' + settings.profile.allergens.join(', ').replaceAll('_', ' ')}</small>
                    </span><ChevronRight size={18} />
                  </button>
                  {settings.email && (
                    <button className="account-card" type="button" onClick={() => navigate('Security')}>
                      <ShieldCheck size={21} /><span>Account security<small>Email, password and recovery code</small></span>
                      <ChevronRight size={18} />
                    </button>
                  )}
                </section>
              )}
              {page === 'Orders' && <OrderHistory token={token} choose={text => {
                dialog.current?.close()
                onChoose(text)
              }} />}
              {page === 'Addresses' && <AddressBook token={token} settings={settings}
                onSaved={() => { onSaved(); dialog.current?.close(); setSaved(true) }}
                edit={() => { dialog.current?.close(); onEditAddress() }} />}
              {page === 'Preferences' && (
                <form onSubmit={submit}>
                  <h2>Food preferences</h2>
                  <SignupFields profile={settings.profile} />
                  <p>Changing your city or address resets your delivery pin.</p>
                  {error && <p role="alert">{error}</p>}
                  <button type="submit" className="primary" disabled={saving}>Save changes</button>
                </form>
              )}
              {page === 'Security' && settings.email && (
                <>
                  <form onSubmit={submit}>
                    <h2>Account security</h2>
                    <label htmlFor="profile-email">Email</label>
                    <input type="email" id="profile-email" name="email" required
                      autoComplete="username" defaultValue={settings.email} />
                    <details>
                      <summary>Change password</summary>
                      <label htmlFor="new-password">New password</label>
                      <input id="new-password" name="new_password" type="password"
                        minLength={8} maxLength={128} autoComplete="new-password" />
                      <label htmlFor="confirm-password">Confirm new password</label>
                      <input id="confirm-password" name="confirm_password" type="password"
                        minLength={8} maxLength={128} autoComplete="new-password" />
                    </details>
                    <label htmlFor="current-password">Current password</label>
                    <input id="current-password" name="current_password" type="password" required
                      maxLength={128} autoComplete="current-password" />
                    <button className="primary" type="submit" disabled={saving}>Save changes</button>
                  </form>
                  <form className="account-card" onSubmit={generateCode}>
                    <strong>Recovery code</strong>
                    <p>Save this code somewhere private. Generating a new code replaces the previous one.</p>
                    {code ? <code>{code}</code> : <>
                      <label htmlFor="recovery-password">Confirm your current password</label>
                      <input type="password" id="recovery-password" name="current_password" required
                        autoComplete="current-password" />
                      <button className="secondary" disabled={saving} type="submit">Generate recovery code</button>
                    </>}
                  </form>
                  {error && <p role="alert">{error}</p>}
                </>
              )}
            </div>
          </div>
        ) : error ? <p role="alert">{error}</p> : <p role="status">Loading profile…</p>}
      </dialog>
    </>
  )
}
