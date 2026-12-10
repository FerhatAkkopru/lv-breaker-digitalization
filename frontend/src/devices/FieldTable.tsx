import { Link } from 'react-router'
import type { Field } from '../api/client'
import FieldStatus from './FieldStatus'

interface Props {
  fields: Field[]
  selected: string | undefined
  onSelect: (name: string) => void
}

/** The fields of a device; choosing one opens its readings next to the table. */
export default function FieldTable({ fields, selected, onSelect }: Props) {
  return (
    <table className="data-table field-table">
      <thead>
        <tr>
          <th scope="col">Field</th>
          <th scope="col">Value</th>
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {fields.map((field) => (
          <tr
            key={field.name}
            className={field.name === selected ? 'clickable selected' : 'clickable'}
            aria-selected={field.name === selected}
            onClick={() => onSelect(field.name)}
          >
            <td>
              {/* The link keeps the row reachable with the keyboard; the row click is a convenience. */}
              <Link
                to={`?field=${encodeURIComponent(field.name)}`}
                replace
                onClick={(event) => event.stopPropagation()}
              >
                {field.label}
              </Link>
            </td>
            <td className="mono">
              {field.value ?? (
                <span className="muted">{field.status === 'confirmed' ? 'not on the label' : 'not read'}</span>
              )}
              {field.value && !field.valid_format && <span className="warning-text"> · unexpected format</span>}
            </td>
            <td>
              <FieldStatus field={field} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
