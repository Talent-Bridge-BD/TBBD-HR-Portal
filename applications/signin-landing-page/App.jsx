import React, { useState } from 'react'

import WorkplaceHub from './SignInLandingPage-v1-approved.jsx'
import './SignInLandingPage-v1-approved.css'
import './preview.css'

import {
  signInCandidate,
  registerCandidate,
  signInEmployer,
  signInStaff,
} from './auth.js'

export default function App() {
  const [authStatus, setAuthStatus] = useState('')

  const runSignIn = async (label, signInFunction) => {
    setAuthStatus(`${label}: opening Microsoft sign-in...`)

    try {
      const result = await signInFunction()
      const username = result.account?.username

      setAuthStatus(
        `${label}: signed in${username ? ` as ${username}` : ''}. ` +
        'Authentication succeeded; portal access is checked separately.'
      )

      console.info(`${label} authentication completed.`, {
        account: result.account,
        tenantId: result.tenantId,
      })
    } catch (error) {
      console.error(`${label} authentication failed:`, error)

      setAuthStatus(
        `${label}: ${error.message || 'Microsoft sign-in failed.'}`
      )
    }
  }

  return (
    <WorkplaceHub
      candidateLoginUrl="/.auth/login/TBBDCandidateExternalID?post_login_redirect_uri=%2F%3FauthMode%3Dcandidate"
      candidateRegistrationUrl="/.auth/login/TBBDCandidateExternalID?prompt=create&post_login_redirect_uri=%2F%3FauthMode%3Dcandidate%26registration%3D1"
      employerLoginUrl="/.auth/login/TBBDEmployerExternalID?post_login_redirect_uri=%2F%3Fportal%3D1"
      staffLoginUrl="/.auth/login/aad?post_login_redirect_uri=%2F%3Fportal%3D1"
      onCandidateSignIn={() =>
        runSignIn('Candidate sign-in', signInCandidate)
      }
      onCandidateRegister={() =>
        runSignIn('Candidate registration', registerCandidate)
      }
      onEmployerSignIn={() =>
        runSignIn('Employer sign-in', signInEmployer)
      }
      onStaffSignIn={() =>
        runSignIn('Staff sign-in', signInStaff)
      }
      authStatus={authStatus}
    />
  )
}
