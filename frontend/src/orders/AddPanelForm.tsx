import { useState } from 'react'
import { IxButton, IxNumberInput } from '@siemens/ix-react'

type Props = {
  nextPanel: number
  busy: boolean
  onAdd: (number: number) => void
  onCancel: () => void
}

/**
 * Adds a panel to the order on screen by its number. A panel label photo is read in the new order form: when
 * its order exists already, that form adds the label's panel to it.
 */
export default function AddPanelForm({ nextPanel, busy, onAdd, onCancel }: Props) {
  const [number, setNumber] = useState<number | undefined>(undefined)
  const shown = number ?? nextPanel

  return (
    <form
      className="inline-form"
      onSubmit={(event) => {
        event.preventDefault()
        onAdd(shown)
      }}
    >
      <IxNumberInput
        label="Panel number"
        min={1}
        max={9999}
        value={shown}
        onValueChange={(event) => setNumber(event.detail ?? undefined)}
      />
      <div className="inline-form__actions">
        <IxButton variant="subtle-primary" type="button" onClick={onCancel}>
          Cancel
        </IxButton>
        <IxButton type="submit" disabled={busy}>
          Add panel
        </IxButton>
      </div>
    </form>
  )
}
