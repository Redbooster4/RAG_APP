const config = {
  // Relative paths work both through Vite's dev proxy and behind a same-origin
  // production reverse proxy. Absolute endpoint overrides remain supported.
  chatEndpoint: import.meta.env.VITE_CHAT_ENDPOINT || '/api/chat',
  questionField: import.meta.env.VITE_CHAT_QUESTION_FIELD || 'question',
};

async function readResponse(response) {
  const contentType = response.headers.get('content-type') || '';
  const body = contentType.includes('application/json')
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const message = typeof body === 'object' && body
      ? body.detail || body.message || body.error
      : body;
    throw new Error(message || `Request failed (${response.status})`);
  }
  return body;
}

function requireEndpoint(endpoint, label) {
  if (!endpoint) {
    throw new Error(`The ${label.toLowerCase()} endpoint is not configured.`);
  }
}

// Backend integration lives here. Match field names and response keys to the backend contract.
export async function sendQuestion(question) {
  requireEndpoint(config.chatEndpoint, 'CHAT');
  const payload = { [config.questionField]: question };
  return readResponse(await fetch(config.chatEndpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }));
}

export function getErrorMessage(error) {
  if (error instanceof TypeError && /fetch/i.test(error.message)) {
    return 'Could not reach the backend. Check that it is running and try again.';
  }
  return error?.message || 'Please try again.';
}

export function getAnswer(result) {
  if (typeof result === 'string') return result;
  const answer = result?.answer ?? result?.response ?? result?.message ?? result?.reply;
  if (!answer) return null;
  const lines = [String(answer)];
  if (result.explanation) lines.push(`\n${result.explanation}`);
  if (Array.isArray(result.assumptions) && result.assumptions.length) lines.push(`\n## Assumptions\n${result.assumptions.map((item) => `- ${item}`).join('\n')}`);
  if (result.requires_clarification && result.clarification_question) lines.push(`\n**To answer precisely:** ${result.clarification_question}`);
  if (result.confidence && result.confidence !== 'unknown') lines.push(`\n**Confidence:** ${result.confidence}`);
  return lines.join('\n');
}

export function getSources(result) {
  if (!result || typeof result !== 'object') return [];
  const citations = Array.isArray(result.citations) ? result.citations : [];
  const documents = Array.isArray(result.source_documents) ? result.source_documents : [];
  if (!documents.length) return citations;

  const locationKey = (source) => {
    if (!source || typeof source !== 'object') return '';
    const fields = {
      ...(source.metadata && typeof source.metadata === 'object' ? source.metadata : {}),
      ...(source.source && typeof source.source === 'object' ? source.source : {}),
      ...source,
    };
    const name = fields.file_name || fields.filename || fields.fileName || fields.document || fields.title || '';
    const location = fields.page_number ?? `${fields.page_start ?? ''}-${fields.page_end ?? ''}`;
    const section = fields.section || fields.article || '';
    return [name, location, section].join('|').toLowerCase();
  };
  const citationSummary = (source) => {
    if (!source || typeof source !== 'object') return '';
    const fields = { ...(source.source || {}), ...source };
    return [
      fields.file_name || fields.filename || fields.document,
      fields.page_number ? `page ${fields.page_number}` : null,
      fields.page_start && fields.page_end ? `pages ${fields.page_start}–${fields.page_end}` : null,
      fields.section || fields.article,
    ].filter(Boolean).join(' — ').trim().toLowerCase();
  };

  const documentKeys = new Set(documents.map(locationKey).filter(Boolean));
  const summaries = new Set(documents.map(citationSummary).filter(Boolean));
  const uniqueDocuments = documents.filter((document, index) => {
    const key = locationKey(document);
    return !key || documents.findIndex((candidate) => locationKey(candidate) === key) === index;
  });
  const uniqueCitations = citations.filter((citation) => {
    if (typeof citation === 'string') return !summaries.has(citation.trim().toLowerCase());
    const key = locationKey(citation);
    return !key || !documentKeys.has(key);
  });
  return [...uniqueCitations, ...uniqueDocuments];
}
