import { useRef } from 'react'
import { iconPhotoCamera } from '@siemens/ix-icons/icons'
import { IxButton, IxMessageBar } from '@siemens/ix-react'
import type { PanelLabel } from '../api/client'
import ErrorBar from '../common/ErrorBar'
import { useReadPanelLabel } from './queries'

/**
 * "Read from photo": the person takes or picks a photo of the panel label and the form is filled in with what
 * was read. The photo is not kept; the form stays the review, so every value can still be changed.
 */
export default function ReadFromLabel({ onRead }: { onRead: (label: PanelLabel) => void }) {
  const read = useReadPanelLabel()
  const input = useRef<HTMLInputElement>(null)

  function pick(files: FileList | null) {
    const photo = files?.[0]
    if (input.current) input.current.value = '' // the same photo can be picked again
    if (photo) read.mutate(photo, { onSuccess: onRead })
  }

  const nothing = read.data && !read.data.order_no && !read.data.panel_number
  return (
    <div className="read-label">
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png"
        capture="environment"
        hidden
        onChange={(event) => pick(event.target.files)}
      />
      <IxButton
        icon={iconPhotoCamera}
        variant="secondary"
        type="button"
        loading={read.isPending}
        disabled={read.isPending}
        onClick={() => input.current?.click()}
      >
        {read.isPending ? 'Reading the label…' : 'Read from photo'}
      </IxButton>
      <span className="read-label__tip">A photo of the panel label, close up and straight. It is not kept.</span>
      {nothing && (
        <IxMessageBar type="warning" persistent>
          No order or panel number could be read on this photo. Type them in, or try a closer photo.
        </IxMessageBar>
      )}
      <ErrorBar error={read.error} />
    </div>
  )
}
