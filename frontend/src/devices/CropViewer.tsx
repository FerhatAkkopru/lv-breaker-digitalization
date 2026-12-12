import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import { addIcons } from '@siemens/ix-icons'
import { iconArrowLeft, iconClose } from '@siemens/ix-icons/icons'
import { IxButton, IxIcon } from '@siemens/ix-react'
import AuthImage from '../common/AuthImage'

addIcons({ iconArrowLeft, iconClose })

interface Props {
  src: string
  /** What was read there, shown above the crop to compare with it. */
  value: string
  photoNumber: number | undefined
  onClose: () => void
  /** Opens the whole photo the crop was cut from. */
  onWholePhoto?: () => void
}

/** A crop scaled up over the whole screen, so a 0 and an O can be told apart. Escape or a tap outside closes. */
export default function CropViewer({ src, value, photoNumber, onClose, onWholePhoto }: Props) {
  useEffect(() => {
    const key = (event: KeyboardEvent) => event.key === 'Escape' && onClose()
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [onClose])

  return createPortal(
    <div className="viewer" role="dialog" aria-modal="true" aria-label={`Crop of ${value}`}>
      <div className="viewer__bar">
        <button type="button" className="viewer__button" aria-label="Back to the field" onClick={onClose}>
          <IxIcon name={iconArrowLeft} size="24" />
        </button>
        <span className="mono viewer__value">{value}</span>
        {photoNumber !== undefined && <span className="viewer__muted">photo {photoNumber}</span>}
        <span className="viewer__spacer" />
        {onWholePhoto && (
          <IxButton variant="subtle-primary" onClick={onWholePhoto}>
            Whole photo
          </IxButton>
        )}
        <button type="button" className="viewer__button" aria-label="Close" title="Close (Esc)" onClick={onClose}>
          <IxIcon name={iconClose} size="24" />
        </button>
      </div>
      <div className="viewer__stage" onClick={(event) => event.target === event.currentTarget && onClose()}>
        <AuthImage src={src} alt={`Crop of ${value}`} className="viewer__crop" />
      </div>
    </div>,
    document.body,
  )
}
