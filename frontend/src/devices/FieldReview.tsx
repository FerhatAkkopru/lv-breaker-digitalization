import { IxEmptyState } from '@siemens/ix-react'
import type { Field, Photo } from '../api/client'
import FieldStatus from './FieldStatus'
import ReadingCard from './ReadingCard'
import { groupReadings } from './readingGroups'

interface Props {
  field: Field
  photos: Photo[]
}

/** Why a field waits for a person, in words; the rule itself lives in the backend. */
function reviewReason(field: Field): string | null {
  if (field.status !== 'needs_review') return null
  if (field.has_conflict) return 'The readings disagree. Compare them with the crops and pick the right one.'
  if (field.readings.length === 0) return 'Nothing was read for this field.'
  return 'The reading is not certain enough on its own. Check it against the crop.'
}

/** Everything a person needs to decide one field: the current value and every reading with its crop. */
export default function FieldReview({ field, photos }: Props) {
  const groups = groupReadings(field)
  const numbers = new Map(photos.map((photo, index) => [photo.id, index + 1]))
  const photoNumber = (photoId: string | null | undefined) => (photoId ? numbers.get(photoId) : undefined)
  const reason = reviewReason(field)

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
          {field.value ??
            (field.status === 'confirmed' ? 'Not on the label' : <span className="muted">not read</span>)}
        </span>
        {field.value && !field.valid_format && (
          <span className="warning-text">
            {field.format_override ? 'Unexpected format, kept on purpose' : 'Unexpected format'}
          </span>
        )}
      </div>

      {reason && <p className="warning-text field-review__reason">{reason}</p>}

      {groups.length > 0 ? (
        <div className="reading-cards">
          {groups.map((group) => (
            <ReadingCard key={group.key} group={group} photoNumber={photoNumber} />
          ))}
        </div>
      ) : (
        <IxEmptyState header="Nothing was read" description="No photo showed this field. It can be typed in by hand." />
      )}
    </section>
  )
}
