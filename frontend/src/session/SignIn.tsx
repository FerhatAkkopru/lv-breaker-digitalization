import { useState, type FormEvent } from 'react'
import { IxButton, IxInput, IxMessageBar } from '@siemens/ix-react'
import { ApiError } from '../api/client'
import ThemeToggle from '../common/ThemeToggle'
import { useSession } from './session'

export default function SignIn() {
  const { signIn } = useSession()
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!name.trim()) return
    setBusy(true)
    setError(null)
    try {
      await signIn(name)
    } catch (reason) {
      setError(
        reason instanceof ApiError && reason.status === 401
          ? 'This name is not on the demo user list.'
          : reason instanceof Error
            ? reason.message
            : 'Sign-in failed.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="sign-in">
      <div className="sign-in__theme">
        <ThemeToggle />
      </div>
      <form className="sign-in__card" onSubmit={submit}>
        <div className="brand">
          <span className="brand__mark" aria-hidden="true">
            LV
          </span>
          <span>
            <span className="brand__name">Breaker Digitalization</span>
            <span className="brand__line muted small">Label photos → checked data → report</span>
          </span>
        </div>
        <p className="muted small">Demo sign-in: every change is recorded under this name.</p>
        <IxInput
          label="Name"
          value={name}
          placeholder="e.g. ali"
          required
          onValueChange={(event) => setName(event.detail)}
        />
        {error && <IxMessageBar type="danger">{error}</IxMessageBar>}
        <IxButton type="submit" disabled={busy || !name.trim()}>
          Sign in
        </IxButton>
      </form>
    </main>
  )
}
