import { useCallback, useEffect, useMemo, useState } from 'react'
import { authenticatedFetch } from '../utils/auth'
import { useOrganization } from '../context/OrganizationContext'
import './Tasks.css'

function formatDate(value) {
  if (!value) return 'No due date'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? 'No due date'
    : date.toLocaleString()
}

function isOverdue(task) {
  if (!task.due_at || ['completed', 'cancelled'].includes(task.status)) {
    return false
  }

  const due = new Date(task.due_at)
  return !Number.isNaN(due.getTime()) && due.getTime() < Date.now()
}

function statusLabel(status) {
  return String(status || 'pending')
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function priorityLabel(priority) {
  return String(priority || 'normal').toUpperCase()
}

export default function Tasks({ auth }) {
  const roles = Array.isArray(auth?.roles) ? auth.roles : []
  const isManager =
    roles.includes('HR Manager') || roles.includes('Administrator')

  const {
    selectedOrganizationId,
    organizationLoading,
    requiresOrganizationSelection,
  } = useOrganization()

  const [tasks, setTasks] = useState([])
  const [assignees, setAssignees] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [updatingTaskId, setUpdatingTaskId] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [assignee, setAssignee] = useState('')
  const [priority, setPriority] = useState('normal')
  const [dueAt, setDueAt] = useState('')

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [priorityFilter, setPriorityFilter] = useState('all')

  const loadTasks = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const response = await authenticatedFetch('/api/tasks')

      if (!response.ok) {
        throw new Error(`Unable to load tasks (${response.status}).`)
      }

      const data = await response.json()
      const visible = Array.isArray(data) ? data : []

      setTasks(
        isManager && selectedOrganizationId
          ? visible.filter(
              (task) =>
                String(task.organization_id).toLowerCase() ===
                String(selectedOrganizationId).toLowerCase(),
            )
          : visible,
      )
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
  }, [
    isManager,
    organizationLoading,
    selectedOrganizationId,
    loadTasks,
  ])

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
          `/api/tasks/assignees?organization_id=${encodeURIComponent(selectedOrganizationId)}`,
        )

        if (!response.ok) {
          throw new Error(`Unable to load employees (${response.status}).`)
        }

        const data = await response.json()

        if (active) {
          const employees = Array.isArray(data) ? data : []
          setAssignees(employees)
          setAssignee((current) =>
            employees.some((item) => item.user_id === current)
              ? current
              : '',
          )
        }
      } catch (err) {
        if (active) {
          setError(err.message || 'Unable to load employees.')
        }
      }
    }

    loadAssignees()

    return () => {
      active = false
    }
  }, [isManager, selectedOrganizationId])

  const assigneeNames = useMemo(
    () =>
      new Map(
        assignees.map((employee) => [
          String(employee.user_id),
          employee.display_name || employee.user_id,
        ]),
      ),
    [assignees],
  )

  const counts = useMemo(() => {
    const open = tasks.filter(
      (task) => !['completed', 'cancelled'].includes(task.status),
    )

    return {
      total: tasks.length,
      pending: tasks.filter((task) => task.status === 'pending').length,
      progress: tasks.filter((task) => task.status === 'in_progress').length,
      overdue: open.filter(isOverdue).length,
      completed: tasks.filter((task) => task.status === 'completed').length,
    }
  }, [tasks])

  const filteredTasks = useMemo(() => {
    const query = search.trim().toLowerCase()

    return tasks.filter((task) => {
      const employeeName =
        assigneeNames.get(String(task.assigned_to_user_id)) ||
        task.assigned_to_user_id ||
        ''

      const matchesSearch =
        !query ||
        [
          task.title,
          task.description,
          employeeName,
          task.assigned_to_user_id,
        ].some((value) => String(value || '').toLowerCase().includes(query))

      const matchesStatus =
        statusFilter === 'all' || task.status === statusFilter

      const matchesPriority =
        priorityFilter === 'all' ||
        (task.priority || 'normal') === priorityFilter

      return matchesSearch && matchesStatus && matchesPriority
    })
  }, [tasks, search, statusFilter, priorityFilter, assigneeNames])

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

      if (!response.ok) {
        throw new Error(
          data.detail || `Task creation failed (${response.status}).`,
        )
      }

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
    setUpdatingTaskId(task.id)

    try {
      const response = await authenticatedFetch(
        `/api/tasks/${encodeURIComponent(task.id)}/status`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ status }),
        },
      )

      const data = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(
          data.detail || `Status update failed (${response.status}).`,
        )
      }

      setTasks((current) =>
        current.map((item) => (item.id === task.id ? data : item)),
      )
      setNotice('Task status updated.')
    } catch (err) {
      setError(err.message || 'Status update failed.')
    } finally {
      setUpdatingTaskId(null)
    }
  }

  if (isManager && !organizationLoading && !selectedOrganizationId) {
    return (
      <section className="tasks-page">
        <header className="tasks-header">
          <div>
            <span className="tasks-eyebrow">WORK MANAGEMENT</span>
            <h1>Task Management</h1>
            <p>Assign and track employee tasks.</p>
          </div>
        </header>

        <div className="tasks-empty-state">
          <h2>Organization selection required</h2>
          <p>
            {requiresOrganizationSelection
              ? 'Select an organization above to manage its employee tasks.'
              : 'No active organization is available.'}
          </p>
        </div>
      </section>
    )
  }

  return (
    <section className="tasks-page">
      <header className="tasks-header">
        <div>
          <span className="tasks-eyebrow">WORK MANAGEMENT</span>
          <h1>{isManager ? 'Task Management' : 'My Tasks'}</h1>
          <p>
            {isManager
              ? 'Assign work, monitor progress and keep your team on track.'
              : 'Review your assigned work and update your progress.'}
          </p>
        </div>

        <div className="tasks-header-meta">
          <span className="tasks-live-indicator" />
          Live task overview
        </div>
      </header>

      {error && (
        <div className="tasks-alert tasks-alert-error" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setError('')}>
            Dismiss
          </button>
        </div>
      )}

      {notice && (
        <div className="tasks-alert tasks-alert-success" role="status">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice('')}>
            Dismiss
          </button>
        </div>
      )}

      <div className="tasks-summary-grid">
        <article className="tasks-stat-card tasks-stat-total">
          <span className="tasks-stat-label">Total tasks</span>
          <strong>{counts.total}</strong>
          <span className="tasks-stat-caption">All assigned tasks</span>
        </article>

        <article className="tasks-stat-card tasks-stat-pending">
          <span className="tasks-stat-label">Pending</span>
          <strong>{counts.pending}</strong>
          <span className="tasks-stat-caption">Waiting to start</span>
        </article>

        <article className="tasks-stat-card tasks-stat-progress">
          <span className="tasks-stat-label">In progress</span>
          <strong>{counts.progress}</strong>
          <span className="tasks-stat-caption">Currently active</span>
        </article>

        <article className="tasks-stat-card tasks-stat-overdue">
          <span className="tasks-stat-label">Overdue</span>
          <strong>{counts.overdue}</strong>
          <span className="tasks-stat-caption">Past due date and open</span>
        </article>

        <article className="tasks-stat-card tasks-stat-completed">
          <span className="tasks-stat-label">Completed</span>
          <strong>{counts.completed}</strong>
          <span className="tasks-stat-caption">Successfully finished</span>
        </article>
      </div>

      {isManager && (
        <section className="tasks-panel tasks-create-panel">
          <div className="tasks-panel-heading">
            <div>
              <span className="tasks-section-kicker">NEW ASSIGNMENT</span>
              <h2>Assign a task</h2>
              <p>Create an assignment for an active employee.</p>
            </div>
          </div>

          <form onSubmit={createTask} className="tasks-form">
            <div className="tasks-form-main">
              <label className="tasks-field tasks-field-wide">
                <span>Task title <b>*</b></span>
                <input
                  required
                  maxLength={200}
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  placeholder="e.g. Complete employee onboarding"
                />
              </label>

              <label className="tasks-field tasks-field-wide">
                <span>Description</span>
                <textarea
                  maxLength={10000}
                  rows={3}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="Add instructions or details for the employee..."
                />
              </label>

              <label className="tasks-field">
                <span>Assign to <b>*</b></span>
                <select
                  required
                  value={assignee}
                  onChange={(event) => setAssignee(event.target.value)}
                >
                  <option value="">Select an active employee</option>
                  {assignees.map((employee) => (
                    <option
                      key={employee.user_id}
                      value={employee.user_id}
                    >
                      {employee.display_name || employee.user_id}
                    </option>
                  ))}
                </select>
              </label>

              <label className="tasks-field">
                <span>Priority</span>
                <select
                  value={priority}
                  onChange={(event) => setPriority(event.target.value)}
                >
                  <option value="low">Low</option>
                  <option value="normal">Normal</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
              </label>

              <label className="tasks-field">
                <span>Due date</span>
                <input
                  type="datetime-local"
                  value={dueAt}
                  onChange={(event) => setDueAt(event.target.value)}
                />
              </label>
            </div>

            <div className="tasks-form-footer">
              <span>Fields marked * are required.</span>
              <button
                type="submit"
                className="tasks-primary-button"
                disabled={saving || !assignee || !title.trim()}
              >
                {saving ? 'Assigning task…' : 'Assign task'}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="tasks-panel tasks-list-panel">
        <div className="tasks-panel-heading tasks-list-heading">
          <div>
            <span className="tasks-section-kicker">
              {isManager ? 'TEAM WORKLOAD' : 'YOUR WORKLOAD'}
            </span>
            <h2>{isManager ? 'All tasks' : 'Assigned to me'}</h2>
            <p>
              {loading
                ? 'Loading task records...'
                : `${filteredTasks.length} of ${tasks.length} tasks shown`}
            </p>
          </div>

          <button
            type="button"
            className="tasks-secondary-button"
            onClick={loadTasks}
            disabled={loading}
          >
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>

        <div className="tasks-toolbar">
          <label className="tasks-search">
            <span className="tasks-visually-hidden">Search tasks</span>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search tasks..."
            />
          </label>

          <label className="tasks-filter">
            <span className="tasks-visually-hidden">Filter by status</span>
            <select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
            >
              <option value="all">All statuses</option>
              <option value="pending">Pending</option>
              <option value="in_progress">In progress</option>
              <option value="completed">Completed</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </label>

          <label className="tasks-filter">
            <span className="tasks-visually-hidden">Filter by priority</span>
            <select
              value={priorityFilter}
              onChange={(event) => setPriorityFilter(event.target.value)}
            >
              <option value="all">All priorities</option>
              <option value="low">Low</option>
              <option value="normal">Normal</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
          </label>
        </div>

        {loading ? (
          <div className="tasks-loading" role="status">
            <span className="tasks-loading-dot" />
            Loading tasks...
          </div>
        ) : tasks.length === 0 ? (
          <div className="tasks-empty-state">
            <h3>No tasks yet</h3>
            <p>
              {isManager
                ? 'Tasks assigned in this organization will appear here.'
                : 'Tasks assigned to you will appear here.'}
            </p>
          </div>
        ) : filteredTasks.length === 0 ? (
          <div className="tasks-empty-state">
            <h3>No matching tasks</h3>
            <p>Try changing your search or filters.</p>
            <button
              type="button"
              className="tasks-secondary-button"
              onClick={() => {
                setSearch('')
                setStatusFilter('all')
                setPriorityFilter('all')
              }}
            >
              Clear filters
            </button>
          </div>
        ) : isManager ? (
          <div className="tasks-table-wrap">
            <table className="tasks-table">
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Assigned to</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Due date</th>
                </tr>
              </thead>
              <tbody>
                {filteredTasks.map((task) => {
                  const employeeName =
                    assigneeNames.get(String(task.assigned_to_user_id)) ||
                    task.assigned_to_user_id ||
                    'Unknown employee'

                  return (
                    <tr key={task.id}>
                      <td>
                        <div className="tasks-table-title">
                          <strong>{task.title}</strong>
                          <span>
                            {task.description || 'No description provided.'}
                          </span>
                        </div>
                      </td>
                      <td>
                        <span className="tasks-assignee-name">
                          {employeeName}
                        </span>
                      </td>
                      <td>
                        <span
                          className={`tasks-priority-badge tasks-priority-${task.priority || 'normal'}`}
                        >
                          {priorityLabel(task.priority)}
                        </span>
                      </td>
                      <td>
                        <span
                          className={`tasks-status-badge tasks-status-${task.status || 'pending'}`}
                        >
                          {statusLabel(task.status)}
                        </span>
                      </td>
                      <td>
                        <span
                          className={
                            isOverdue(task)
                              ? 'tasks-due-date tasks-due-overdue'
                              : 'tasks-due-date'
                          }
                        >
                          {formatDate(task.due_at)}
                          {isOverdue(task) && (
                            <small>Overdue</small>
                          )}
                        </span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="tasks-employee-list">
            {filteredTasks.map((task) => (
              <article className="tasks-employee-card" key={task.id}>
                <div className="tasks-employee-card-top">
                  <div className="tasks-employee-title">
                    <h3>{task.title}</h3>
                    <p>
                      {task.description || 'No description provided.'}
                    </p>
                  </div>

                  <span
                    className={`tasks-priority-badge tasks-priority-${task.priority || 'normal'}`}
                  >
                    {priorityLabel(task.priority)}
                  </span>
                </div>

                <div className="tasks-employee-meta">
                  <span
                    className={`tasks-status-badge tasks-status-${task.status || 'pending'}`}
                  >
                    {statusLabel(task.status)}
                  </span>

                  <span
                    className={
                      isOverdue(task)
                        ? 'tasks-due-date tasks-due-overdue'
                        : 'tasks-due-date'
                    }
                  >
                    Due: {formatDate(task.due_at)}
                    {isOverdue(task) && <small>Overdue</small>}
                  </span>
                </div>

                {!['completed', 'cancelled'].includes(task.status) && (
                  <div className="tasks-employee-actions">
                    {task.status === 'pending' && (
                      <button
                        type="button"
                        className="tasks-secondary-button"
                        disabled={updatingTaskId === task.id}
                        onClick={() => updateStatus(task, 'in_progress')}
                      >
                        {updatingTaskId === task.id
                          ? 'Updating…'
                          : 'Start task'}
                      </button>
                    )}

                    <button
                      type="button"
                      className="tasks-primary-button"
                      disabled={updatingTaskId === task.id}
                      onClick={() => updateStatus(task, 'completed')}
                    >
                      {updatingTaskId === task.id
                        ? 'Updating…'
                        : 'Mark completed'}
                    </button>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </section>
  )
}
