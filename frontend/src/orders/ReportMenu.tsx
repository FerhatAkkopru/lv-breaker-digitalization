import { useState } from 'react'
import { addIcons } from '@siemens/ix-icons'
import { iconDocument, iconDownload, iconPdfDocument } from '@siemens/ix-icons/icons'
import { IxDropdownButton, IxDropdownHeader, IxDropdownItem } from '@siemens/ix-react'
import type { Order, ReportFormat } from '../api/client'
import { saveFile } from '../common/saveFile'
import { useSession } from '../session/session'

addIcons({ iconDocument, iconDownload, iconPdfDocument })

interface Props {
  order: Order
  onError: (error: unknown) => void
}

/**
 * Downloads the customer's list (PL) of the order as PDF or Excel. While the order is not ready the menu
 * says so: the file is then a draft, marked on every page, with only approved values in it.
 */
export default function ReportMenu({ order, onError }: Props) {
  const { api } = useSession()
  const [busy, setBusy] = useState(false)
  const open = order.incomplete_panels.length

  async function download(format: ReportFormat) {
    if (!api) return
    setBusy(true)
    onError(null)
    try {
      const file = await api.downloadReport(order.order_no, format)
      saveFile(file.blob, file.fileName)
    } catch (error) {
      onError(error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <IxDropdownButton
      label={busy ? 'Preparing…' : 'Report'}
      icon={iconDownload}
      variant="secondary"
      disabled={busy || order.panels.length === 0}
      title={order.panels.length === 0 ? 'Add the panels first' : undefined}
    >
      {!order.is_ready_for_report && (
        <IxDropdownHeader label={`Draft: ${open} ${open === 1 ? 'panel' : 'panels'} still open`} />
      )}
      <IxDropdownItem icon={iconPdfDocument} label="PDF" onClick={() => void download('pdf')} />
      <IxDropdownItem icon={iconDocument} label="Excel (.xlsx)" onClick={() => void download('xlsx')} />
    </IxDropdownButton>
  )
}
