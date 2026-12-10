import { IxButton, IxPill, IxSpinner } from '@siemens/ix-react'
import type { Photo } from '../api/client'
import AuthImage from '../common/AuthImage'

interface Props {
  photo: Photo
  alt: string
  busy: boolean
  onRetry: () => void
}

/** A photo with what the reader did with it: still reading, read, or gave up (with why and a retry). */
export default function PhotoTile({ photo, alt, busy, onRetry }: Props) {
  return (
    <figure className="photo-tile">
      <AuthImage src={photo.url} alt={alt} className="photo-grid__image" />
      <figcaption className="photo-tile__status">
        {photo.status === 'pending' && (
          <span className="photo-tile__reading">
            <IxSpinner size="xs" /> Reading…
          </span>
        )}
        {photo.status === 'read' && <IxPill variant="success">Read</IxPill>}
        {photo.status === 'failed' && (
          <>
            <IxPill variant="danger">Could not read</IxPill>
            {photo.error && <span className="photo-tile__error">{photo.error}</span>}
            <IxButton variant="subtle-primary" disabled={busy} onClick={onRetry}>
              Try again
            </IxButton>
          </>
        )}
      </figcaption>
    </figure>
  )
}
