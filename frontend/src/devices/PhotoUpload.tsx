import { IxUpload } from '@siemens/ix-react'
import { UploadFileState } from '@siemens/ix'

const MAX_PHOTOS = 5 // PHOTOS_PER_UPLOAD in the backend, which checks it as well

interface Props {
  busy: boolean
  onUpload: (files: File[]) => void
  onRejected: (message: string) => void
}

export default function PhotoUpload({ busy, onUpload, onRejected }: Props) {
  return (
    <IxUpload
      accept="image/jpeg,image/png"
      multiple
      disabled={busy}
      state={busy ? UploadFileState.LOADING : UploadFileState.SELECT_FILE}
      selectFileText={`Drop up to ${MAX_PHOTOS} photos of the device's labels here`}
      loadingText="Reading the photos…"
      i18nUploadFile="Select photos"
      onFilesChanged={(event) => {
        const files = event.detail
        if (files.length > MAX_PHOTOS) onRejected(`Upload at most ${MAX_PHOTOS} photos at once.`)
        else if (files.length > 0) onUpload(files)
      }}
    />
  )
}
