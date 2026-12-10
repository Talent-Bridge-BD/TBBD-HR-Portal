import '../styles/SignInLandingPage-v1-approved.css'
import workplaceHubBanner from '../assets/images/signin-landing-banner.jpeg'
import workplaceHubLogo from '../assets/branding/signin-landing-logo.png'

export default function WorkplaceHub({
  staffLoginUrl,
  employerLoginUrl,
  candidateLoginUrl,
  candidateRegistrationUrl,
  onCandidateSignIn,
  onCandidateRegister,
  onStaffSignIn,
  onEmployerSignIn,
  authStatus,
}) {
  const hubCards = [
    {
      id: 'candidate-access',
      title: 'Candidate Sign In',
      label: 'For Job Seekers',
      description: 'Sign in to access your candidate profile and recruitment journey.',
      cta: 'Candidate Sign In',
      href: candidateLoginUrl,
      icon: 'candidate',
      theme: 'blue',
    },
    {
      id: 'registration-access',
      title: 'New Candidate Registration',
      label: 'New Candidates',
      description: 'Create your recruitment profile and get started.',
      cta: 'Register as a Candidate',
      href: candidateRegistrationUrl,
      icon: 'register',
      theme: 'green',
    },
    {
      id: 'employer-access',
      title: 'Employer Access Request & Sign In',
      label: 'For Employers',
      description: 'Request employer access and workforce services.',
      href: '/employer-access-request',
      icon: 'employer',
      theme: 'purple',
    },
    {
      id: 'staff-access',
      title: 'Staff & Administrator Sign In',
      label: 'Authorized Personnel',
      description: 'Microsoft work account sign in.',
      cta: 'Sign in with Microsoft',
      href: staffLoginUrl,
      icon: 'staff',
      theme: 'orange',
    },
  ]

  const handleLocalSignIn = (event, handler) => {
    if (import.meta.env.DEV && handler) {
      event.preventDefault()
      handler()
    }
  }

  return (
    <div className="workplace-hub-shell">
      <header className="workplace-hub-header">
        <a className="workplace-hub-brand" href="/" aria-label="Talent Bridge BD home">
          <img src={workplaceHubLogo} alt="Talent Bridge BD" />
          <span className="workplace-hub-brand-copy">
            <strong>TALENT BRIDGE BD</strong>
            <small>Connecting Talent • Building Tomorrow</small>
          </span>
        </a>
        <nav className="workplace-hub-nav" aria-label="Main navigation">
          <a href="#candidate-access">Candidates</a>
          <a href="#employer-access">Employers</a>
          <a href="#about-tbbd">About TBBD</a>
        </nav>
      </header>

      <main className="workplace-hub-main">
        <section className="workplace-hub-hero" aria-labelledby="workplace-hub-title">
          <img className="workplace-hub-hero-image" src={workplaceHubBanner} alt="" />
          <div className="workplace-hub-hero-overlay">
            <h1 id="workplace-hub-title">Welcome to the TBBD Workplace Hub</h1>
            <h2>
              <span className="workplace-hub-hero-subtitle-primary">Talent, Employers and HR Operations</span>
              <span className="workplace-hub-hero-subtitle-secondary">All in One Place</span>
            </h2>
            <span className="workplace-hub-hero-accent" />
            
          </div>
        </section>

        <section className="workplace-hub-access" aria-label="Workplace access options">
          <div className="workplace-hub-grid">
            {hubCards.map((card) => {
              const isEmployerCard = card.id === 'employer-access'
              const CardWrapper = isEmployerCard ? 'div' : 'a'

              return (
                <CardWrapper
                  key={card.id}
                  id={card.id}
                  href={isEmployerCard ? undefined : card.href}
                  onClick={(event) => {
                    if (card.id === 'candidate-access') {
                      handleLocalSignIn(event, onCandidateSignIn)
                    } else if (card.id === 'registration-access') {
                      handleLocalSignIn(event, onCandidateRegister)
                    } else if (card.id === 'staff-access') {
                      handleLocalSignIn(event, onStaffSignIn)
                    }
                  }}
                  className={`workplace-hub-card workplace-hub-card--${card.theme}`}
                >
                    <span className={`workplace-hub-card-icon workplace-hub-icon-${card.icon}`} aria-hidden="true">
                      <svg viewBox="0 0 64 64" fill="none">
    {card.icon === 'candidate' && (
      <>
        <circle cx="32" cy="21" r="11" fill="currentColor" />
        <path
          d="M12 55c0-12 8-19 20-19s20 7 20 19v2H12z"
          fill="currentColor"
        />
      </>
    )}
    {card.icon === 'register' && (
      <path
        d="M32 12v40M12 32h40"
        fill="none"
        stroke="currentColor"
        strokeWidth="9"
        strokeLinecap="round"
      />
    )}
    {card.icon === 'employer' && (
      <>
        <rect
          x="9"
          y="22"
          width="46"
          height="31"
          rx="5"
          fill="none"
          stroke="currentColor"
          strokeWidth="5"
        />
        <path
          d="M23 22v-7h18v7M9 34c13 8 33 8 46 0M28 34h8"
          fill="none"
          stroke="currentColor"
          strokeWidth="5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </>
    )}
    {card.icon === 'staff' && (
      <>
        <rect x="4" y="4" width="26" height="26" fill="#F25022" />
        <rect x="34" y="4" width="26" height="26" fill="#7FBA00" />
        <rect x="4" y="34" width="26" height="26" fill="#00A4EF" />
        <rect x="34" y="34" width="26" height="26" fill="#FFB900" />
      </>
    )}
  </svg>
                    </span>
                  <span className="workplace-hub-card-divider" />

                  {isEmployerCard ? (
                    <div className="workplace-hub-card-main">
                      <div className="workplace-hub-card-content">
                        <strong className="workplace-hub-card-title">{card.title}</strong>
                        <span className="workplace-hub-label">{card.label}</span>
                        <span className="workplace-hub-card-description">{card.description}</span>
                      </div>
                      <div className="workplace-hub-card-actions">
                        <a
                          className="workplace-hub-card-cta"
                          href={employerLoginUrl}
                        >
                          Employer Sign In <span aria-hidden="true">→</span>
                        </a>
                        <a className="workplace-hub-card-cta" href={card.href}>
                          Request Access <span aria-hidden="true">→</span>
                        </a>
                      </div>
                    </div>
                  ) : (
                    <>
                      <span className="workplace-hub-card-content">
                        <strong className="workplace-hub-card-title">{card.title}</strong>
                        <span className="workplace-hub-label">{card.label}</span>
                        <span className="workplace-hub-card-description">{card.description}</span>
                      </span>
                      <span className="workplace-hub-card-cta">
                        {card.cta} <span aria-hidden="true">→</span>
                      </span>
                    </>
                  )}
                </CardWrapper>
              )
            })}
          </div>
        </section>

        <p className="workplace-hub-notice" id="about-tbbd">
          {authStatus || 'Access is granted based on assigned permissions.'}
        </p>
      </main>
    </div>
  )
}
