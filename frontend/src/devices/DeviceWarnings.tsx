import { IxMessageBar } from '@siemens/ix-react'
import type { Device } from '../api/client'

/**
 * What the backend noticed about the device as a whole: photos of more than one breaker, or a rated
 * current that does not match the MLFB. They do not block approval; a person reads them and decides.
 */
export default function DeviceWarnings({ device }: { device: Device }) {
  if (device.warnings.length === 0) return null
  return (
    <>
      {device.warnings.map((warning) => (
        <IxMessageBar key={warning.code + warning.message} type="warning" persistent>
          {warning.message}
        </IxMessageBar>
      ))}
    </>
  )
}
