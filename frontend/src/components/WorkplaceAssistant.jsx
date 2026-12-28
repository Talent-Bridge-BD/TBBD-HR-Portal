import { useEffect, useState } from 'react'
import { authenticatedMcpFetch } from '../utils/auth'
import workplaceAssistantLogo from '../assets/branding/TBBD Workplace Assistant.png'

const MCP_PROTOCOL_VERSION = '2025-11-25'

function getSourceName(document = '') {
  return document
    .replace(/\.(txt|pdf)$/i, '')
    .replace(/^TBBD\s+/i, 'TBBD ')
    .trim()
}

function parseMcpSse(responseText) {
  const dataLines = responseText
    .split(/\r?\n/)
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trimStart())

  if (dataLines.length === 0) {
    throw new Error('The assistant returned an invalid MCP response.')
  }

  try {
    return JSON.parse(dataLines.join('\n'))
  } catch {
    throw new Error('The assistant returned an unreadable MCP response.')
  }
}

async function sendMcpRequest(message, sessionHeaders = {}, loginHint = '') {
  const response = await authenticatedMcpFetch('/mcp/', {
    method: 'POST',
    headers: {
      Accept: 'application/json, text/event-stream',
      'Content-Type': 'application/json',
      ...sessionHeaders,
    },
    body: JSON.stringify(message),
  }, loginHint)

  if (response.status === 202) {
    return {
      payload: null,
      sessionId: response.headers.get('Mcp-Session-Id'),
    }
  }

  const responseText = await response.text()

  if (!response.ok) {
    throw new Error(`Assistant request failed (${response.status})`)
  }

  return {
    payload: parseMcpSse(responseText),
    sessionId: response.headers.get('Mcp-Session-Id'),
  }
}

async function searchWorkplaceKnowledge(query, loginHint) {
  const initialization = await sendMcpRequest({
    jsonrpc: '2.0',
    id: 1,
    method: 'initialize',
    params: {
      protocolVersion: MCP_PROTOCOL_VERSION,
      capabilities: {},
      clientInfo: {
        name: 'TBBD-Workplace-Assistant',
        version: '1.0.0',
      },
    },
  }, {}, loginHint)

  const sessionId = initialization.sessionId
  const negotiatedVersion =
    initialization.payload?.result?.protocolVersion

  if (!sessionId || !negotiatedVersion) {
    throw new Error('The assistant could not establish an MCP session.')
  }

  const sessionHeaders = {
    'MCP-Protocol-Version': negotiatedVersion,
    'Mcp-Session-Id': sessionId,
  }

  await sendMcpRequest(
    {
      jsonrpc: '2.0',
      method: 'notifications/initialized',
    },
    sessionHeaders,
    loginHint,
  )

  const toolResponse = await sendMcpRequest(
    {
      jsonrpc: '2.0',
      id: 2,
      method: 'tools/call',
      params: {
        name: 'Semantic_Hybrid_Search',
        arguments: { query },
      },
    },
    sessionHeaders,
    loginHint,
  )

  const result = toolResponse.payload?.result

  if (!result || result.isError) {
    const message = result?.content
      ?.filter((item) => typeof item?.text === 'string')
      .map((item) => item.text)
      .join('\n')

    throw new Error(message || 'The assistant could not complete the search.')
  }

  const structuredContent = result.structuredContent || {}
  const textContent = Array.isArray(result.content)
    ? result.content
        .filter((item) => typeof item?.text === 'string')
        .map((item) => item.text.trim())
        .filter(Boolean)
    : []

  const answer =
    typeof structuredContent.answer === 'string'
      ? structuredContent.answer.trim()
      : textContent.join('\n\n')

  if (!answer) {
    throw new Error('No relevant workplace policy information was found.')
  }

  const documents = Array.isArray(structuredContent.sources)
    ? structuredContent.sources
        .map((source) => source?.document)
        .filter((document) => typeof document === 'string' && document.trim())
    : []

  return { answer, documents }
}

export default function WorkplaceAssistant({ initialQuestion = '', loginHint = '' }) {
  const [question, setQuestion] = useState(initialQuestion)
  const [answer, setAnswer] = useState('')
  const [sources, setSources] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setQuestion(initialQuestion)
  }, [initialQuestion])

  const handleSubmit = async (event) => {
    event.preventDefault()

    const query = question.trim()
    if (!query || loading) return

    setLoading(true)
    setError('')
    setAnswer('')
    setSources([])

    try {
      const result = await searchWorkplaceKnowledge(query, loginHint)

      setAnswer(result.answer)

      const uniqueSources = [
        ...new Set(
          result.documents
            .map(getSourceName)
            .filter(Boolean),
        ),
      ]

      setSources(uniqueSources)
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Unable to contact the Workplace Assistant.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="assistant-card">
      <div className="assistant-content">
        <div className="workplace-assistant-brand">
          <img
            src={workplaceAssistantLogo}
            alt="TBBD Workplace Assistant"
            className="workplace-assistant-brand-logo"
          />
          <h2>TBBD Workplace Assistant</h2>
        </div>
        <p>
          Have a question about policies, recruitment, or workplace processes? I’m here to help.
        </p>

        <form className="assistant-input" onSubmit={handleSubmit}>
          <input
            type="text"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Type your question here..."
            aria-label="Ask the Workplace Assistant"
            disabled={loading}
          />

          <button type="submit" disabled={loading}>
            {loading ? 'Searching...' : 'Ask'}
          </button>
        </form>

        {error && (
          <div className="assistant-error" role="alert">
            {error}
          </div>
        )}

        {answer && (
          <div className="assistant-result">
            <div className="assistant-result-label">
              Retrieved workplace information
            </div>

            <div className="assistant-answer">
              {answer.split('\n').map((line, index) => (
                <p key={index}>
                  {line.trim()}
                </p>
              ))}
            </div>

            {sources.length > 0 && (
              <div className="assistant-sources">
                <strong>Sources</strong>

                <div className="assistant-source-list">
                  {sources.map((source) => (
                    <span className="assistant-source" key={source}>
                      {source}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  )
}