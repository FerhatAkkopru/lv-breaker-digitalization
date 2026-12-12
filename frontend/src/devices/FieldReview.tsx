import { useRef, useState, type FormEvent } from 'react'
import { IxButton, IxEmptyState, IxInput, IxMessageBar } from '@siemens/ix-react'
import { ApiError, type Field, type Photo } from '../api/client'
import FieldStatus from './FieldStatus'
import ReadingCard from './ReadingCard'
import { groupReadings } from './readingGroups'

/** What the person decided: a value, or null for "not on the label". */
export interface Decision {
  value: string | null
  acceptInvalidFormat: boolean
}

interface Props {
  field: Field
  photos: Photo[]
  /** False on an approved device: everything is shown, nothing can be changed. */
  editable: boolean
  busy: boolean
  /** The answer to the last decision on this field, if it failed. */
  error: unknown
  onDecide: (decision: Decision) => void
  /** The person does not keep the refused value: forget the refusal and let them choose again. */
  onDismiss: () => void
}

/** Why a field waits for a person, in words; the rule itself lives in the backend. */
function reviewReason(field: Field): string | null {
  if (field.status !== 'needs_review') return null
  if (field.has_conflict) return 'The readings disagree. Compare them with the crops and pick the right one.'
  if (field.readings.length === 0) return 'Nothing was read for this field. Type the value from the label.'
  return 'The reading is not certain enough on its own. Check it against the crop.'
}

/**
 * Everything a person needs to decide one field: the current value, every reading with its crop,
 * and the ways to decide: take a reading as it is, take it and correct it, type a value, or say the
 * (optional) field is not on the label. The format check is the backend's: when it refuses a value,
 * the screen asks whether to keep it anyway instead of showing an error.
 */
export default function FieldReview({ field, photos, editable, busy, error, onDecide, onDismiss }: Props) {
  const groups = groupReadings(field)
  const numbers = new Map(photos.map((photo, index) => [photo.id, index + 1]))
  const photoNumber = (photoId: string | null | undefined) => (photoId ? numbers.get(photoId) : undefined)
  const reason = reviewReason(field)

  const [draft, setDraft] = useState('')
  const [lastTried, setLastTried] = useState<string | null>(null)
  const input = useRef<HTMLIxInputElement>(null)

  const formatRefused = error instanceof ApiError && error.code === 'invalid_format' && lastTried !== null
  const confirmed = field.status === 'confirmed'

  function decide(value: string | null, acceptInvalidFormat = false) {
    setLastTried(value)
    onDecide({ value, acceptInvalidFormat })
  }

  function edit(value: string) {
    setDraft(value)
    void input.current?.focusInput()
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const value = draft.trim()
    if (value) decide(value)
  }

  return (
    <section className="card field-review" aria-labelledby="field-review-title">
      <header className="field-review__header">
        <h2 id="field-review-title" className="field-review__title">
          {field.label}
        </h2>
        <FieldStatus field={field} />
        {!field.required && <span className="muted">optional</span>}
      </header>

      <div className="field-review__value">
        <span className="muted">Value</span>
        <span className="mono field-review__current">
          {field.value ?? (confirmed ? 'Not on the label' : <span className="muted">not read</span>)}
        </span>
        {field.value && !field.valid_format && (
          <span className="warning-text">
            {field.format_override ? 'Unexpected format, kept on purpose' : 'Unexpected format'}
          </span>
        )}
      </div>

      {reason && <p className="warning-text field-review__reason">{reason}</p>}

      {formatRefused && (
        <IxMessageBar type="warning" persistent>
          <div className="conflict">
            <span>
              “{lastTried}” does not have the format expected for {field.label}. Keep it anyway, e.g. if the label
              really says so?
            </span>
            <div className="conflict__actions">
              <IxButton variant="subtle-primary" disabled={busy} onClick={() => decide(lastTried, true)}>
                Keep it anyway
              </IxButton>
              <IxButton variant="subtle-secondary" disabled={busy} onClick={onDismiss}>
                Cancel
              </IxButton>
            </div>
          </div>
        </IxMessageBar>
      )}

      {groups.length > 0 ? (
        <div className="reading-cards">
          {groups.map((group) => (
            <ReadingCard
              key={group.key}
              group={group}
              photoNumber={photoNumber}
              actions={
                editable
                  ? {
                      onUse: () => decide(group.value),
                      onEdit: () => edit(group.value),
                      busy,
                      chosen: confirmed && group.value === field.value,
                    }
                  : undefined
              }
            />
          ))}
        </div>
      ) : (
        <IxEmptyState header="Nothing was read" description="No photo showed this field." />
      )}

      {editable && (
        <form className="field-review__entry" onSubmit={submit}>
          <IxInput
            ref={input}
            label={groups.length > 0 ? 'Or type the value' : 'Value from the label'}
            value={draft}
            onValueChange={(event) => setDraft(event.detail)}
          />
          <div className="field-review__entry-actions">
            <IxButton type="submit" disabled={busy || !draft.trim()}>
              Save this value
            </IxButton>
            {!field.required && (
              <IxButton
                variant="subtle-primary"
                disabled={busy || (confirmed && field.value === null)}
                onClick={() => decide(null)}
              >
                Not on the label
              </IxButton>
            )}
          </div>
        </form>
      )}
    </section>
  )
}
