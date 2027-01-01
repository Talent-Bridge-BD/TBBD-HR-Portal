import {
  InteractionRequiredAuthError,
} from '@azure/msal-browser'

import {
  msalInstance,
  loginRequest,
} from './msal'

import {
  candidateMsalInstance,
  candidateLoginRequest,
} from './candidateMsal'

let msalInitializationPromise = null
let candidateInitializationPromise = null

const candidateStartPage = () =>
  `${window.location.origin}/?authMode=candidate`

export async function initializeMsal() {
  if (!msalInitializationPromise) {
    msalInitializationPromise = (async () => {
      await msalInstance.initialize()

      const redirectResult =
        await msalInstance.handleRedirectPromise()

      if (redirectResult?.account) {
        msalInstance.setActiveAccount(redirectResult.account)
      }

      const accounts = msalInstance.getAllAccounts()

      if (!msalInstance.getActiveAccount() && accounts.length === 1) {
        msalInstance.setActiveAccount(accounts[0])
      }

      return msalInstance.getActiveAccount()
    })().catch((error) => {
      msalInitializationPromise = null
      throw error
    })
  }

  return msalInitializationPromise
}

export async function initializeCandidateMsal() {
  if (!candidateInitializationPromise) {
    candidateInitializationPromise = (async () => {
      await candidateMsalInstance.initialize()

      const redirectResult =
        await candidateMsalInstance.handleRedirectPromise()

      if (redirectResult?.account) {
        candidateMsalInstance.setActiveAccount(redirectResult.account)
      }

      const accounts = candidateMsalInstance.getAllAccounts()

      if (
        !candidateMsalInstance.getActiveAccount() &&
        accounts.length === 1
      ) {
        candidateMsalInstance.setActiveAccount(accounts[0])
      }

      return candidateMsalInstance.getActiveAccount()
    })()
  }

  return candidateInitializationPromise
}

export async function signIn() {
  await msalInstance.loginRedirect({
    ...loginRequest,
    prompt: 'select_account',
  })
}

export async function candidateSignIn() {
  await initializeCandidateMsal()

  await candidateMsalInstance.loginRedirect({
    ...candidateLoginRequest,
    prompt: 'select_account',
    redirectStartPage: candidateStartPage(),
  })
}

export async function candidateRegister() {
  await initializeCandidateMsal()

  await candidateMsalInstance.loginRedirect({
    ...candidateLoginRequest,
    prompt: 'create',
    redirectStartPage: candidateStartPage(),
  })
}

export async function signOut() {
  await msalInstance.logoutRedirect()
}

export async function getAccessToken() {
  const account = msalInstance.getActiveAccount()

  if (!account) {
    throw new Error('No authenticated Entra account is available')
  }

  try {
    const result = await msalInstance.acquireTokenSilent({
      ...loginRequest,
      account,
    })

    return result.accessToken
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError) {
      await msalInstance.acquireTokenRedirect({
        ...loginRequest,
        account,
      })

      return null
    }

    throw error
  }
}

export async function getCandidateAccessToken() {
  await initializeCandidateMsal()

  const account = candidateMsalInstance.getActiveAccount()

  if (!account) {
    throw new Error('No authenticated candidate account is available')
  }

  try {
    const result = await candidateMsalInstance.acquireTokenSilent({
      ...candidateLoginRequest,
      account,
    })

    return result.accessToken
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError) {
      await candidateMsalInstance.acquireTokenRedirect({
        ...candidateLoginRequest,
        account,
        redirectStartPage: candidateStartPage(),
      })

      return null
    }

    throw error
  }
}

async function fetchCurrentUser(options = {}) {
  const response = await fetch('/api/me', {
    ...options,
    credentials: 'include',
  })

  if (response.status === 401) {
    return {
      authenticated: false,
      user: null,
      roles: [],
    }
  }

  if (!response.ok) {
    throw new Error(
      `Authentication request failed: ${response.status}`
    )
  }

  return response.json()
}

export async function getCurrentUser() {
  const account = msalInstance.getActiveAccount()

  if (!account) {
    return fetchCurrentUser()
  }

  const accessToken = await getAccessToken()

  if (!accessToken) return null

  return fetchCurrentUser({
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  })
}

