import { IxButton } from '@siemens/ix-react'

interface Props {
  message: string
  confirmLabel: string
  busy: boolean
  onConfirm: () => void
  onCancel: () => void
}

/** Asks once more before something is removed; the removing button is red and comes last. */
export default function ConfirmRow({ message, confirmLabel, busy, onConfirm, onCancel }: Props) {
  return (
    <div className="confirm-row" role="alert">
      <span>{message}</span>
      <span className="confirm-row__actions">
        <IxButton variant="subtle-secondary" onClick={onCancel}>
          Cancel
        </IxButton>
        <IxButton variant="danger-primary" disabled={busy} onClick={onConfirm}>
          {confirmLabel}
        </IxButton>
      </span>
    </div>
  )
}
