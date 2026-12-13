import { useEffect, useRef, useState, type DragEvent } from 'react'
import {
  iconClose,
  iconError,
  iconPhotoCameraAdd,
  iconRotate,
  iconSuccess,
  iconTrashcan,
  iconUndo,
  iconZoomIn,
} from '@siemens/ix-icons/icons'
import { IxButton, IxIcon, IxIconButton, IxProgressIndicator, IxSpinner } from '@siemens/ix-react'
import type { Photo } from '../api/client'
import AuthImage from '../common/AuthImage'
import { UNDO_SECONDS } from './useDelayedRemoval'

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
  /** Uploads the chosen photos; turns: per photo, the quarter turns clockwise the person gave it. */
  onUpload: (files: File[], turns: number[]) => void
  onRejected: (message: string) => void
  onOpen: (index: number) => void
  /** Removes a photo with what was read from it, after a few seconds in which it can be undone. */
  onRemove: (photoId: string) => void
  /** Photos removed a moment ago, still waiting for their removal to be sent. */
  removed: string[]
  onUndoRemove: (photoId: string) => void
}

/** A photo chosen but not uploaded yet, with the turn the person gave it so its label stands upright. */
interface Chosen {
  file: File
  preview: string // an object URL, revoked when the photo is uploaded or left out
  turn: number // quarter turns clockwise, 0-3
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
  removed,
  onUndoRemove,
}: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  // Chosen photos wait here first: one lying on its side is turned before it is sent, so the server reads it
  // once instead of trying it turned both ways.
  const [chosen, setChosen] = useState<Chosen[]>([])
  // The chosen photo shown large, to see which way its label reads before turning it (by its preview URL).
  const [enlarged, setEnlarged] = useState<string | null>(null)
  const previews = useRef<string[]>([])
  useEffect(() => () => previews.current.forEach((url) => URL.revokeObjectURL(url)), [])

  function choose(next: Chosen[]) {
    const kept = new Set(next.map((photo) => photo.preview))
    previews.current.filter((url) => !kept.has(url)).forEach((url) => URL.revokeObjectURL(url))
    previews.current = [...kept]
    setChosen(next)
  }

  function send() {
    onUpload(
      chosen.map((photo) => photo.file),
      chosen.map((photo) => photo.turn),
    )
    choose([])
  }

  function take(list: FileList | null) {
    const files = [...(list ?? [])]
    if (files.length === 0) return
    if (files.some((file) => !ACCEPTED.includes(file.type))) onRejected('Only JPEG and PNG photos can be uploaded.')
    else if (files.length > MAX_PHOTOS) onRejected(`Upload at most ${MAX_PHOTOS} photos at once.`)
    else choose(files.map((file) => ({ file, preview: URL.createObjectURL(file), turn: 0 })))
  }

  function drop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    if (canAdd && progress === null && chosen.length === 0) take(event.dataTransfer.files)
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
        {canAdd && progress === null && chosen.length === 0 && (
          <button type="button" className="photo-add" onClick={() => input.current?.click()}>
            <IxIcon name={iconPhotoCameraAdd} size="24" />
            <span>{photos.length === 0 ? 'Add label photos' : 'Add photos'}</span>
          </button>
        )}
        {photos.map((photo, index) => (
          <div
            key={photo.id}
            className={[
              'photo-thumb',
              `photo-thumb--${photo.status}`,
              removed.includes(photo.id) && 'photo-thumb--removed',
            ]
              .filter(Boolean)
              .join(' ')}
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
            {canAdd && photo.status !== 'pending' && !removed.includes(photo.id) && (
              <button
                type="button"
                className="photo-thumb__remove"
                aria-label={`Remove photo ${index + 1}`}
                title="Remove this photo"
                onClick={() => onRemove(photo.id)}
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

      {chosen.length > 0 && (
        <div className="upload-tray" role="group" aria-label="Photos to upload">
          <p className="small">
            Turn a photo until its label reads upright, then upload. Upright photos are read faster; labels taken
            close up and straight are read more surely.
          </p>
          <div className="upload-tray__row">
            {chosen.map((photo, index) => (
              <div key={photo.preview} className="upload-tray__item">
                <button
                  type="button"
                  className="upload-tray__frame"
                  aria-label={`Show photo ${index + 1} large`}
                  aria-pressed={enlarged === photo.preview}
                  title="Show large"
                  onClick={() => setEnlarged(enlarged === photo.preview ? null : photo.preview)}
                >
                  <img
                    src={photo.preview}
                    alt={`Photo ${index + 1} to upload`}
                    style={{ transform: `rotate(${photo.turn * 90}deg)` }}
                  />
                </button>
                <span className="upload-tray__actions">
                  <IxIconButton
                    icon={iconZoomIn}
                    variant="subtle-tertiary"
                    size="24"
                    aria-label={`Show photo ${index + 1} large`}
                    title="Show large"
                    onClick={() => setEnlarged(enlarged === photo.preview ? null : photo.preview)}
                  />
                  <IxIconButton
                    icon={iconRotate}
                    variant="secondary"
                    size="24"
                    aria-label={`Turn photo ${index + 1} a quarter clockwise`}
                    title="Turn a quarter clockwise"
                    onClick={() => choose(chosen.map((other) => (other === photo ? turned(other) : other)))}
                  />
                  <IxIconButton
                    icon={iconClose}
                    variant="subtle-tertiary"
                    size="24"
                    aria-label={`Leave out photo ${index + 1}`}
                    title="Leave out"
                    onClick={() => choose(chosen.filter((other) => other !== photo))}
                  />
                </span>
              </div>
            ))}
          </div>
          {chosen
            .filter((photo) => photo.preview === enlarged)
            .map((photo) => (
              <div key={photo.preview} className="upload-tray__large">
                <span className="upload-tray__large-frame">
                  <img
                    src={photo.preview}
                    alt={`Photo ${chosen.indexOf(photo) + 1}, large`}
                    style={{ transform: `rotate(${photo.turn * 90}deg)` }}
                  />
                </span>
                <span className="upload-tray__actions">
                  <IxButton
                    icon={iconRotate}
                    variant="secondary"
                    onClick={() => choose(chosen.map((other) => (other === photo ? turned(other) : other)))}
                  >
                    Turn a quarter
                  </IxButton>
                  <IxButton variant="subtle-secondary" onClick={() => setEnlarged(null)}>
                    Close
                  </IxButton>
                </span>
              </div>
            ))}
          <span className="confirm-row__actions">
            <IxButton variant="subtle-secondary" onClick={() => choose([])}>
              Cancel
            </IxButton>
            <IxButton onClick={send}>
              Upload {chosen.length} photo{chosen.length === 1 ? '' : 's'}
            </IxButton>
          </span>
        </div>
      )}

      {removed.map((id) => {
        const index = photos.findIndex((photo) => photo.id === id)
        if (index < 0) return null
        return (
          <div key={id} className="undo-row" role="status">
            <span>Photo {index + 1} removed, with everything read from it.</span>
            <IxButton variant="secondary" icon={iconUndo} onClick={() => onUndoRemove(id)}>
              Undo
            </IxButton>
            {/* shrinks over the seconds left to undo */}
            <span className="undo-row__time" style={{ animationDuration: `${UNDO_SECONDS}s` }} aria-hidden="true" />
          </div>
        )
      })}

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

/** The photo turned one more quarter clockwise. */
function turned(photo: Chosen): Chosen {
  return { ...photo, turn: (photo.turn + 1) % 4 }
}
