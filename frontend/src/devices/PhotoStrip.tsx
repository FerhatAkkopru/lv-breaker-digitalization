import { useRef, useState, type DragEvent } from 'react'
import { addIcons } from '@siemens/ix-icons'
import { iconError, iconPhotoCameraAdd, iconSuccess, iconTrashcan } from '@siemens/ix-icons/icons'
import { IxButton, IxIcon, IxProgressIndicator, IxSpinner } from '@siemens/ix-react'
import type { Photo } from '../api/client'
import AuthImage from '../common/AuthImage'

addIcons({ iconError, iconPhotoCameraAdd, iconSuccess, iconTrashcan })

const MAX_PHOTOS = 5 // PHOTOS_PER_UPLOAD in the backend, which checks it as well
const ACCEPTED = ['image/jpeg', 'image/png']

interface Props {
  photos: Photo[]
  title: string
  /** False on an approved device: photos can be looked at, not added. */
  canAdd: boolean
  /** null when nothing is being sent; otherwise how much of the upload has reached the server (0..1). */
  progress: number | null
  sending: number
  onUpload: (files: File[]) => void
  onRejected: (message: string) => void
  onOpen: (index: number) => void
  /** Removes a photo with what was read from it; asked once more before it happens. */
  onRemove: (photoId: string) => void
  removing: boolean
}

/**
 * The device's photos as a row of small thumbnails, each with what the reader did with it, and a tile to add
 * more. On a phone the tile offers the camera; on a computer photos can also be dropped on the row.
 * A tap on a thumbnail opens the photo large.
 */
export default function PhotoStrip({
  photos,
  title,
  canAdd,
  progress,
  sending,
  onUpload,
  onRejected,
  onOpen,
  onRemove,
  removing,
}: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [asking, setAsking] = useState<string | null>(null) // the photo the "remove?" question is about
  const askingIndex = photos.findIndex((photo) => photo.id === asking)

  function take(list: FileList | null) {
    const files = [...(list ?? [])]
    if (files.length === 0) return
    if (files.some((file) => !ACCEPTED.includes(file.type))) onRejected('Only JPEG and PNG photos can be uploaded.')
    else if (files.length > MAX_PHOTOS) onRejected(`Upload at most ${MAX_PHOTOS} photos at once.`)
    else onUpload(files)
  }

  function drop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    if (canAdd && progress === null) take(event.dataTransfer.files)
  }

  const percent = progress === null ? 0 : Math.round(progress * 100)

  return (
    <section
      className={dragging ? 'photo-strip photo-strip--dragging' : 'photo-strip'}
      aria-label="Photos"
      onDragOver={(event) => {
        if (!canAdd) return
        event.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={drop}
    >
      <div className="photo-strip__row">
        {/* First, so taking another photo never needs a scroll along the row. */}
        {canAdd && progress === null && (
          <button type="button" className="photo-add" onClick={() => input.current?.click()}>
            <IxIcon name={iconPhotoCameraAdd} size="24" />
            <span>{photos.length === 0 ? 'Add label photos' : 'Add photos'}</span>
          </button>
        )}
        {photos.map((photo, index) => (
          <div
            key={photo.id}
            className={`photo-thumb photo-thumb--${photo.status}${photo.id === asking ? ' photo-thumb--asking' : ''}`}
          >
            <button
              type="button"
              className="photo-thumb__open"
              onClick={() => onOpen(index)}
              aria-label={`Photo ${index + 1} of ${title}: ${photo.status === 'pending' ? 'being read' : photo.status}`}
            >
              <AuthImage src={photo.url} alt="" className="photo-thumb__image" />
            </button>
            <span className="photo-thumb__number">{index + 1}</span>
            <span className="photo-thumb__badge" aria-hidden="true">
              {photo.status === 'pending' && <IxSpinner size="xs" />}
              {photo.status === 'read' && <IxIcon name={iconSuccess} size="16" />}
              {photo.status === 'failed' && <IxIcon name={iconError} size="16" />}
            </span>
            {/* A photo still being read cannot be removed: its readings would come back (the backend refuses it). */}
            {canAdd && photo.status !== 'pending' && (
              <button
                type="button"
                className="photo-thumb__remove"
                aria-label={`Remove photo ${index + 1}`}
                title="Remove this photo"
                disabled={removing}
                onClick={() => setAsking(photo.id)}
              >
                <IxIcon name={iconTrashcan} size="12" />
              </button>
            )}
          </div>
        ))}

        <input
          ref={input}
          type="file"
          accept={ACCEPTED.join(',')}
          multiple
          hidden
          onChange={(event) => {
            take(event.target.files)
            event.target.value = '' // the same file can be chosen again after an error
          }}
        />
      </div>

      {askingIndex >= 0 && (
        <div className="confirm-row" role="alert">
          <span>Remove photo {askingIndex + 1} and everything read from it? Values you confirmed stay.</span>
          <span className="confirm-row__actions">
            <IxButton variant="subtle-secondary" onClick={() => setAsking(null)}>
              Cancel
            </IxButton>
            <IxButton
              variant="danger-primary"
              disabled={removing}
              onClick={() => {
                onRemove(photos[askingIndex].id)
                setAsking(null)
              }}
            >
              Remove photo
            </IxButton>
          </span>
        </div>
      )}

      {progress !== null && (
        <IxProgressIndicator
          type="linear"
          size="sm"
          value={percent}
          label={percent < 100 ? `Uploading ${sending} photo${sending === 1 ? '' : 's'}… ${percent}%` : 'Saving…'}
          helperText="Keep this page open until the upload is done. Reading continues on the server."
        />
      )}
      {canAdd && photos.length === 0 && progress === null && (
        <p className="muted photo-strip__hint">
          Up to {MAX_PHOTOS} photos of the device's labels at once. On a computer you can also drop them here.
        </p>
      )}
    </section>
  )
}
