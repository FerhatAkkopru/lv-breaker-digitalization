import { IxPill } from '@siemens/ix-react'
import type { Field } from '../api/client'

export default function FieldStatus({ field }: { field: Field }) {
  switch (field.status) {
    case 'confirmed':
      return <IxPill variant="success">Confirmed by {field.confirmed_by}</IxPill>
    case 'ready':
      return <IxPill variant="information">Read reliably</IxPill>
    default:
      return <IxPill variant="warning">Needs review</IxPill>
  }
}
