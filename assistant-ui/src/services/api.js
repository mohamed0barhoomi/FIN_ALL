// Service layer: components call these functions only, never fetch() directly.
// http(), transcribe() and synthesize() come from Dalila (frontend/src/services/api.js), adapted to FinAll:
// no mock mode, no admin token, and synthesize() carries the `secure` flag (the backend refuses edge-tts then).
const API_BASE = import.meta.env.VITE_API_BASE || '';

export const MAX_MESSAGE = 2000; // ChatRequest.message max_length: the input is capped so a 422 cannot happen

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : `HTTP ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

async function http(path, { method = 'GET', body, raw = false, form, signal, timeoutMs = 15000 } = {}) {
  const headers = {};
  if (body && !form) headers['Content-Type'] = 'application/json';
  let res;
  try {
    const timeout = AbortSignal.timeout(timeoutMs);
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      body: form || (body ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new ApiError(0, 'network');
  }
  if (!res.ok) {
    let detail = null;
    try {
      const j = await res.json();
      detail = j.detail || j.error_code;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return raw ? res : res.json();
}

// ---------- Chat (the contract: SPEC "API contract") ----------
export function sendChat({ message, sessionId, lang, contexte, secure, stt }) {
  return http('/assistant/chat', {
    method: 'POST',
    body: { message: message.slice(0, MAX_MESSAGE), session_id: sessionId || null, lang: lang || 'auto', contexte: contexte || null, secure: !!secure, stt: stt || null },
    // Above the backend's LOCAL_MODEL_TIMEOUT_SECONDS (45): a local-model turn must not be cut by the browser.
    timeoutMs: 60000,
  });
}

export const getHealth = () => http('/health');
export const getCatalogue = () => http('/catalogue');

// ---------- Voice (POST /api/voice/stt, /api/voice/tts) ----------
// lang: the UI language (tn|ar|fr|en) — the backend forces Arabic for tn/ar. secure: local faster-whisper only.
export async function transcribe(blob, lang, { signal, secure } = {}) {
  const form = new FormData();
  form.append('audio', blob, 'question.webm');
  if (lang) form.append('lang', lang);
  form.append('secure', secure ? 'true' : 'false');
  return http('/api/voice/stt', { method: 'POST', form, signal, timeoutMs: 40000 });
}

/** Returns an object URL for MP3 audio, or null. Throws on refusal (secure mode) or failure: the caller then
 *  lets the browser speak. */
export async function synthesize({ text, lang, script, secure }) {
  const body = { text: text || '', lang: lang || 'fr', script: script || 'latin', secure: !!secure };
  const res = await http('/api/voice/tts', { method: 'POST', body, raw: true });
  const type = res.headers.get('content-type') || '';
  if (!type.includes('audio')) return null;
  return URL.createObjectURL(await res.blob());
}
