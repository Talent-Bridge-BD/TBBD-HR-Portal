
import { PublicClientApplication } from '@azure/msal-browser'

// Microsoft Entra tenant IDs
const TENANT_1_ID = '319c9d59-c5f1-48d3-af49-4f959b5e02c1'
const TENANT_2_ID = 'c8573333-aad0-4a28-8e40-c20e17989f61'

// Application (client) IDs
const CANDIDATE_CLIENT_ID = 'f9ba8736-f7fa-4553-a305-5b187f0c4152'
const EMPLOYER_CLIENT_ID = 'd5079e97-35ed-47cb-8f20-3f86875751a4'
const STAFF_CLIENT_ID = '16835108-56db-49f8-a566-a52bc0691cec'

// Local development redirect URI
const REDIRECT_URI = 'http://localhost:5173/redirect.html'
const POST_LOGOUT_REDIRECT_URI = 'http://localhost:5173/'

// Tenant 2: Candidate and Employer External ID
const externalIdAuthority =
  `https://tbbdexternal.ciamlogin.com/${TENANT_2_ID}/`

const externalIdKnownAuthorities = [
  'tbbdexternal.ciamlogin.com',
  `${TENANT_2_ID}.ciamlogin.com`,
]

// Create Candidate and Employer MSAL clients
const createExternalIdClient = (clientId) =>
  new PublicClientApplication({
    auth: {
      clientId,
      authority: externalIdAuthority,
      knownAuthorities: externalIdKnownAuthorities,
      redirectUri: REDIRECT_URI,
      postLogoutRedirectUri: POST_LOGOUT_REDIRECT_URI,
    },
    cache: {
      cacheLocation: 'sessionStorage',
    },
  })

// Authentication clients
const clients = {
  candidate: createExternalIdClient(CANDIDATE_CLIENT_ID),

  employer: createExternalIdClient(EMPLOYER_CLIENT_ID),

  // Tenant 1: Internal Staff
  staff: new PublicClientApplication({
    auth: {
      clientId: STAFF_CLIENT_ID,
      authority: `https://login.microsoftonline.com/${TENANT_1_ID}`,
      redirectUri: REDIRECT_URI,
      postLogoutRedirectUri: POST_LOGOUT_REDIRECT_URI,
    },
    cache: {
      cacheLocation: 'sessionStorage',
    },
  }),
}

// Track MSAL initialization
const initializationPromises = {}

async function getInitializedClient(name) {
  const client = clients[name]

  if (!client) {
    throw new Error(`Unknown Microsoft authentication client: ${name}`)
  }

  if (!initializationPromises[name]) {
    initializationPromises[name] = client.initialize()
  }

  await initializationPromises[name]

  return client
}

// Shared popup sign-in function
async function login(name, requestOverrides = {}) {
  const client = await getInitializedClient(name)

  const result = await client.loginPopup({
    ...requestOverrides,
    scopes: ['openid', 'profile'],
    redirectUri: REDIRECT_URI,
  })

  if (result.account) {
    client.setActiveAccount(result.account)
  }

  return result
}

// Candidate sign-in
export function signInCandidate() {
  return login('candidate')
}

// Candidate registration
export function registerCandidate() {
  return login('candidate', { prompt: 'create' })
}

// Employer sign-in
export function signInEmployer() {
  return login('employer')
}

// Internal Staff sign-in
export function signInStaff() {
  return login('staff')
}
