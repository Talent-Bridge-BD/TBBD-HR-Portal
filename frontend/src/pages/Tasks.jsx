import { useCallback, useEffect, useMemo, useState } from 'react'
import { authenticatedFetch } from '../utils/auth'
import { useOrganization } from '../context/OrganizationContext'

function formatDate(value) {
  if (!value) return 'No due date'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'No due date' : date.toLocaleString()
}

export default function Tasks({ auth }) {
  const roles = Array.isArray(auth?.roles) ? auth.roles : []
  const isManager = roles.includes('HR Manager') || roles.includes('Administrator')
  const { selectedOrganizationId, organizationLoading, requiresOrganizationSelection } = useOrganization()
  const [tasks, setTasks] = useState([])
  const [assignees, setAssignees] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [assignee, setAssignee] = useState('')
  const [priority, setPriority] = useState('normal')
  const [dueAt, setDueAt] = useState('')

  const loadTasks = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const response = await authenticatedFetch('/api/tasks')
      if (!response.ok) throw new Error(`Unable to load tasks (${response.status}).`)
      const data = await response.json()
      const visible = Array.isArray(data) ? data : []
      setTasks(isManager && selectedOrganizationId
        ? visible.filter((task) => String(task.organization_id).toLowerCase() === String(selectedOrganizationId).toLowerCase())
        : visible)
    } catch (err) {
      setError(err.message || 'Unable to load tasks.')
    } finally {
      setLoading(false)
    }
  }, [isManager, selectedOrganizationId])

  useEffect(() => {
    if (isManager && (organizationLoading || !selectedOrganizationId)) {
      setTasks([])
      setLoading(false)
      return
    }
    loadTasks()
  }, [isManager, organizationLoading, selectedOrganizationId, loadTasks])

  useEffect(() => {
    if (!isManager || !selectedOrganizationId) {
      setAssignees([])
      setAssignee('')
      return
    }
    let active = true
    async function loadAssignees() {
      try {
        const response = await authenticatedFetch(
          `/api/tasks/assignees?organization_id=${encodeURIComponent(selectedOrganizationId)}`
        )
        if (!response.ok) throw new Error(`Unable to load employees (${response.status}).`)
        const data = await response.json()
        if (active) {
          const employees = Array.isArray(data) ? data : []
          setAssignees(employees)
          setAssignee((current) => employees.some((item) => item.user_id === current) ? current : '')
        }
      } catch (err) {
        if (active) setError(err.message || 'Unable to load employees.')
      }
    }
    loadAssignees()
    return () => { active = false }
  }, [isManager, selectedOrganizationId])

  const pendingCount = useMemo(
    () => tasks.filter((task) => task.status !== 'completed' && task.status !== 'cancelled').length,
    [tasks],
  )

  async function createTask(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    if (!selectedOrganizationId || !assignee) {
      setError('Select an organization and an active employee.')
      return
    }
    setSaving(true)
    try {
      const response = await authenticatedFetch('/api/tasks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          organization_id: selectedOrganizationId,
          title: title.trim(),
          description: description.trim(),
          assigned_to_user_id: assignee,
          priority,
          due_at: dueAt ? new Date(dueAt).toISOString() : null,
        }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || `Task creation failed (${response.status}).`)
      setTitle('')
      setDescription('')
      setAssignee('')
      setPriority('normal')
      setDueAt('')
      setNotice('Task assigned successfully.')
      await loadTasks()
    } catch (err) {
      setError(err.message || 'Task creation failed.')
    } finally {
      setSaving(false)
    }
  }

  async function updateStatus(task, status) {
    setError('')
    setNotice('')
    try {
      const response = await authenticatedFetch(`/api/tasks/${encodeURIComponent(task.id)}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || `Status update failed (${response.status}).`)
      setTasks((current) => current.map((item) => item.id === task.id ? data : item))
      setNotice('Task status updated.')
    } catch (err) {
      setError(err.message || 'Status update failed.')
    }
  }

  if (isManager && !organizationLoading && !selectedOrganizationId) {
    return <section className="page-section"><h1>Tasks</h1><p>{requiresOrganizationSelection ? 'Select an organization above to manage its employee tasks.' : 'No active organization is available.'}</p></section>
  }

  return (
    <section className="page-section">
      <header className="page-header">
        <div><h1>Tasks</h1><p>{isManager ? 'Assign and track employee tasks within your authorized organization.' : 'Review your assigned tasks and update their progress.'}</p></div>
      </header>
      {error && <p role="alert" className="form-error">{error}</p>}
      {notice && <p role="status" className="form-success">{notice}</p>}

      {isManager && (
        <form onSubmit={createTask} className="form-card" style={{ display: 'grid', gap: '0.8rem', maxWidth: '720px', marginBottom: '1.5rem' }}>
          <h2>Assign a task</h2>
          <label>Task title<input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} /></label>
          <label>Description<textarea maxLength={10000} rows={3} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
          <label>Assign to<select required value={assignee} onChange={(event) => setAssignee(event.target.value)}>
            <option value="">Select an active employee</option>
            {assignees.map((employee) => <option key={employee.user_id} value={employee.user_id}>{employee.display_name || employee.user_id}</option>)}
          </select></label>
          <label>Priority<select value={priority} onChange={(event) => setPriority(event.target.value)}>
            <option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option>
          </select></label>
          <label>Due date<input type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} /></label>
          <div><button type="submit" disabled={saving || !assignee || !title.trim()}>{saving ? 'Assigning…' : 'Assign task'}</button></div>
        </form>
      )}

      <div className="workplace-summary-card" style={{ marginBottom: '1rem' }}>
        <strong>{pendingCount}</strong><span> Open tasks</span>
      </div>
      {loading ? <p>Loading tasks…</p> : tasks.length === 0 ? (
        <div className="empty-state"><strong>No tasks yet</strong><p>{isManager ? 'Tasks assigned in this organization will appear here.' : 'Tasks assigned to you will appear here.'}</p></div>
      ) : (
        <div style={{ display: 'grid', gap: '0.8rem' }}>
          {tasks.map((task) => (
            <article key={task.id} className="form-card" style={{ padding: '1rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', flexWrap: 'wrap' }}>
                <div><h2 style={{ marginTop: 0 }}>{task.title}</h2><p>{task.description || 'No description provided.'}</p></div>
                <span>{String(task.priority || 'normal').toUpperCase()}</span>
              </div>
              <p><strong>Status:</strong> {String(task.status).replace('_', ' ')} · <strong>Due:</strong> {formatDate(task.due_at)}</p>
              {isManager && <p><strong>Assigned to:</strong> {task.assigned_to_user_id}</p>}
              {!isManager && task.status !== 'completed' && task.status !== 'cancelled' && (
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  {task.status === 'pending' && <button type="button" onClick={() => updateStatus(task, 'in_progress')}>Start task</button>}
                  <button type="button" onClick={() => updateStatus(task, 'completed')}>Mark completed</button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
