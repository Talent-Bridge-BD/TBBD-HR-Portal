import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { authenticatedFetch } from '../utils/auth'

const STORAGE_KEY = 'tbbd.selectedOrganizationId'

const OrganizationContext = createContext(null)

function isAdministrator(auth) {
  return auth?.roles?.includes('Administrator')
}

function isOrganizationScopedRole(auth) {
  return (
    auth?.roles?.includes('HR Manager') ||
    auth?.roles?.some((role) =>
      ['Employer Manager', 'Employer.Manager'].includes(role),
    )
  )
}

export function OrganizationProvider({ auth, children }) {
  const administrator = isAdministrator(auth)
  const organizationScoped = isOrganizationScopedRole(auth)

  const [availableOrganizations, setAvailableOrganizations] = useState([])
  const [selectedOrganizationId, setSelectedOrganizationIdState] = useState(
    () => window.localStorage.getItem(STORAGE_KEY) || '',
  )
  const [organizationLoading, setOrganizationLoading] = useState(true)

  useEffect(() => {
    let mounted = true

    async function loadOrganizations() {
      if (!auth?.authenticated) {
        if (mounted) {
          setAvailableOrganizations([])
          setOrganizationLoading(false)
        }
        return
      }

      if (administrator) {
        try {
          const response = await authenticatedFetch('/api/administrator/organizations')

          if (!response.ok) {
            throw new Error(
              `Organization request failed: ${response.status}`,
            )
          }

          const data = await response.json()

          if (mounted) {
            setAvailableOrganizations(data?.organizations || [])
          }
        } catch (error) {
          console.error('Failed to load organizations:', error)

          if (mounted) {
            setAvailableOrganizations([])
          }
        } finally {
          if (mounted) {
            setOrganizationLoading(false)
          }
        }

        return
      }

      if (organizationScoped) {
        const organizationIds = Array.isArray(auth.organization_ids)
          ? auth.organization_ids
          : []

        try {
          const response = await authenticatedFetch('/api/organizations')

          if (!response.ok) {
            throw new Error(
              `Organization request failed: ${response.status}`,
            )
          }

          const data = await response.json()

          console.log("ORG MATCH DEBUG", {
          organizationIds,
          apiOrganizations: data?.organizations,
         })

          const organizations = (data?.organizations || []).filter(
            (organization) =>
              organizationIds.some(
                (id) =>
                  String(id).trim().toLowerCase() ===
                  String(organization.id).trim().toLowerCase(),
              ),
          )

           console.log("ORG FILTER RESULT", organizations)

          if (mounted) {

          console.log("ORG DEBUG", {
           auth,
            organizationIds,
            organizations,
       })

          setAvailableOrganizations(organizations)
          }
        } catch (error) {
          console.error('Failed to load organizations:', error)

          if (mounted) {
            setAvailableOrganizations([])
          }
        } finally {
          if (mounted) {
            setOrganizationLoading(false)
          }
        }

        return
      }

      if (mounted) {
        setAvailableOrganizations([])
        setOrganizationLoading(false)
      }
    }

    loadOrganizations()

    return () => {
      mounted = false
    }
  }, [auth, administrator, organizationScoped])

  useEffect(() => {
    if (organizationLoading) {
      return
    }

    if (!availableOrganizations.length) {
      setSelectedOrganizationIdState('')
      window.localStorage.removeItem(STORAGE_KEY)
      return
    }

    const savedOrganization = availableOrganizations.find(
      (organization) =>
        String(organization.id).trim().toLowerCase() ===
        String(selectedOrganizationId).trim().toLowerCase(),
    )

    if (savedOrganization) {
      if (savedOrganization.id !== selectedOrganizationId) {
        setSelectedOrganizationIdState(savedOrganization.id)
        window.localStorage.setItem(STORAGE_KEY, savedOrganization.id)
      }
      return
    }

    if (!administrator && availableOrganizations.length === 1) {
      setSelectedOrganizationIdState(availableOrganizations[0].id)
      window.localStorage.setItem(
        STORAGE_KEY,
        availableOrganizations[0].id,
      )
      return
    }

    setSelectedOrganizationIdState('')
    window.localStorage.removeItem(STORAGE_KEY)
  }, [
    administrator,
    availableOrganizations,
    organizationLoading,
    selectedOrganizationId,
  ])

  function setSelectedOrganizationId(organizationId) {
    const matchingOrganization = availableOrganizations.find(
      (organization) =>
        String(organization.id).trim().toLowerCase() ===
        String(organizationId).trim().toLowerCase(),
    )

    if (!matchingOrganization) {
      return
    }

    setSelectedOrganizationIdState(matchingOrganization.id)
    window.localStorage.setItem(STORAGE_KEY, matchingOrganization.id)
  }

  const selectedOrganization = useMemo(
    () =>
      availableOrganizations.find(
        (organization) =>
          String(organization.id).trim().toLowerCase() ===
          String(selectedOrganizationId).trim().toLowerCase(),
      ) || null,
    [availableOrganizations, selectedOrganizationId],
  )

  const requiresOrganizationSelection =
    !organizationLoading &&
    availableOrganizations.length > 0 &&
    !selectedOrganizationId

  const value = useMemo(
    () => ({
      availableOrganizations,
      selectedOrganizationId,
      selectedOrganization,
      organizationLoading,
      requiresOrganizationSelection,
      setSelectedOrganizationId,
    }),
    [
      availableOrganizations,
      selectedOrganizationId,
      selectedOrganization,
      organizationLoading,
      requiresOrganizationSelection,
    ],
  )

  return (
    <OrganizationContext.Provider value={value}>
      {children}
    </OrganizationContext.Provider>
  )
}

export function useOrganization() {
  const context = useContext(OrganizationContext)

  if (!context) {
    throw new Error(
      'useOrganization must be used inside OrganizationProvider',
    )
  }

  return context
}