export async function getCandidateCurrentUser() {
  await initializeCandidateMsal()

  const account = candidateMsalInstance.getActiveAccount()
  const requestOptions = {
    credentials: 'include',
  }

  if (account) {
    const accessToken = await getCandidateAccessToken()

    if (!accessToken) {
      return null
    }

    requestOptions.headers = {
      Authorization: `Bearer ${accessToken}`,
    }
  }

  const onboardingResponse = await fetch('/api/candidate/onboarding', {
    method: 'POST',
    ...requestOptions,
  })


  if (!onboardingResponse.ok) {
    let detail = ''

    try {
      const payload = await onboardingResponse.json()
      detail = payload?.detail || ''
    } catch {
      // Response may not contain JSON.
    }

    throw new Error(
      `Candidate onboarding failed (${onboardingResponse.status})` +
      (detail ? `: ${detail}` : '')
    )
  }

  return fetchCurrentUser(requestOptions)
}


async function acquireMcpAccessToken(instance, request, initialize, loginHint = '') {
  await initialize()

  let account = instance.getActiveAccount()

  if (!account) {
    const result = await instance.loginPopup({
      ...request,
      ...(loginHint ? { loginHint } : {}),
      prompt: 'select_account',
    })

    if (!result?.account || !result.accessToken) {
      throw new Error('Workplace Assistant sign-in did not return an access token.')
    }

    account = result.account
    assertMcpAccountMatchesPortal(account, loginHint)
    instance.setActiveAccount(account)
    return result.accessToken
  }

  assertMcpAccountMatchesPortal(account, loginHint)

  try {
    const result = await instance.acquireTokenSilent({
      ...request,
      account,
    })

    if (result?.account) {
      instance.setActiveAccount(result.account)
      assertMcpAccountMatchesPortal(result.account, loginHint)
    }

    return result.accessToken
  } catch (error) {
    if (!(error instanceof InteractionRequiredAuthError)) {
      throw error
    }

    const result = await instance.acquireTokenPopup({
      ...request,
      account,
    })

    if (result?.account) {
      instance.setActiveAccount(result.account)
      assertMcpAccountMatchesPortal(result.account, loginHint)
    }

    return result.accessToken
  }
}

function assertMcpAccountMatchesPortal(account, loginHint) {
  const expected = String(loginHint || '').trim().toLowerCase()
  const actual = String(account?.username || '').trim().toLowerCase()

  if (expected && actual && expected !== actual) {
    throw new Error(
      'The Microsoft account selected for Workplace Assistant does not match the signed-in portal account. Please use the same work account.'
    )
  }
}

/**
 * MCP calls always require an API access token with the configured
 * access_as_user scope. Unlike ordinary portal API calls, MCP must not
 * silently fall back to the Easy Auth session cookie.
 */
export async function authenticatedMcpFetch(url, options = {}, loginHint = '') {
  const headers = new Headers(options.headers || {})

  const candidateMode =
    new URLSearchParams(window.location.search).get('authMode') === 'candidate'

  const accessToken = candidateMode
    ? await acquireMcpAccessToken(
        candidateMsalInstance,
        candidateLoginRequest,
        initializeCandidateMsal,
        loginHint,
      )
    : await acquireMcpAccessToken(
        msalInstance,
        loginRequest,
        initializeMsal,
        loginHint,
      )

  if (!accessToken) {
    throw new Error('Workplace Assistant sign-in did not return an access token.')
  }

  headers.set('Authorization', `Bearer ${accessToken}`)

  return fetch(url, {
    ...options,
    credentials: 'include',
    headers,
  })
}

export async function authenticatedFetch(url, options = {}) {
  const headers = new Headers(options.headers || {})

  const candidateMode =
    new URLSearchParams(window.location.search).get('authMode') === 'candidate'

  if (candidateMode) {
    const candidateAccount = candidateMsalInstance.getActiveAccount()

    if (candidateAccount) {
      const accessToken = await getCandidateAccessToken()

      if (!accessToken) {
        throw new Error(
          'Candidate authentication is redirecting. Please try again after sign-in completes.'
        )
      }

      headers.set('Authorization', `Bearer ${accessToken}`)
    }
    // Without a Candidate MSAL account, use the Easy Auth session cookie.
  } else {
    const account = msalInstance.getActiveAccount()

    if (account) {
      const accessToken = await getAccessToken()

      if (!accessToken) {
        throw new Error(
          'Authentication is redirecting. Please try again after sign-in completes.'
        )
      }

      headers.set('Authorization', `Bearer ${accessToken}`)
    }
  }

  return fetch(url, {
    ...options,
    credentials: 'include',
    headers,
  })
}
