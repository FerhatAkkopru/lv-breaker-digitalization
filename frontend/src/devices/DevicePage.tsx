import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { IxContentHeader, IxEmptyState, IxPill, IxSpinner } from '@siemens/ix-react'
import AuthImage from '../common/AuthImage'
import ChangeError from '../common/ChangeError'
import ErrorBar from '../common/ErrorBar'
import { localTime } from '../common/format'
import { DEVICE_TYPE_LABEL } from '../orders/labels'
import { useOrder, useOrderChange } from '../orders/queries'
import FieldTable from './FieldTable'
import PhotoUpload from './PhotoUpload'

export default function DevicePage() {
  const { orderNo = '', deviceId = '' } = useParams()
  const navigate = useNavigate()
  const order = useOrder(orderNo)
  const upload = useOrderChange(orderNo, (api, etag, files: File[]) =>
    api.uploadPhotos(orderNo, etag, deviceId, files),
  )
  const [rejected, setRejected] = useState<string | null>(null)

  const data = order.data?.data
  const panel = data?.panels.find((candidate) => candidate.devices.some((device) => device.id === deviceId))
  const index = panel?.devices.findIndex((device) => device.id === deviceId) ?? -1
  const device = panel?.devices[index]
  const back = () => navigate(`/orders/${orderNo}`)

  const title = device ? `${DEVICE_TYPE_LABEL[device.device_type]} ${index + 1}` : 'Device'
  const subtitle = panel ? `Order ${orderNo} · Panel ${panel.number}` : `Order ${orderNo}`

  return (
    <>
      <IxContentHeader slot="header" headerTitle={title} headerSubtitle={subtitle} hasBackButton onBackButtonClick={back} />

      <div className="page">
        {order.isPending && <IxSpinner />}
        <ErrorBar error={order.error} />
        {data && !device && (
          <IxEmptyState header="Device not found" description="It may have been removed. Go back to the order." />
        )}

        {device && (
          <>
            <div className="order-summary">
              {device.status === 'approved' ? (
                <IxPill variant="success">Approved by {device.approved_by}</IxPill>
              ) : (
                <IxPill variant="neutral">Draft</IxPill>
              )}
              {data?.last_changed_at && (
                <span className="muted">
                  Last change to the order: {data.last_changed_by ?? 'unknown'} · {localTime(data.last_changed_at)}
                </span>
              )}
            </div>

            <ChangeError
              error={upload.error}
              onReload={() => {
                upload.reset()
                void order.refetch()
              }}
            />
            {rejected && <ErrorBar error={new Error(rejected)} />}

            {device.status === 'draft' && (
              <section className="card">
                <PhotoUpload
                  busy={upload.isPending}
                  onRejected={setRejected}
                  onUpload={(files) => {
                    setRejected(null)
                    upload.reset()
                    upload.mutate(files)
                  }}
                />
              </section>
            )}

            {device.photos.length > 0 && (
              <section className="photo-grid" aria-label="Photos">
                {device.photos.map((photo, photoIndex) => (
                  <AuthImage
                    key={photo.id}
                    src={photo.url}
                    alt={`Photo ${photoIndex + 1} of ${title}`}
                    className="photo-grid__image"
                  />
                ))}
              </section>
            )}

            {device.photos.length > 0 ? (
              <FieldTable fields={device.fields} />
            ) : (
              <IxEmptyState header="No photos yet" description="Upload photos of the labels; the fields are read from them." />
            )}
          </>
        )}
      </div>
    </>
  )
}
