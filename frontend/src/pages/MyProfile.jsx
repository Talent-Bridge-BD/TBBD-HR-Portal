import { useEffect, useState } from 'react'
import PageHeader from '../components/PageHeader'
import { authenticatedFetch } from '../utils/auth'
import { useOrganization } from '../context/OrganizationContext'

export default function MyProfile({ auth }) {
  const { selectedOrganization, organizationLoading } = useOrganization()
  const name = auth?.user?.name || 'Employee'
  const email = auth?.user?.email || 'Not available'
  const isHrManagerPrivacyAccount =
    email.trim().toLowerCase() === 'hr.manager@loyaltrademanagement.com'

  const role =
    auth?.roles?.find((item) => item === 'Administrator') ||
    auth?.roles?.find((item) => item === 'HR Manager') ||
    auth?.roles?.find((item) => ['Employer Manager', 'Employer.Manager'].includes(item)) ||
    auth?.roles?.find((item) => item === 'Candidate') ||
    auth?.roles?.[0] ||
    'Employee'

  const [profile, setProfile] = useState({
    full_name: '',
    primary_email: email !== 'Not available' ? email : '',
    phone: '',
    office_phone: '',
    organization_email: '',
  })


  const [isEditing, setIsEditing] = useState(false)
  const [draft, setDraft] = useState(profile)
  const [loading, setLoading] = useState(true)

  const displayName = profile.full_name || (loading ? name : 'Employee')

  const initials = displayName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase()
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false

    async function loadProfile() {
      try {
        const response = await authenticatedFetch('/api/profile')
        if (!response.ok) {
          const body = await response.text()
          throw new Error(body || `Unable to load profile (${response.status})`)
        }
        const data = await response.json()
        const loadedProfile = {
          full_name: data.profile?.full_name?.trim() || '',
          primary_email:
            data.profile?.primary_email ||
            (email !== 'Not available' ? email : ''),
          phone: data.profile?.phone || '',
          office_phone: data.profile?.office_phone || '',
          organization_email: data.profile?.organization_email || '',
        }

        if (!cancelled) {
          setProfile(loadedProfile)
          setDraft(loadedProfile)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || 'Unable to load profile')
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    loadProfile()

    return () => {
      cancelled = true
    }
  }, [name])

  function openEditor() {
    setDraft(profile)
    setMessage('')
    setError('')
    setIsEditing(true)
  }

  function closeEditor() {
    if (saving) return

    setDraft(profile)
    setMessage('')
    setError('')
    setIsEditing(false)
  }

  function updateDraft(field, value) {
    setDraft((current) => ({
      ...current,
      [field]: value,
    }))
  }

  async function saveProfile(event) {
    event.preventDefault()
    setSaving(true)
    setMessage('')
    setError('')

    try {
      const response = await authenticatedFetch('/api/profile', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(draft),
      })
      const responseText = await response.text()
      let data = {}
      if (responseText) {
        try {
          data = JSON.parse(responseText)
        } catch {
          throw new Error(`Unable to save profile: non-JSON response (${response.status})`)
        }
      }
      if (!response.ok) {
        throw new Error(data.detail || `Unable to save profile (${response.status})`)
      }

      const savedProfile = {
        full_name: data.profile?.full_name || draft.full_name,
        primary_email:
          data.profile?.primary_email || draft.primary_email,
        phone: data.profile?.phone || draft.phone,
        office_phone:
          data.profile?.office_phone || draft.office_phone,
        organization_email:
          data.profile?.organization_email || draft.organization_email,
      }

      setProfile(savedProfile)
      setDraft(savedProfile)
      setMessage('Profile updated successfully.')
      setIsEditing(false)
    } catch (err) {
      setError(err.message || 'Unable to save profile')
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <PageHeader
        title="My Profile"
        subtitle="Your personal and workplace information."
      />

      <section className="profile-hero-card">
        <div className="profile-avatar">{initials}</div>

        <div className="profile-hero-info">
          <div className="profile-name-line">
            <h2>{displayName}</h2>
            <span className="profile-active-badge">
              {auth?.authenticated ? '● Signed in' : '● Not signed in'}
            </span>
          </div>

          <p className="profile-job-title">{role}</p>
          <p className="profile-organization">Talent Bridge BD</p>
        </div>

        <button
          className="profile-edit-button"
          type="button"
          onClick={openEditor}
        >
          ✎ Edit Profile
        </button>
      </section>

      {message && (
        <div className="profile-success-message" role="status">
          {message}
        </div>
      )}

      {error && (
        <div className="profile-error-message" role="alert">
          {error}
        </div>
      )}

      <section className="profile-section">
        <div className="profile-section-heading">
          <h2>Personal Information</h2>
          <p>Your contact information</p>
        </div>

        <div className="profile-information-grid">
          <div className="profile-information-item">
            <span>Full Name</span>
            <strong>{loading ? 'Loading...' : profile.full_name}</strong>
          </div>

          {!isHrManagerPrivacyAccount && (
            <div className="profile-information-item">
              <span>Mobile Phone</span>
              <strong>{loading ? 'Loading...' : profile.phone || 'Not set'}</strong>
            </div>
          )}

          <div className="profile-information-item">
            <span>Primary Email</span>
            <strong>
              {loading ? 'Loading...' : profile.primary_email || 'Not set'}
            </strong>
          </div>

          <div className="profile-information-item">
            <span>Office Phone</span>
            <strong>
              {loading ? 'Loading...' : profile.office_phone || 'Not set'}
            </strong>
          </div>
          <div className="profile-information-item">
            <span>Organization Email</span>
            <strong>
              {loading ? 'Loading...' : profile.organization_email || 'Not set'}
            </strong>
          </div>
        </div>
      </section>

      <section className="profile-section">
        <div className="profile-section-heading">
          <h2>Work Information</h2>
          <p>Your workplace details</p>
        </div>

        <div className="profile-information-grid">
          <div className="profile-information-item">
            <span>Role</span>
            <strong>{role}</strong>
          </div>

          <div className="profile-information-item">
            <span>Department</span>
            <strong>Not available</strong>
          </div>

          <div className="profile-information-item">
            <span>Organization</span>
            <strong>
              {organizationLoading
                ? 'Loading...'
                : selectedOrganization?.name || 'Not selected'}
            </strong>
          </div>

          <div className="profile-information-item">
            <span>Employee Status</span>
            <strong className="profile-status-value">Not available</strong>
          </div>
        </div>
      </section>

      <section className="profile-section">
        <div className="profile-section-heading">
          <h2>Account & Security</h2>
          <p>Your workplace account status</p>
        </div>

        <div className="profile-security-list">
          <div className="profile-security-item">
            <div>
              <span>Microsoft Entra ID</span>
              <small>Identity provider</small>
            </div>
            <strong className="profile-connected-value">● Connected</strong>
          </div>

          <div className="profile-security-item">
            <div>
              <span>Authentication</span>
              <small>Workplace sign-in method</small>
            </div>
            <strong>Microsoft Entra ID</strong>
          </div>

          <div className="profile-security-item">
            <div>
              <span>Account Status</span>
              <small>Current sign-in state</small>
            </div>
            <strong className="profile-status-value">
              {auth?.authenticated ? '● Authenticated' : '● Not authenticated'}
            </strong>
          </div>
        </div>
      </section>

      <section className="profile-actions-section">
        <div>
          <h2>Profile Actions</h2>
          <p>Manage your profile and account settings.</p>
        </div>

        <div className="profile-actions">
          <button
            type="button"
            className="profile-action-primary"
            onClick={openEditor}
          >
            ✎ Edit Profile
          </button>

          <button type="button" className="profile-action-secondary">
            ◉ Change Photo
          </button>

          <button type="button" className="profile-action-secondary">
            ⚙ Account & Security
          </button>
        </div>
      </section>

      {isEditing && (
        <div
          className="profile-modal-backdrop"
          role="presentation"
          onMouseDown={closeEditor}
        >
          <div
            className="profile-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="profile-edit-title"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <div className="profile-modal-header">
              <div>
                <h2 id="profile-edit-title">Edit Profile</h2>
                <p>Update your personal information.</p>
              </div>

              <button
                type="button"
                className="profile-modal-close"
                onClick={closeEditor}
                disabled={saving}
                aria-label="Close"
              >
                ×
              </button>
            </div>

            <form onSubmit={saveProfile}>
              <div className="profile-form-field">
                <label htmlFor="profile-full-name">Full Name</label>
                <input
                  id="profile-full-name"
                  type="text"
                  value={draft.full_name}
                  onChange={(event) =>
                    updateDraft('full_name', event.target.value)
                  }
                  required
                />
              </div>

              {!isHrManagerPrivacyAccount && (
                <div className="profile-form-field">
                  <label htmlFor="profile-phone">Mobile Phone</label>
                  <input
                    id="profile-phone"
                    type="tel"
                    value={draft.phone}
                    onChange={(event) =>
                      updateDraft('phone', event.target.value)
                    }
                  />
                </div>
              )}

              <div className="profile-form-field">
                <label htmlFor="profile-primary-email">Primary Email</label>
                <input
                  id="profile-primary-email"
                  type="email"
                  value={draft.primary_email}
                  onChange={(event) =>
                    updateDraft('primary_email', event.target.value)
                  }
                />
              </div>

              <div className="profile-form-field">
                <label htmlFor="profile-office-phone">Office Phone</label>
                <input
                  id="profile-office-phone"
                  type="tel"
                  value={draft.office_phone}
                  onChange={(event) =>
                    updateDraft('office_phone', event.target.value)
                  }
                />
              </div>

              <div className="profile-form-field">
                <label htmlFor="profile-organization-email">
                  Organization Email
                </label>
                <input
                  id="profile-organization-email"
                  type="email"
                  value={draft.organization_email}
                  onChange={(event) =>
                    updateDraft('organization_email', event.target.value)
                  }
                />
              </div>

              {error && (
                <div className="profile-error-message" role="alert">
                  {error}
                </div>
              )}

              <div className="profile-modal-actions">
                <button
                  type="button"
                  className="profile-action-secondary"
                  onClick={closeEditor}
                  disabled={saving}
                >
                  Cancel
                </button>

                <button
                  type="submit"
                  className="profile-action-primary"
                  disabled={saving}
                >
                  {saving ? 'Saving...' : 'Save Changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  )
}
