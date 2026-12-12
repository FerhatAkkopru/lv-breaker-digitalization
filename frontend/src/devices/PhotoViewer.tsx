import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import { addIcons } from '@siemens/ix-icons'
import { iconArrowLeft, iconChevronLeft, iconChevronRight, iconClose } from '@siemens/ix-icons/icons'
import { IxButton, IxIcon, IxPill, IxSpinner } from '@siemens/ix-react'
import type { Photo } from '../api/client'
import AuthImage from '../common/AuthImage'

addIcons({ iconArrowLeft, iconChevronLeft, iconChevronRight, iconClose })

interface Props {
  photos: Photo[]
  index: number
  busy: boolean
  /** False on an approved device: photos can be looked at, not retried. */
  editable: boolean
  onIndex: (index: number) => void
  onClose: () => void
  onRetry: (photoId: string) => void
}

/** One photo over the whole screen; the arrows (or arrow keys) go through the others, Escape closes. */
export default function PhotoViewer({ photos, index, busy, editable, onIndex, onClose, onRetry }: Props) {
  const photo = photos[index]
  const last = photos.length - 1

  useEffect(() => {
    function key(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose()
      if (event.key === 'ArrowLeft' && index > 0) onIndex(index - 1)
      if (event.key === 'ArrowRight' && index < last) onIndex(index + 1)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [index, last, onClose, onIndex])

  if (!photo) return null


  // Rendered on <body>, above the application header, so the photo really gets the whole screen.
  return createPortal(
    <div className="viewer" role="dialog" aria-modal="true" aria-label={`Photo ${index + 1} of ${photos.length}`}>
      <div className="viewer__bar">
        <button type="button" className="viewer__button" aria-label="Back to the device" onClick={onClose}>
          <IxIcon name={iconArrowLeft} size="24" />
        </button>
        <span>
          Photo {index + 1} of {photos.length}
        </span>
        {photo.status === 'pending' && (
          <span className="viewer__status">
            <IxSpinner size="xs" /> Being read
          </span>
        )}
        {photo.status === 'read' && <IxPill variant="success">Read</IxPill>}
        {photo.status === 'failed' && (
          <>
            <IxPill variant="danger">Could not read</IxPill>
            {photo.error && <span className="viewer__error">{photo.error}</span>}
            {editable && (
              <IxButton variant="subtle-primary" disabled={busy} onClick={() => onRetry(photo.id)}>
                Try again
              </IxButton>
            )}
          </>
        )}
        <span className="viewer__spacer" />
        <button type="button" className="viewer__button" aria-label="Close" title="Close (Esc)" onClick={onClose}>
          <IxIcon name={iconClose} size="24" />
        </button>
      </div>
      <div className="viewer__stage" onClick={(event) => event.target === event.currentTarget && onClose()}>
        <button
          type="button"
          className="viewer__button viewer__nav"
          aria-label="Previous photo"
          disabled={index === 0}
          onClick={() => onIndex(index - 1)}
        >
          <IxIcon name={iconChevronLeft} size="32" />
        </button>
        <AuthImage key={photo.id} src={photo.url} alt={`Photo ${index + 1}`} className="viewer__image" />
        <button
          type="button"
          className="viewer__button viewer__nav"
          aria-label="Next photo"
          disabled={index === last}
          onClick={() => onIndex(index + 1)}
        >
          <IxIcon name={iconChevronRight} size="32" />
        </button>
      </div>
    </div>,
    document.body,
  )
}
