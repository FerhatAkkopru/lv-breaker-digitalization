import { IxProgressIndicator, IxUpload } from '@siemens/ix-react'
import { UploadFileState } from '@siemens/ix'

const MAX_PHOTOS = 5 // PHOTOS_PER_UPLOAD in the backend, which checks it as well

interface Props {
  /** null when nothing is being sent; otherwise how much of the upload has reached the server (0..1). */
  progress: number | null
  count: number
  onUpload: (files: File[]) => void
  onRejected: (message: string) => void
}

export default function PhotoUpload({ progress, count, onUpload, onRejected }: Props) {
  if (progress !== null) {
    const percent = Math.round(progress * 100)
    return (
      <IxProgressIndicator
        type="linear"
        size="md"
        value={percent}
        label={percent < 100 ? `Uploading ${count} photo${count === 1 ? '' : 's'}… ${percent}%` : 'Saving…'}
        helperText="Keep this page open until the upload is done. Reading continues on the server afterwards."
      />
    )
  }
  return (
    <IxUpload
      accept="image/jpeg,image/png"
      multiple
      state={UploadFileState.SELECT_FILE}
      selectFileText={`Drop up to ${MAX_PHOTOS} photos of the device's labels here`}
      i18nUploadFile="Select photos"
      onFilesChanged={(event) => {
        const files = event.detail
        if (files.length > MAX_PHOTOS) onRejected(`Upload at most ${MAX_PHOTOS} photos at once.`)
        else if (files.length > 0) onUpload(files)
      }}
    />
  )
}
