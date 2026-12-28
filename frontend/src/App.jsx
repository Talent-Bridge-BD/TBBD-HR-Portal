import { useEffect, useState } from 'react'

import Header from './components/Header'
import Sidebar from './components/Sidebar'
import WorkplaceHub from '../../applications/signin-landing-page/SignInLandingPage-v1-approved'

import Dashboard from './pages/Dashboard'
import Tasks from './pages/Tasks'
import MyProfile from './pages/MyProfile'
import Leave from './pages/Leave'
import Attendance from './pages/Attendance'
import Applications from './pages/Applications'
import Schedule from './pages/Schedule'
import WorkplaceAssistantPage from './pages/WorkplaceAssistantPage'
import PlatformPlaceholder from './pages/PlatformPlaceholder'
import AdministrationEmployers from './pages/AdministrationEmployers'
import EmployerAccessRequests from './pages/EmployerAccessRequests'
import UserManagement from './pages/UserManagement'
import OrganizationManagement from './pages/OrganizationManagement'
import RolesManagement from './pages/RolesManagement'
import SystemConfiguration from './pages/SystemConfiguration'
import SystemActivity from './pages/SystemActivity'
import AdministratorNotifications from './pages/AdministratorNotifications'
import WorkplaceNotifications from './pages/WorkplaceNotifications'
import EmployerDashboard from './pages/EmployerDashboard'
import EmployerOrganization from './pages/EmployerOrganization'
import EmployerJobRequests from './pages/EmployerJobRequests'
import EmployerJobOpenings from './pages/EmployerJobOpenings'
import EmployerApplications from './pages/EmployerApplications'
import Hiring from './pages/Hiring'
import CandidateDashboard from './pages/CandidateDashboard'
import CandidateMyProfile from './pages/CandidateMyProfile'
import CandidateApprovals from './pages/CandidateApprovals'
import CandidateMyApplications from './pages/CandidateMyApplications'
import CandidateAvailableJobs from './pages/CandidateAvailableJobs'
import Jobs from './pages/Jobs'
import RecruitmentCandidates from './pages/RecruitmentCandidates'
import RecruitmentApplications from './pages/RecruitmentApplications'
import RecruitmentScreening from './pages/RecruitmentScreening'
import RecruitmentInterviews from './pages/RecruitmentInterviews'
import RecruitmentTradeTests from './pages/RecruitmentTradeTests'
import EmployerInterviewsTests from './pages/EmployerInterviewsTests'
import RecruitmentMedical from './pages/RecruitmentMedical'
import RecruitmentVisaProcessing from './pages/RecruitmentVisaProcessing'
import RecruitmentTicketing from './pages/RecruitmentTicketing'
import RecruitmentDeployment from './pages/RecruitmentDeployment'
import RecruitmentOnboarding from './pages/RecruitmentOnboarding'
import CandidateInterviews from './pages/CandidateInterviews'
import CandidateDocuments from './pages/CandidateDocuments'
import CandidateNotifications from './pages/CandidateNotifications'
import CandidateOffers from './pages/CandidateOffers'
import EmployerNotifications from './pages/EmployerNotifications'
import CandidateHelpSupport from './pages/CandidateHelpSupport'
import { getCurrentUser, initializeMsal, signIn, initializeCandidateMsal, getCandidateCurrentUser, candidateSignIn, candidateRegister } from './utils/auth'
import { OrganizationProvider } from './context/OrganizationContext'
import OrganizationSelector from './components/OrganizationSelector'
import EmployerAccessRequest from './pages/EmployerAccessRequest'

const placeholderPages = {}

const STAFF_LOGIN_URL = '/.auth/login/aad?post_login_redirect_uri=%2F%3Fportal%3D1'

const EMPLOYER_LOGIN_URL =
  'https://employer.talentbridgebd.com/.auth/login/TBBDEmployerExternalID'
const CANDIDATE_LOGIN_URL = '/.auth/login/TBBDCandidateExternalID?post_login_redirect_uri=%2F%3FauthMode%3Dcandidate'

const CANDIDATE_REGISTRATION_URL = '/.auth/login/TBBDCandidateExternalID?prompt=create&post_login_redirect_uri=%2F%3FauthMode%3Dcandidate%26registration%3D1'

const PORTAL_ROLES = [
  'Administrator',
  'HR Manager',
  'Employee',
  'Employer Manager',
  'Employer.Manager',
  'Employer',
  'Candidate',
]

