import logo from '../assets/branding/talent-bridge-bd-logo.png'
import workplaceHubBanner from '../assets/images/hubbanner.jpeg'

export default function WorkplaceHub({
  staffLoginUrl,
  employerLoginUrl,
  candidateLoginUrl,
  candidateRegistrationUrl,
  onCandidateSignIn,
  onCandidateRegister,
  onStaffSignIn,
}) {
  const hubCards = [
    {
      id: 'candidate-access',
      title: 'Candidate Sign In',
      label: 'For Job Seekers',
      description: 'Sign in to access your candidate profile and recruitment journey.',
      cta: 'Candidate Sign In',
      icon: 'candidate',
      theme: 'blue',
      href: candidateLoginUrl,
    },
    {
      id: 'registration-access',
      title: 'New Candidate Registration',
      label: 'New Candidates',
      description: 'Create your profile and begin your recruitment journey.',
      cta: 'Register Candidate',
      icon: 'plus',
      theme: 'green',
      href: candidateRegistrationUrl,
    },
    {
      id: 'employer-access',
      title: 'Employer Access Request',
      label: 'For Employers',
      description: 'Manage job postings, candidate reviews, and workforce access.',
      cta: 'Request Access',
      icon: 'briefcase',
      theme: 'purple',
      href: '/employer-access-request',
    },
    {
      id: 'staff-access',
      title: 'Staff & Administrator Sign In',
      label: 'Authorized Personnel',
      description: 'Sign in with your Microsoft work account.',
      cta: 'Sign in with Microsoft',
      icon: 'logo',
      theme: 'orange',
      href: staffLoginUrl,
    },
  ]

  const handleCardClick = (event, card) => {
    if (!import.meta.env.DEV) return

    if (card.id === 'candidate-access') {
      event.preventDefault()
      onCandidateSignIn?.()
    } else if (card.id === 'registration-access') {
      event.preventDefault()
      onCandidateRegister?.()
    } else if (card.id === 'staff-access') {
      event.preventDefault()
      onStaffSignIn?.()
    }
  }

  const renderCardIcon = (icon) => (
    <>
      {icon === 'candidate' && (
        <svg viewBox="0 0 64 64" role="presentation">
          <circle cx="32" cy="21" r="11" fill="currentColor" />
          <path d="M12 55c0-12 8-19 20-19s20 7 20 19v2H12z" fill="currentColor" />
        </svg>
      )}
      {icon === 'plus' && (
        <svg viewBox="0 0 64 64" role="presentation">
          <path d="M32 12v40M12 32h40" fill="none" stroke="currentColor" strokeWidth="9" strokeLinecap="round" />
        </svg>
      )}
      {icon === 'briefcase' && (
        <svg viewBox="0 0 64 64" role="presentation">
          <rect x="9" y="22" width="46" height="31" rx="5" fill="none" stroke="currentColor" strokeWidth="5" />
          <path d="M23 22v-7h18v7M9 34c13 8 33 8 46 0M28 34h8" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}
      {icon === 'logo' && (
        <svg viewBox="0 0 64 64" role="img" aria-label="Microsoft">
          <rect x="4" y="4" width="26" height="26" fill="#F25022" />
          <rect x="34" y="4" width="26" height="26" fill="#7FBA00" />
          <rect x="4" y="34" width="26" height="26" fill="#00A4EF" />
          <rect x="34" y="34" width="26" height="26" fill="#FFB900" />
        </svg>
      )}
    </>
  )

  const renderCardTitle = (card) => {
    if (card.id === 'staff-access') {
      return (
        <>
          <span className="staff-card-title-line">Staff & Administrator</span>
          <span className="staff-card-title-line">Sign In</span>
        </>
      )
    }
    return card.title
  }

  return (
    <div className="workplace-hub-shell">
      <header className="workplace-hub-header">
        <a className="workplace-hub-brand" href="/" aria-label="Talent Bridge BD home">
          <img src={logo} alt="Talent Bridge BD" />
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
            <h2>Talent, Employers and HR Operations<br />All in One Place</h2>
            <span className="workplace-hub-hero-accent" />
          </div>
        </section>

        <section className="workplace-hub-access" aria-label="Workplace access options">
          <div className="workplace-hub-grid">
            {hubCards.map((card) => {
              const isEmployerCard = card.id === 'employer-access'

              if (isEmployerCard) {
                return (
                  <div
                    key={card.id}
                    id={card.id}
                    className={`workplace-hub-card workplace-hub-card--${card.theme}`}
                  >
                    <span className="workplace-hub-card-icon" aria-hidden="true">
                      {renderCardIcon(card.icon)}
                    </span>
                    <span className="workplace-hub-card-divider" />
                    <div className="workplace-hub-card-main">
                      <div className="workplace-hub-card-content">
                        <strong>{renderCardTitle(card)}</strong>
                        <span className="workplace-hub-card-category">{card.label}</span>
                        <span className="workplace-hub-card-description">
                          {card.description}
                        </span>
                      </div>
                      <div className="workplace-hub-card-actions">
                        <a className="workplace-hub-card-cta" href={employerLoginUrl}>
                          Employer Sign In <span aria-hidden="true">→</span>
                        </a>
                        <a className="workplace-hub-card-cta" href={card.href}>
                          Request Access <span aria-hidden="true">→</span>
                        </a>
                      </div>
                    </div>
                  </div>
                )
              }

              return (
                <a
                  key={card.id}
                  id={card.id}
                  href={card.href}
                  onClick={(event) => handleCardClick(event, card)}
                  className={`workplace-hub-card workplace-hub-card--${card.theme}`}
                >
                  <span className="workplace-hub-card-icon" aria-hidden="true">
                    {renderCardIcon(card.icon)}
                  </span>
                  <span className="workplace-hub-card-divider" />
                  <span className="workplace-hub-card-content">
                    <strong>{renderCardTitle(card)}</strong>
                    <span className="workplace-hub-card-category">{card.label}</span>
                    <span className="workplace-hub-card-description">
                      {card.description}
                    </span>
                  </span>
                  <span className="workplace-hub-card-cta">
                    {card.cta} <span aria-hidden="true">→</span>
                  </span>
                </a>
              )
            })}
          </div>
        </section>

        <p className="workplace-hub-notice" id="about-tbbd">
          Access is subject to assigned permissions.
        </p>
      </main>

      <footer className="workplace-hub-footer">
        © Talent Bridge BD. All Rights Reserved.
      </footer>
    </div>
  )
}
