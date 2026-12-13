import { useState } from 'react'
import { IxButton, IxMessageBar, IxNumberInput } from '@siemens/ix-react'
import type { LabelValue, PanelLabel } from '../api/client'
import ReadFromLabel from './ReadFromLabel'
import { readNote } from './readNote'

type Props = {
  orderNo: string
  nextPanel: number
  busy: boolean
  onAdd: (number: number, fromLabelPhoto: boolean) => void
  onCancel: () => void
}

/** Adds a panel by its number, typed or read from the panel's label photo. */
export default function AddPanelForm({ orderNo, nextPanel, busy, onAdd, onCancel }: Props) {
  const [number, setNumber] = useState<number | undefined>(undefined)
  const [read, setRead] = useState<LabelValue | null>(null) // the panel number read from a label photo
  const [otherOrder, setOtherOrder] = useState<string | null>(null) // the label is of another order

  const shown = number ?? nextPanel
  const note = readNote(read, String(shown))

  function fill(label: PanelLabel) {
    setRead(label.panel_number ?? null)
    if (label.panel_number) setNumber(Number(label.panel_number.value))
    // only a surely read order number can say the label is of another order; a doubtful one is just noise
    const order = label.order_no
    setOtherOrder(order && order.reliable && order.value !== orderNo ? order.value : null)
  }

  return (
    <form
      className="inline-form"
      onSubmit={(event) => {
        event.preventDefault()
        onAdd(shown, read !== null && read.value === String(shown))
      }}
    >
      <ReadFromLabel onRead={fill} />
      {otherOrder && (
        <IxMessageBar type="warning" persistent className="read-label__other-order">
          This label is of order {otherOrder}, not {orderNo}. Check that it is the right panel.
        </IxMessageBar>
      )}
      <IxNumberInput
        label="Panel number"
        min={1}
        max={9999}
        value={shown}
        {...note}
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
