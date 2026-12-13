import { iconPen, iconUndo } from '@siemens/ix-icons/icons'
import { IxButton, IxIconButton } from '@siemens/ix-react'
import type { Reading } from '../api/client'
import AuthImage from '../common/AuthImage'
import type { ReadingGroup } from './readingGroups'

const MAX_CROPS = 3
const SOURCE_NAME = { ocr: 'OCR', llm: 'LLM' } as const

export interface CardActions {
  onUse: () => void
  onEdit: () => void
  /** Takes the person's choice back. */
  onUndo: () => void
  busy: boolean
  /** The person already confirmed exactly this value: its button takes the choice back instead. */
  chosen: boolean
  /** The suggested value: its button is the one primary action of the panel. */
  suggested: boolean
}

interface Props {
  group: ReadingGroup
  /** 1-based number of a photo on this page, to say where a value was read. */
  photoNumber: (photoId: string | null | undefined) => number | undefined
  /** Shows a crop large. */
  onZoom: (reading: Reading) => void
  /** Missing when the field cannot be changed, e.g. on an approved device. */
  actions?: CardActions
}

/** One value that was read, who read it and from which photos, with the regions it was read from. */
export default function ReadingCard({ group, photoNumber, onZoom, actions }: Props) {
  const numbers = [...new Set(group.readings.map((reading) => photoNumber(reading.photo_id)))]
    .filter((number) => number !== undefined)
    .sort((a, b) => a - b)
  // One crop per photo is enough to compare; the LLM looked at the same crop as OCR, so it adds none.
  const crops = group.readings
    .filter((reading) => reading.crop_url)
    .filter((reading, index, all) => all.findIndex((other) => other.photo_id === reading.photo_id) === index)
    .slice(0, MAX_CROPS)
  const count = group.readings.length

  const details = [
    group.sources.map((source) => SOURCE_NAME[source]).join(' + '),
    numbers.length > 0 ? `${numbers.length === 1 ? 'photo' : 'photos'} ${numbers.join(', ')}` : null,
    group.bestConfidence != null ? `${Math.round(group.bestConfidence * 1000) / 10}%` : null,
    count > 1 ? `${count} readings` : null,
    group.corrected ? 'characters corrected' : null,
  ].filter(Boolean)

  return (
    <article className={group.isCurrent ? 'reading-card reading-card--current' : 'reading-card'}>
      <div className="reading-card__top">
        <span className="reading-card__value mono">{group.value}</span>
        {group.isCurrent && <span className="reading-card__current">current</span>}
      </div>
      <div className="reading-card__meta">{details.join(' · ')}</div>

      {crops.length > 0 && (
        <div className="reading-card__crops">
          {crops.map((reading) => (
            <button
              key={reading.photo_id ?? reading.crop_url}
              type="button"
              className="crop"
              title="Show larger"
              onClick={() => onZoom(reading)}
            >
              <AuthImage
                src={reading.crop_url!}
                alt={`Where ${group.value} was read on photo ${photoNumber(reading.photo_id) ?? ''}`}
                className="crop__image"
              />
            </button>
          ))}
        </div>
      )}

      {actions && (
        <div className="reading-card__actions">
          {actions.chosen ? (
            <IxButton variant="secondary" icon={iconUndo} disabled={actions.busy} onClick={actions.onUndo}>
              Undo choice
            </IxButton>
          ) : (
            <IxButton
              variant={actions.suggested ? 'primary' : 'secondary'}
              disabled={actions.busy}
              onClick={actions.onUse}
            >
              Use this value
            </IxButton>
          )}
          <IxIconButton
            icon={iconPen}
            variant="subtle-tertiary"
            disabled={actions.busy}
            aria-label={`Edit ${group.value}`}
            title="Edit this value"
            onClick={actions.onEdit}
          />
        </div>
      )}
    </article>
  )
}
