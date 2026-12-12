import { IxButton, IxMessageBar, IxSpinner } from '@siemens/ix-react'
import type { Device } from '../api/client'

interface Props {
  device: Device
  asking: boolean // a person's "Ask again" is on its way
  onAskAgain: () => void
}

/**
 * Where the LLM's second opinion stands, when there is anything to say: being asked, or not to be had.
 * Nothing is shown when it was had or was never needed; its answers are the LLM cards of the fields.
 */
export default function SecondOpinionBar({ device, asking, onAskAgain }: Props) {
  if (device.status !== 'draft') return null

  if (device.second_opinion_pending || asking) {
    return (
      <IxMessageBar type="information" persistent>
        <div className="conflict">
          <span className="second-opinion__waiting">
            <IxSpinner size="xs" /> Asking the LLM for a second opinion on the uncertain fields…
          </span>
        </div>
      </IxMessageBar>
    )
  }

  if (device.second_opinion_error) {
    return (
      <IxMessageBar type="warning" persistent>
        <div className="conflict">
          <span>
            No second opinion from the LLM: {device.second_opinion_error}. The OCR readings are saved and can be
            reviewed as they are.
          </span>
          <IxButton variant="subtle-primary" onClick={onAskAgain}>
            Ask again
          </IxButton>
        </div>
      </IxMessageBar>
    )
  }

  return null
}
