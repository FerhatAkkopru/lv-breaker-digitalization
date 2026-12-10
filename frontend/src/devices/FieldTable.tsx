import type { Field } from '../api/client'
import FieldStatus from './FieldStatus'

function bestConfidence(field: Field): string {
  const values = field.readings.map((reading) => reading.confidence).filter((value) => value != null)
  return values.length ? Math.max(...values).toFixed(3) : '—'
}

/** An overview of the fields; reviewing a field gets its own cards in the next step. */
export default function FieldTable({ fields }: { fields: Field[] }) {
  return (
    <table className="data-table">
      <thead>
        <tr>
          <th scope="col">Field</th>
          <th scope="col">Value</th>
          <th scope="col">Status</th>
          <th scope="col" className="number">Best OCR confidence</th>
          <th scope="col" className="number">Readings</th>
        </tr>
      </thead>
      <tbody>
        {fields.map((field) => (
          <tr key={field.name}>
            <td>{field.label}</td>
            <td className="mono">
              {field.value ?? <span className="muted">not read</span>}
              {field.value && !field.valid_format && <span className="warning-text"> · unexpected format</span>}
            </td>
            <td>
              <FieldStatus field={field} />
            </td>
            <td className="number">{bestConfidence(field)}</td>
            <td className="number">{field.readings.length}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
