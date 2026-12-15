import { useCallback, useEffect, useState } from 'react'

import { authenticatedFetch } from '../utils/auth'

import './EmployerAccessRequests.css'

const API = '/api/employer-access-requests'

const EMPTY_ACTIVATION_FORM = {
  organization_id: '',
  entra_object_id: '',
  application_user_id: '',
  identity_verified: false,
}

function formatDate(value) {
  if (!value) return '—'

  const date = new Date(value)

  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function getActivationForm(forms, id) {
  return forms[id] || EMPTY_ACTIVATION_FORM
}

export default function EmployerAccessRequests() {
  const [requests, setRequests] = useState([])
  const [status, setStatus] = useState('Pending')
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState('')
  const [activationBusyId, setActivationBusyId] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [notes, setNotes] = useState({})
  const [organizations, setOrganizations] = useState([])
  const [organizationsLoading, setOrganizationsLoading] = useState(false)
  const [organizationsError, setOrganizationsError] = useState('')
  const [activationForms, setActivationForms] = useState({})
  const [activationResults, setActivationResults] = useState({})

  const loadRequests = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const response = await authenticatedFetch(
        `${API}?status=${encodeURIComponent(status)}&limit=100`
      )

      if (!response.ok) {
        throw new Error(`Could not load requests (${response.status}).`)
      }

      const data = await response.json()

      setRequests(
        Array.isArray(data) ? data : data.requests || data.items || []
      )
    } catch (err) {
      setError(err.message || 'Could not load employer access requests.')
    } finally {
      setLoading(false)
    }
  }, [status])

  const loadOrganizations = useCallback(async () => {
    setOrganizationsLoading(true)
    setOrganizationsError('')

    try {
      const response = await authenticatedFetch(
        '/api/administrator/organizations'
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Unable to load organizations.')
      }

      const activeOrganizations = (data.organizations || []).filter(
        (organization) =>
          String(organization.status || 'Active').trim().toLowerCase() ===
          'active'
      )

      setOrganizations(activeOrganizations)
    } catch (err) {
      setOrganizationsError(
        err.message || 'Unable to load active organizations.'
      )
    } finally {
      setOrganizationsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadRequests()
  }, [loadRequests])

  useEffect(() => {
    loadOrganizations()
  }, [loadOrganizations])

  async function reviewRequest(requestId, decision) {
    const promptText = decision === 'Approved'
      ? 'Approve this request for review completion? This will not grant login access or organization membership.'
      : 'Reject this employer access request?'

    if (!window.confirm(promptText)) return

    setBusyId(requestId)
    setError('')
    setMessage('')

    try {
      const response = await authenticatedFetch(
        `${API}/${encodeURIComponent(requestId)}/review`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            status: decision,
            review_notes: notes[requestId] || null,
          }),
        }
      )

      if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || `Review failed (${response.status}).`)
      }

      setMessage(`Request ${decision.toLowerCase()} successfully.`)
      await loadRequests()
    } catch (err) {
      setError(err.message || 'Could not review this request.')
    } finally {
      setBusyId('')
    }
  }

  function updateActivationField(requestId, field, value) {
    setActivationForms((current) => ({
      ...current,
      [requestId]: {
        ...getActivationForm(current, requestId),
        [field]: value,
      },
    }))
  }

  async function activateRequest(requestId) {
    const form = getActivationForm(activationForms, requestId)

    if (!form.organization_id) {
      setError('Select an active organization before activating access.')
      return
    }

    if (!form.entra_object_id.trim()) {
      setError('Enter the verified Microsoft Entra External ID object ID.')
      return
    }

    if (!form.identity_verified) {
      setError('Confirm that the External ID identity was independently verified.')
      return
    }

    const confirmMessage = form.application_user_id.trim()
      ? 'Link this verified External ID identity to the existing application account? The account must already have an active Employer Manager membership in the selected organization.'
      : 'Create or reactivate the Employer Manager account and link the independently verified External ID identity for this organization?'

    if (!window.confirm(confirmMessage)) return

    setActivationBusyId(requestId)
    setError('')
    setMessage('')

    try {
      const payload = {
        organization_id: form.organization_id,
        entra_object_id: form.entra_object_id.trim(),
        identity_verified: true,
      }

      if (form.application_user_id.trim()) {
        payload.application_user_id = form.application_user_id.trim()
      }

      const response = await authenticatedFetch(
        `${API}/${encodeURIComponent(requestId)}/activate`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        }
      )

      const data = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(
          data.detail || `Activation failed (${response.status}).`
        )
      }

      setActivationResults((current) => ({
        ...current,
        [requestId]: data,
      }))

      setMessage(
        data.message || 'The activation request has been processed.'
      )
    } catch (err) {
      setError(
        err.message ||
        'Activation could not be confirmed. Check the request before retrying.'
      )
    } finally {
      setActivationBusyId('')
    }
  }

  function renderActivationResult(result) {
    return (
      <div
        className="employer-access-admin__activation-result"
        role="status"
      >
        <h3>Activation result</h3>

        <p className="employer-access-admin__activation-message">
          {result.message || 'Activation response received.'}
        </p>

        <dl className="employer-access-admin__details">
          <div>
            <dt>Membership</dt>
            <dd>{result.membership_status || 'Not confirmed'}</dd>
          </div>

          <div>
            <dt>Role</dt>
            <dd>{result.role || '—'}</dd>
          </div>

          <div>
            <dt>Organization</dt>
            <dd>{result.organization?.name || '—'}</dd>
          </div>

          <div>
            <dt>Audit logging</dt>
            <dd>{result.audit_status || 'Not reported'}</dd>
          </div>

          <div>
            <dt>Activation email</dt>
            <dd>{result.notification_status || 'Not reported'}</dd>
          </div>

          <div>
            <dt>Delivery log</dt>
            <dd>{result.delivery_log_status || 'Not reported'}</dd>
          </div>
        </dl>

        {result.audit_warning && (
          <p className="employer-access-admin__result-warning" role="alert">
            Audit warning: {result.audit_warning}
          </p>
        )}

        {result.delivery_log_warning && (
          <p className="employer-access-admin__result-warning" role="alert">
            Delivery-log warning: {result.delivery_log_warning}
          </p>
        )}

        {result.notification_status !== 'SENT' && (
          <p className="employer-access-admin__notice">
            Membership activation does not confirm that the employer received
            an email. Follow up with the employer if necessary.
          </p>
        )}

        <p className="employer-access-admin__notice">
          This result is held in the current page session. The backend does not
          currently store an activation status on the access request itself.
        </p>
      </div>
    )
  }

  function renderActivationForm(item, id) {
    const form = getActivationForm(activationForms, id)
    const result = activationResults[id]
    const isBusy = activationBusyId === id

    if (result) {
      return renderActivationResult(result)
    }

    return (
      <div className="employer-access-admin__activation">
        <h3>Activate employer access</h3>

        <p className="employer-access-admin__notice">
          Approval is complete. The next step creates or links the Employer
          Manager membership and verified External ID mapping.
        </p>

        {organizationsError && (
          <p
            className="employer-access-admin__alert employer-access-admin__alert--error"
            role="alert"
          >
            {organizationsError}
          </p>
        )}

        <label htmlFor={`organization-${id}`}>
          Active organization
        </label>

        <select
          id={`organization-${id}`}
          value={form.organization_id}
          disabled={isBusy || organizationsLoading}
          onChange={(event) =>
            updateActivationField(id, 'organization_id', event.target.value)
          }
        >
          <option value="">
            {organizationsLoading
              ? 'Loading organizations…'
              : 'Select an organization'}
          </option>

          {organizations.map((organization) => (
            <option key={organization.id} value={organization.id}>
              {organization.name}
            </option>
          ))}
        </select>

        {!organizationsLoading && organizations.length === 0 && (
          <p className="employer-access-admin__notice">
            No active organizations are available. Confirm the organization
            setup before proceeding.
          </p>
        )}

        <label htmlFor={`entra-object-${id}`}>
          Microsoft Entra External ID object ID
        </label>

        <input
          id={`entra-object-${id}`}
          type="text"
          value={form.entra_object_id}
          maxLength={200}
          autoComplete="off"
          spellCheck="false"
          disabled={isBusy}
          placeholder="Enter the independently verified object ID"
          onChange={(event) =>
            updateActivationField(id, 'entra_object_id', event.target.value)
          }
        />

        <p className="employer-access-admin__notice">
          Verify this object ID in the correct Employer External ID tenant.
          Do not use the submitted email address as a substitute for identity
          verification.
        </p>

        <label htmlFor={`application-user-${id}`}>
          Existing application user ID (optional)
        </label>

        <input
          id={`application-user-${id}`}
          type="text"
          value={form.application_user_id}
          maxLength={100}
          autoComplete="off"
          disabled={isBusy}
          placeholder="Leave blank for new-employer activation"
          onChange={(event) =>
            updateActivationField(
              id,
              'application_user_id',
              event.target.value
            )
          }
        />

        <p className="employer-access-admin__notice">
          Only provide an existing application user ID when linking an account
          that already has an active Employer Manager membership in the
          selected organization. The backend will reject accounts that do not
          meet this requirement.
        </p>

        <label className="employer-access-admin__verification">
          <input
            type="checkbox"
            checked={form.identity_verified}
            disabled={isBusy}
            onChange={(event) =>
              updateActivationField(
                id,
                'identity_verified',
                event.target.checked
              )
            }
          />
          <span>
            I independently verified this person's Microsoft Entra External
            ID identity and confirmed that the object ID belongs to the
            intended employer.
          </span>
        </label>

        <div className="employer-access-admin__actions">
          <button
            type="button"
            disabled={
              isBusy ||
              organizationsLoading ||
              organizations.length === 0
            }
            onClick={() => activateRequest(id)}
          >
            {isBusy ? 'Activating…' : 'Activate Employer Access'}
          </button>
        </div>

        <p className="employer-access-admin__notice">
          Activation creates or reactivates an Employer Manager membership
          and links the verified external identity. It does not create a
          password or bypass Microsoft Entra sign-in.
        </p>
      </div>
    )
  }

  return (
    <main className="employer-access-admin">
      <header className="employer-access-admin__header">
        <div>
          <h1>Employer Access Requests</h1>
          <p>
            Review employer enquiries before any account or organization
            access is granted.
          </p>
        </div>

        <button type="button" onClick={loadRequests} disabled={loading}>
          Refresh
        </button>
      </header>

      <div className="employer-access-admin__filters">
        <label htmlFor="employer-request-status">Request status</label>

        <select
          id="employer-request-status"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
        >
          <option value="Pending">Pending</option>
          <option value="Approved">Approved</option>
          <option value="Rejected">Rejected</option>
        </select>

        <span>
          {requests.length} request{requests.length === 1 ? '' : 's'}
        </span>
      </div>

      {error && (
        <p
          className="employer-access-admin__alert employer-access-admin__alert--error"
          role="alert"
        >
          {error}
        </p>
      )}

      {message && (
        <p
          className="employer-access-admin__alert employer-access-admin__alert--success"
          role="status"
        >
          {message}
        </p>
      )}

      {loading ? (
        <p>Loading employer access requests…</p>
      ) : requests.length === 0 ? (
        <section className="employer-access-admin__empty">
          <h2>No {status.toLowerCase()} requests</h2>
          <p>
            Requests submitted through the public employer form will appear
            here.
          </p>
        </section>
      ) : (
        <div className="employer-access-admin__list">
          {requests.map((item) => {
            const id = item.id || item.request_id

            return (
              <article className="employer-access-admin__card" key={id}>
                <div className="employer-access-admin__card-heading">
                  <div>
                    <h2>{item.company_name}</h2>
                    <p>
                      {item.representative_name} · {item.email}
                    </p>
                  </div>

                  <span
                    className={`employer-access-admin__status employer-access-admin__status--${String(item.status || status).toLowerCase()}`}
                  >
                    {item.status || status}
                  </span>
                </div>

                <dl className="employer-access-admin__details">
                  <div>
                    <dt>Phone</dt>
                    <dd>{item.phone || '—'}</dd>
                  </div>

                  <div>
                    <dt>Country</dt>
                    <dd>{item.country || '—'}</dd>
                  </div>

                  <div>
                    <dt>Industry</dt>
                    <dd>{item.industry || '—'}</dd>
                  </div>

                  <div>
                    <dt>Requested roles</dt>
                    <dd>{item.requested_roles || '—'}</dd>
                  </div>

                  <div>
                    <dt>Submitted</dt>
                    <dd>{formatDate(item.created_at)}</dd>
                  </div>

                  {item.reviewed_by && (
                    <div>
                      <dt>Reviewed by</dt>
                      <dd>{item.reviewed_by}</dd>
                    </div>
                  )}
                </dl>

                {item.requirements && (
                  <div className="employer-access-admin__requirements">
                    <h3>Requirements</h3>
                    <p>{item.requirements}</p>
                  </div>
                )}

                {item.review_notes && (
                  <div className="employer-access-admin__requirements">
                    <h3>Review notes</h3>
                    <p>{item.review_notes}</p>
                  </div>
                )}

                {item.status === 'Pending' && (
                  <div className="employer-access-admin__review">
                    <label htmlFor={`notes-${id}`}>
                      Review notes (optional)
                    </label>

                    <textarea
                      id={`notes-${id}`}
                      rows={2}
                      maxLength={2000}
                      value={notes[id] || ''}
                      onChange={(event) =>
                        setNotes((current) => ({
                          ...current,
                          [id]: event.target.value,
                        }))
                      }
                    />

                    <div className="employer-access-admin__actions">
                      <button
                        type="button"
                        disabled={busyId === id}
                        onClick={() => reviewRequest(id, 'Approved')}
                      >
                        {busyId === id ? 'Saving…' : 'Approve request'}
                      </button>

                      <button
                        type="button"
                        className="employer-access-admin__reject"
                        disabled={busyId === id}
                        onClick={() => reviewRequest(id, 'Rejected')}
                      >
                        Reject request
                      </button>
                    </div>

                    <p className="employer-access-admin__notice">
                      Approval records the review decision only. Login access
                      and organization membership must be handled separately.
                    </p>
                  </div>
                )}

                {item.status === 'Approved' && (
                  <div className="employer-access-admin__review">
                    {renderActivationForm(item, id)}
                  </div>
                )}
              </article>
            )
          })}
        </div>
      )}
    </main>
  )
}
