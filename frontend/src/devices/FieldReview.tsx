import { useRef, useState, type FormEvent } from 'react'
import { iconUndo } from '@siemens/ix-icons/icons'
import { IxButton, IxInput, IxMessageBar } from '@siemens/ix-react'
import { ApiError, type Field, type Photo, type Reading } from '../api/client'
import CropViewer from './CropViewer'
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
  /** Takes the person's decision back; the readings decide the field again. */
  onUndo: () => void
  /** The person does not keep the refused value: forget the refusal and let them choose again. */
  onDismiss: () => void
  /** Opens a photo of the device large, by its index on the page. */
  onOpenPhoto: (index: number) => void
}

/** Why a field waits for a person, in words; the rule itself lives in the backend. */
function reviewReason(field: Field): string | null {
  if (field.status !== 'needs_review') return null
  if (field.has_conflict) return 'The readings disagree. Compare the crops and pick the right one.'
  if (field.readings.length === 0 && field.value)
    return 'The photo this value was read from was removed. Check it on the label, then save it again.'
  if (field.readings.length === 0) return 'Nothing was read for this field. Type the value from the label.'
  return 'The reading is not certain enough on its own. Check it against the crop.'
}

const STATUS_TEXT = { confirmed: 'Confirmed', ready: 'Read reliably', needs_review: 'Needs review' } as const
const STATUS_TONE = { confirmed: 'success', ready: 'information', needs_review: 'warning' } as const

/**
 * Everything a person needs to decide one field: the current value, every reading with its crop, and the
 * ways to decide: take a reading, correct it, type a value, or say an optional field is not on the label.
 * The format check is the backend's: when it refuses a value, the panel asks whether to keep it anyway.
 */
export default function FieldReview({
  field,
  photos,
  editable,
  busy,
  error,
  onDecide,
  onUndo,
  onDismiss,
  onOpenPhoto,
}: Props) {
  const groups = groupReadings(field)
  const numbers = new Map(photos.map((photo, index) => [photo.id, index + 1]))
  const photoNumber = (photoId: string | null | undefined) => (photoId ? numbers.get(photoId) : undefined)
  const reason = reviewReason(field)
  const confirmed = field.status === 'confirmed'

  // left without readings, e.g. its photo was removed: the last value is offered to check and save again
  const [draft, setDraft] = useState(groups.length === 0 && !confirmed ? (field.value ?? '') : '')
  const [typing, setTyping] = useState(groups.length === 0)
  const [lastTried, setLastTried] = useState<string | null>(null)
  const [zoomed, setZoomed] = useState<Reading | null>(null)
  const input = useRef<HTMLIxInputElement>(null)

  const formatRefused = error instanceof ApiError && error.code === 'invalid_format' && lastTried !== null

  function decide(value: string | null, acceptInvalidFormat = false) {
    setLastTried(value)
    onDecide({ value, acceptInvalidFormat })
  }

  function edit(value: string) {
    setDraft(value)
    setTyping(true)
    // the input appears on this render; focus it on the next
    setTimeout(() => void input.current?.focusInput(), 0)
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const value = draft.trim()
    if (value) decide(value)
  }

  return (
    <section className="field-review" aria-labelledby={`review-${field.name}`}>
      <header className="field-review__header">
        <h2 id={`review-${field.name}`} className="field-review__title">
          {field.label}
        </h2>
        <span className={`status-text tone-${STATUS_TONE[field.status]}`}>
          {STATUS_TEXT[field.status]}
          {confirmed && field.confirmed_by ? ` by ${field.confirmed_by}` : ''}
        </span>
        {!field.required && <span className="tag">optional</span>}
        {/* a typed value or "not on the label" has no reading card to take it back on */}
        {editable && confirmed && !groups.some((group) => group.value === field.value) && (
          <IxButton variant="subtle-tertiary" icon={iconUndo} disabled={busy} onClick={onUndo}>
            Undo
          </IxButton>
        )}
      </header>

      <div className="field-review__value">
        <span className="mono field-review__current">
          {field.value ?? (confirmed ? 'Not on the label' : <span className="muted">not read yet</span>)}
        </span>
        {field.value && !field.valid_format && (
          <span className="tag tag--warning">
            {field.format_override ? 'unexpected format, kept on purpose' : 'unexpected format'}
          </span>
        )}
      </div>

      {reason && (
        <p className="field-review__reason">{reason}</p>
      )}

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

      {groups.length > 0 && (
        <div className="reading-cards">
          {groups.map((group) => (
            <ReadingCard
              key={group.key}
              group={group}
              photoNumber={photoNumber}
              onZoom={setZoomed}
              actions={
                editable
                  ? {
                      onUse: () => decide(group.value),
                      onEdit: () => edit(group.value),
                      onUndo,
                      busy,
                      chosen: confirmed && group.value === field.value,
                      suggested: !confirmed && group.isCurrent,
                    }
                  : undefined
              }
            />
          ))}
        </div>
      )}

      {editable && (
        <div className="field-review__other">
          {typing ? (
            <form className="field-review__entry" onSubmit={submit}>
              <IxInput
                ref={input}
                label={groups.length > 0 ? 'Another value' : 'Value from the label'}
                value={draft}
                onValueChange={(event) => setDraft(event.detail)}
              />
              <IxButton type="submit" disabled={busy || !draft.trim()}>
                Save
              </IxButton>
            </form>
          ) : (
            <IxButton variant="subtle-primary" onClick={() => edit('')}>
              Type another value
            </IxButton>
          )}
          {!field.required && (
            <IxButton
              variant="subtle-secondary"
              disabled={busy || (confirmed && field.value === null)}
              onClick={() => decide(null)}
            >
              Not on the label
            </IxButton>
          )}
        </div>
      )}
      {zoomed?.crop_url && (
        <CropViewer
          src={zoomed.crop_url}
          value={zoomed.value}
          photoNumber={photoNumber(zoomed.photo_id)}
          onClose={() => setZoomed(null)}
          onWholePhoto={
            zoomed.photo_id && numbers.has(zoomed.photo_id)
              ? () => {
                  setZoomed(null)
                  onOpenPhoto(numbers.get(zoomed.photo_id!)! - 1)
                }
              : undefined
          }
        />
      )}
    </section>
  )
}