export default function App() {
  const searchParams = new URLSearchParams(window.location.search)

  const isEmployerAccessRequest =
    window.location.pathname === '/employer-access-request' ||
    searchParams.get('page') === 'employer-access-request'

  const isCandidateMode = searchParams.get('authMode') === 'candidate'

  const [activePage, setActivePage] = useState('Dashboard')
  const [auth, setAuth] = useState(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [authError, setAuthError] = useState('')


  useEffect(() => {
    let mounted = true

    Promise.resolve(
      isCandidateMode
        ? initializeCandidateMsal()
        : (import.meta.env.DEV ? initializeMsal() : undefined)
    )
      .then(() =>
        isCandidateMode
          ? getCandidateCurrentUser()
          : getCurrentUser()
      )
      .then((data) => {
        if (!mounted) return

        const roles = Array.isArray(data?.roles) ? data.roles : []

        // Keep authenticated non-candidate accounts out of candidate mode.
        if (isCandidateMode && data?.authenticated && !roles.includes('Candidate')) {
          const nextUrl = new URL(window.location.href)
          nextUrl.searchParams.delete('authMode')
          window.location.replace(`${nextUrl.pathname}${nextUrl.search}${nextUrl.hash}`)
          return
        }

        setAuth(data)

        if (roles.includes('Candidate')) {
          setActivePage('Candidate Dashboard')
        } else if (
          roles.includes('Employer Manager') ||
          roles.includes('Employer.Manager') ||
          roles.includes('Employer')
        ) {
          setActivePage('Employer Dashboard')
        } else {
          setActivePage('Dashboard')
        }
      })
      .catch((error) => {
        console.error('Failed to load current user:', error)

        if (mounted) {
          setAuthError(
            error?.message || 'Unable to verify your sign-in. Please try again.'
          )
        }
      })
      .finally(() => {
        if (mounted) {
          setAuthLoading(false)
        }
      })

    return () => {
      mounted = false
    }
  }, [])

  if (isEmployerAccessRequest) {
    return <EmployerAccessRequest />
  }

  if (authLoading) {
    return (
      <div className="app-shell">
        <main className="main-content">
          <p>Verifying your sign-in...</p>
        </main>
      </div>
    )
  }

  if (authError) {
    return (
      <div className="app-shell">
        <main className="main-content">
          <div className="empty-state" role="alert">
            <h2>Unable to verify your sign-in</h2>
            <p>{authError}</p>
            <button
              type="button"
              onClick={() => window.location.reload()}
            >
              Try Again
            </button>
          </div>
        </main>
      </div>
    )
  }

  if (!auth?.authenticated && !isCandidateMode) {
    return (
      <WorkplaceHub
        staffLoginUrl={STAFF_LOGIN_URL}
        employerLoginUrl={EMPLOYER_LOGIN_URL}
        candidateLoginUrl={CANDIDATE_LOGIN_URL}
        candidateRegistrationUrl={CANDIDATE_REGISTRATION_URL}
        onCandidateSignIn={() => {
          candidateSignIn().catch((error) => {
            console.error('Candidate sign-in failed:', error)
            setAuthError(error?.message || 'Candidate sign-in failed.')
          })
        }}
        onCandidateRegister={() => {
          candidateRegister().catch((error) => {
            console.error('Candidate registration failed:', error)
            setAuthError(error?.message || 'Candidate registration failed.')
          })
        }}
        onStaffSignIn={() => {
          signIn().catch((error) => {
            console.error('Local Microsoft sign-in failed:', error)
            setAuthError(error?.message || 'Unable to start Microsoft sign-in.')
          })
        }}
      />
    )
  }

  if (!auth?.authenticated && isCandidateMode) {
    return (
      <div className="app-shell">
        <main className="main-content">
          <div className="empty-state">
            <section
              className="candidate-landing"
              aria-label="Candidate portal access"
            >
              <header className="candidate-brand">
                <div className="candidate-brand-mark" aria-hidden="true">
                  TB
                </div>
                <div className="candidate-brand-copy">
                  <strong>TALENT BRIDGE BD</strong>
                  <span>Candidate Portal</span>
                </div>
              </header>

              <section className="candidate-access-card">
                <h1>Candidate Portal</h1>
                <p>
                  Sign in or continue to candidate registration.
                </p>

                <div className="candidate-unified-actions">
                  <a
                    className="candidate-action candidate-action-signin"
                    href={CANDIDATE_LOGIN_URL}
                    onClick={(event) => {
                      if (import.meta.env.DEV) {
                        event.preventDefault()
                        candidateSignIn().catch((error) => {
                          console.error('Candidate sign-in failed:', error)
                          setAuthError(error?.message || 'Candidate sign-in failed.')
                        })
                      }
                    }}
                  >
                    Candidate Sign In
                  </a>

                  <a
                    className="candidate-action candidate-action-register"
                    href={CANDIDATE_REGISTRATION_URL}
                    onClick={(event) => {
                      if (import.meta.env.DEV) {
                        event.preventDefault()
                        candidateRegister().catch((error) => {
                          console.error('Candidate registration failed:', error)
                          setAuthError(error?.message || 'Candidate registration failed.')
                        })
                      }
                    }}
                  >
                    New Candidate Registration
                  </a>
                </div>

                <p>
                  <a href="/employer-access-request">
                    Employer Access Request
                  </a>
                </p>
              </section>

              <footer className="candidate-welcome-footer">
                <p>Talent Bridge BD — Secure candidate access</p>
              </footer>
            </section>
          </div>
        </main>
      </div>
    )
  }

  const roles = Array.isArray(auth?.roles) ? auth.roles : []

  const hasPortalRole = roles.some((role) => PORTAL_ROLES.includes(role))

  if (!hasPortalRole) {
    return (
      <div className="app-shell">
        <main className="main-content">
          <div className="empty-state">
            <strong>Access not assigned</strong>
            <p>
              Your account does not have a recognized TBBD Portal role.
              Please contact your administrator.
            </p>
          </div>
        </main>
      </div>
    )
  }

  const isCandidate = roles.includes('Candidate')
  const isOrdinaryEmployer =
    roles.includes('Employer') &&
    !roles.some((role) =>
      ['Employer Manager', 'Employer.Manager', 'HR Manager', 'Administrator'].includes(role),
    )
  const ordinaryEmployerPages = new Set([
    'Employer Dashboard',
    'Employer My Organization',
    'Employer Job Requests',
    'Employer Job Openings',
    'Employer Notifications',
  ])
  const effectiveActivePage =
    isOrdinaryEmployer && !ordinaryEmployerPages.has(activePage)
      ? 'Employer Dashboard'
      : activePage

  const pages = {
    Dashboard: isCandidate ? (
      <CandidateDashboard onNavigate={setActivePage} />
    ) : (
      <Dashboard auth={auth} onNavigate={setActivePage} />
    ),

    Tasks: <Tasks auth={auth} />,

    'My Profile': isCandidate ? (
      <CandidateMyProfile />
    ) : (
      <MyProfile auth={auth} />
    ),

    Leave: <Leave />,
    Attendance: <Attendance />,
    Applications: <Applications />,
    Schedule: <Schedule />,
    'Workplace Assistant': <WorkplaceAssistantPage auth={auth} />,
    'Administration Employers': <AdministrationEmployers auth={auth} />,
    'Employer Access Requests': <EmployerAccessRequests />,
    'Candidate Approvals': <CandidateApprovals />,
    'employer-access-requests': <EmployerAccessRequests />,
    'candidate-approvals': <CandidateApprovals />,
    organizations: <OrganizationManagement onNavigate={setActivePage} />,
    users: <UserManagement auth={auth} />,
    roles: <RolesManagement />,
    notifications: <AdministratorNotifications />,
    'Notifications': <WorkplaceNotifications />,
    settings: <SystemConfiguration />,
    activity: <SystemActivity />,

    'Employer Dashboard': (
      <EmployerDashboard auth={auth} onNavigate={setActivePage} />
    ),
    'Employer My Organization': <EmployerOrganization auth={auth} />,
    'Employer Job Requests': <EmployerJobRequests auth={auth} />,
    'Employer Job Openings': <EmployerJobOpenings auth={auth} />,
        'Employer Applications': <EmployerApplications auth={auth} />,
    'Employer Candidates': <RecruitmentCandidates auth={auth} />,
    'Employer Interviews / Tests': <EmployerInterviewsTests auth={auth} />,
    'Employer Hiring': <Hiring auth={auth} />,
    'Employer Notifications': <EmployerNotifications />,

    'Candidate Dashboard': (
      <CandidateDashboard onNavigate={setActivePage} />
    ),
    'Candidate My Profile': <CandidateMyProfile />,
    'Candidate My Applications': <CandidateMyApplications />,
    'Candidate Available Jobs': <CandidateAvailableJobs />,
    'Candidate Interviews': <CandidateInterviews />,
    'Candidate Documents': <CandidateDocuments />,
    'Candidate My Offers': <CandidateOffers />,
    'Candidate Notifications': <CandidateNotifications />,
    'Candidate Help & Support': <CandidateHelpSupport />,

    'Recruitment Jobs': <Jobs auth={auth} />,
    'Recruitment Candidates': <RecruitmentCandidates auth={auth} />,
    'Recruitment Applications': <RecruitmentApplications auth={auth} />,
    'Recruitment Screening': <RecruitmentScreening auth={auth} />,
    'Recruitment Interviews': <RecruitmentInterviews auth={auth} />,
    'Recruitment Trade Tests': <RecruitmentTradeTests auth={auth} />,
    'Recruitment Medical': <RecruitmentMedical auth={auth} />,
    'Recruitment Visa Processing': <RecruitmentVisaProcessing auth={auth} />,
    'Recruitment Ticketing': <RecruitmentTicketing auth={auth} />,
    'Recruitment Deployment': <RecruitmentDeployment auth={auth} />,
    'Recruitment Onboarding': <RecruitmentOnboarding auth={auth} />,
  }

  Object.entries(placeholderPages).forEach(([page, config]) => {
    pages[page] = <PlatformPlaceholder {...config} />
  })

  return (
    <OrganizationProvider auth={auth}>
      <div className="app-shell">
        <Header auth={auth} />

        <div className="app-body">
          <Sidebar
            activePage={effectiveActivePage}
            onNavigate={setActivePage}
            auth={auth}
          />

          <main className="main-content">
            <OrganizationSelector />
            {pages[effectiveActivePage] || (
              <PlatformPlaceholder
                area="TBBD PLATFORM"
                title="Page Not Found"
                description="The requested platform area could not be found."
              />
            )}
          </main>
        </div>
      </div>
    </OrganizationProvider>
  )
}
