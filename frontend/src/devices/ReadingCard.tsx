import { IxButton, IxPill } from '@siemens/ix-react'
import AuthImage from '../common/AuthImage'
import type { ReadingGroup } from './readingGroups'

const MAX_CROPS = 3

export interface CardActions {
  onUse: () => void
  onEdit: () => void
  busy: boolean
  /** The person already confirmed exactly this value; choosing it again would change nothing. */
  chosen: boolean
}

interface Props {
  group: ReadingGroup
  /** 1-based number of a photo on this page, to say where a value was read. */
  photoNumber: (photoId: string | null | undefined) => number | undefined
  /** Missing when the field cannot be changed, e.g. on an approved device. */
  actions?: CardActions
}

/** One value a reader found, with how sure it was and the regions of the photos it was read from. */
export default function ReadingCard({ group, photoNumber, actions }: Props) {
  const numbers = [...new Set(group.readings.map((reading) => photoNumber(reading.photo_id)))]
    .filter((number) => number !== undefined)
    .sort((a, b) => a - b)
  const crops = group.readings.filter((reading) => reading.crop_url).slice(0, MAX_CROPS)
  const count = group.readings.length

  return (
    <article className={group.isCurrent ? 'reading-card reading-card--current' : 'reading-card'}>
      <header className="reading-card__header">
        <IxPill variant={group.source === 'llm' ? 'information' : 'neutral'}>
          {group.source === 'llm' ? 'LLM' : 'OCR'}
        </IxPill>
        {group.corrected && <IxPill variant="warning">Characters corrected</IxPill>}
        {group.isCurrent && <span className="reading-card__current">Current value</span>}
      </header>

      <div className="reading-card__value mono">{group.value}</div>

      <div className="reading-card__meta muted">
        {count} {count === 1 ? 'reading' : 'readings'}
        {numbers.length > 0 && ` · ${numbers.length === 1 ? 'photo' : 'photos'} ${numbers.join(', ')}`}
        {group.bestConfidence != null && ` · confidence ${group.bestConfidence.toFixed(3)}`}
      </div>

      {crops.length > 0 ? (
        <div className="reading-card__crops">
          {crops.map((reading, index) => (
            <AuthImage
              key={`${reading.photo_id}-${index}`}
              src={reading.crop_url!}
              alt={`Where ${group.value} was read on photo ${photoNumber(reading.photo_id) ?? ''}`}
              className="reading-card__crop"
            />
          ))}
        </div>
      ) : (
        <p className="muted reading-card__no-crop">No region to show for this reading.</p>
      )}

      {actions && (
        <div className="reading-card__actions">
          <IxButton disabled={actions.busy || actions.chosen} onClick={actions.onUse}>
            {actions.chosen ? 'Chosen' : 'Use this value'}
          </IxButton>
          <IxButton variant="subtle-primary" disabled={actions.busy} onClick={actions.onEdit}>
            Edit
          </IxButton>
        </div>
      )}
    </article>
  )
}
