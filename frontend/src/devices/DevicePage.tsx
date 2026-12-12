import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { IxButton, IxContentHeader, IxEmptyState, IxMessageBar, IxPill, IxSpinner } from '@siemens/ix-react'
import { ApiError, type Field } from '../api/client'
import ChangeError from '../common/ChangeError'
import ErrorBar from '../common/ErrorBar'
import { localTime } from '../common/format'
import { DEVICE_TYPE_LABEL } from '../orders/labels'
import { useOrder, useOrderChange } from '../orders/queries'
import DeviceActions from './DeviceActions'
import FieldReview, { type Decision } from './FieldReview'
import FieldTable from './FieldTable'
import SecondOpinionBar from './SecondOpinionBar'
import PhotoTile from './PhotoTile'
import PhotoUpload from './PhotoUpload'

export default function DevicePage() {
  const { orderNo = '', deviceId = '' } = useParams()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const order = useOrder(orderNo)
  const [progress, setProgress] = useState<number | null>(null)
  const [sending, setSending] = useState(0)
  const [rejected, setRejected] = useState<string | null>(null)

  const upload = useOrderChange(orderNo, (api, etag, files: File[]) =>
    api.uploadPhotos(orderNo, etag, deviceId, files, setProgress),
  )
  const retry = useOrderChange(orderNo, (api, etag, photoId: string) =>
    api.retryPhoto(orderNo, etag, deviceId, photoId),
  )
  const confirm = useOrderChange(orderNo, (api, etag, input: Decision & { field: string }) =>
    api.confirmField(orderNo, etag, deviceId, input.field, input.value, input.acceptInvalidFormat),
  )
  const approve = useOrderChange(orderNo, (api, etag) => api.approveDevice(orderNo, etag, deviceId))
  const reopen = useOrderChange(orderNo, (api, etag) => api.reopenDevice(orderNo, etag, deviceId))
  const askAgain = useOrderChange(orderNo, (api, etag) => api.askSecondOpinion(orderNo, etag, deviceId))
  const changes = [upload, retry, confirm, approve, reopen, askAgain]
  // A value refused for its format is answered inside the field's panel (keep it anyway?), not as an error bar.
  // A value refused for its format is answered inside the field's panel, and an approval refused because of
  // open fields gets its own message below; everything else is shown as the usual error bar.
  const changeError = changes
    .map((change) => change.error)
    .find(
      (error) =>
        error && !(error instanceof ApiError && ['invalid_format', 'fields_need_review'].includes(error.code)),
    )

  // Closing the page while files are still being sent would lose them; reading continues on the server.
  useEffect(() => {
    if (!upload.isPending) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [upload.isPending])

  const data = order.data?.data
  const panel = data?.panels.find((candidate) => candidate.devices.some((device) => device.id === deviceId))
  const index = panel?.devices.findIndex((device) => device.id === deviceId) ?? -1
  const device = panel?.devices[index]
  const back = () => navigate(`/orders/${orderNo}`)

  const title = device ? `${DEVICE_TYPE_LABEL[device.device_type]} ${index + 1}` : 'Device'
  const subtitle = panel ? `Order ${orderNo} · Panel ${panel.number}` : `Order ${orderNo}`
  const waiting = device?.photos.filter((photo) => photo.status === 'pending').length ?? 0
  const read = device?.photos.filter((photo) => photo.status === 'read').length ?? 0

  // The chosen field lives in the address (?field=...), so a reload or a shared link opens the same field.
  // Without a choice, the first field that waits for a person is shown.
  const fields = device?.fields ?? []
  const selectedField =
    fields.find((field) => field.name === searchParams.get('field')) ??
    fields.find((field) => field.status === 'needs_review') ??
    fields[0]
  const selectField = (name: string) => {
    confirm.reset()
    setSearchParams({ field: name }, { replace: true })
  }

  /** Approval refused because fields wait for a person: name them by their labels and open the first one. */
  const refusedFields =
    approve.error instanceof ApiError && approve.error.code === 'fields_need_review'
      ? ((approve.error.details?.fields as string[] | undefined) ?? [])
      : []
  const refusedLabels = refusedFields.map((name) => fields.find((field) => field.name === name)?.label ?? name)

  const readyToApprove =
    device?.status === 'draft' &&
    waiting === 0 &&
    device.photos.length > 0 &&
    device.fields_needing_review.length === 0

  function startApprove() {
    changes.forEach((change) => change.reset())
    approve.mutate(undefined, {
      onError: (error) => {
        const first = error instanceof ApiError ? (error.details?.fields as string[] | undefined)?.[0] : undefined
        if (first) setSearchParams({ field: first }, { replace: true })
      },
    })
  }

  function startReopen() {
    changes.forEach((change) => change.reset())
    reopen.mutate(undefined)
  }

  /** Saves a decision; then goes on to the next field that still waits for a person, if there is one. */
  function decide(field: Field, decision: Decision) {
    changes.forEach((change) => change.reset())
    confirm.mutate(
      { field: field.name, ...decision },
      {
        onSuccess: (result) => {
          const updated = result.data.panels.flatMap((p) => p.devices).find((d) => d.id === deviceId)
          const all = updated?.fields ?? []
          const at = all.findIndex((candidate) => candidate.name === field.name)
          const next = [...all.slice(at + 1), ...all.slice(0, at)].find((f) => f.status === 'needs_review')
          if (next) setSearchParams({ field: next.name }, { replace: true })
        },
      },
    )
  }

  function startUpload(files: File[]) {
    changes.forEach((change) => change.reset())
    setRejected(null)
    setSending(files.length)
    setProgress(0)
    upload.mutate(files, { onSettled: () => setProgress(null) })
  }

  function startRetry(photoId: string) {
    changes.forEach((change) => change.reset())
    retry.mutate(photoId)
  }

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
              {waiting > 0 && (
                <span className="reading-progress" role="status">
                  <IxSpinner size="xs" /> Reading photos: {read} of {read + waiting} done
                </span>
              )}
              {data?.last_changed_at && (
                <span className="muted">
                  Last change to the order: {data.last_changed_by ?? 'unknown'} · {localTime(data.last_changed_at)}
                </span>
              )}
              <DeviceActions
                device={device}
                waiting={waiting}
                busy={approve.isPending || reopen.isPending || confirm.isPending}
                onApprove={startApprove}
                onReopen={startReopen}
              />
            </div>

            <SecondOpinionBar
              device={device}
              asking={askAgain.isPending}
              onAskAgain={() => {
                changes.forEach((change) => change.reset())
                askAgain.mutate(undefined)
              }}
            />

            {refusedLabels.length > 0 && (
              <IxMessageBar type="warning">
                Not approved: {refusedLabels.join(', ')} {refusedLabels.length === 1 ? 'still needs' : 'still need'} a
                decision. The first one is open below.
              </IxMessageBar>
            )}

            <ChangeError
              error={changeError}
              onReload={() => {
                changes.forEach((change) => change.reset())
                void order.refetch()
              }}
            />
            {rejected && <ErrorBar error={new Error(rejected)} />}

            {device.status === 'draft' && (
              <section className="card">
                <PhotoUpload progress={progress} count={sending} onRejected={setRejected} onUpload={startUpload} />
              </section>
            )}

            {device.photos.length > 0 && (
              <section className="photo-grid" aria-label="Photos">
                {device.photos.map((photo, photoIndex) => (
                  <PhotoTile
                    key={photo.id}
                    photo={photo}
                    alt={`Photo ${photoIndex + 1} of ${title}`}
                    busy={retry.isPending}
                    onRetry={() => startRetry(photo.id)}
                  />
                ))}
              </section>
            )}

            {device.photos.length > 0 ? (
              <>
                {waiting > 0 && (
                  <p className="muted">Values can still change until every photo is read.</p>
                )}
                <div className="review-layout">
                  <section className="card">
                    <FieldTable fields={fields} selected={selectedField?.name} onSelect={selectField} />
                  </section>
                  <div className="review-column">
                    {selectedField && (
                      <FieldReview
                        key={selectedField.name}
                        field={selectedField}
                        photos={device.photos}
                        editable={device.status === 'draft'}
                        busy={confirm.isPending}
                        error={confirm.error}
                        onDecide={(decision) => decide(selectedField, decision)}
                        onDismiss={() => confirm.reset()}
                      />
                    )}
                    {/* The review ends where the person is: after the last field, approving is one click away
                        without scrolling back to the top of the page. */}
                    {device.status === 'approved' ? (
                      <section className="card review-done">
                        <span>Approved by {device.approved_by}.</span>
                        <IxButton variant="subtle-primary" disabled={reopen.isPending} onClick={startReopen}>
                          Reopen
                        </IxButton>
                      </section>
                    ) : (
                      readyToApprove && (
                        <section className="card review-done">
                          <span>All fields are decided.</span>
                          <IxButton disabled={approve.isPending || confirm.isPending} onClick={startApprove}>
                            Approve device
                          </IxButton>
                        </section>
                      )
                    )}
                  </div>
                </div>
              </>
            ) : (
              <IxEmptyState header="No photos yet" description="Upload photos of the labels; the fields are read from them." />
            )}
          </>
        )}
      </div>
    </>
  )
}
