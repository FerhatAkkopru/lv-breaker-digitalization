import type { ReactNode } from 'react'
import { addIcons } from '@siemens/ix-icons'
import { iconChevronRightSmall, iconSuccess, iconSuccessFilled, iconWarningFilled } from '@siemens/ix-icons/icons'
import { IxIcon } from '@siemens/ix-react'
import type { Field } from '../api/client'

addIcons({ iconChevronRightSmall, iconSuccess, iconSuccessFilled, iconWarningFilled })

interface Props {
  fields: Field[]
  selected: string | undefined
  onSelect: (name: string) => void
  /** Shown right under the chosen field, on screens too narrow for a side-by-side review. */
  inlineReview?: ReactNode
}

const STATUS = {
  confirmed: { icon: iconSuccessFilled, text: 'Confirmed', tone: 'success' },
  ready: { icon: iconSuccess, text: 'Read reliably', tone: 'information' },
  needs_review: { icon: iconWarningFilled, text: 'Needs review', tone: 'warning' },
} as const

/** The device's fields as rows that open on a tap; one icon says where each field stands. */
export default function FieldList({ fields, selected, onSelect, inlineReview }: Props) {
  return (
    <ul className="field-list" aria-label="Fields">
      {fields.map((field) => {
        const status = STATUS[field.status]
        const isSelected = field.name === selected
        return (
          <li key={field.name} className="field-list__item">
            <button
              type="button"
              className={isSelected ? 'field-row field-row--selected' : 'field-row'}
              aria-expanded={inlineReview ? isSelected : undefined}
              aria-current={isSelected ? 'true' : undefined}
              onClick={() => onSelect(field.name)}
            >
              <IxIcon name={status.icon} size="16" className={`field-row__icon tone-${status.tone}`} />
              <span className="field-row__text">
                <span className="field-row__label">{field.label}</span>
                <span className="field-row__value mono">
                  {field.value ?? (
                    <span className="muted">{field.status === 'confirmed' ? 'not on the label' : 'not read'}</span>
                  )}
                </span>
              </span>
              <span className={`field-row__status tone-${status.tone}`}>
                {field.status === 'confirmed' ? `${status.text} · ${field.confirmed_by}` : status.text}
              </span>
              <IxIcon name={iconChevronRightSmall} size="16" className="field-row__chevron" />
            </button>
            {isSelected && inlineReview}
          </li>
        )
      })}
    </ul>
  )
}
