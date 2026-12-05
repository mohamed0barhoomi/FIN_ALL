import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { LANGUAGES, LANG_BY_CODE } from './i18n/languages';
import { EXAMPLES, strings, sttText } from './i18n/strings';
import { MAX_MESSAGE, getCatalogue, getHealth, sendChat } from './services/api';
import { useVoice } from './hooks/useVoice';
import { NotionCard, ProductCard } from './components/Cards';
import ConsentDialog from './components/ConsentDialog';

// Consent is per STT path: agreeing to our server is not agreeing to Groq.
const consentKey = (path) => `finall.micConsent.v2.${path}`;
const SOURCE_LINE = /^\s*(Source\s*:|El masdar\s*:|المصدر\s*:)/;

// Source lines are drawn as chips under the reply (from the ids): not repeated inside the bubble.
const displayText = (text, hasCards) =>
  hasCards ? text.split('\n').filter((l) => !SOURCE_LINE.test(l)).join('\n').replace(/\n{3,}/g, '\n\n').trim() : text;

let nextId = 1;

// One grey line under a voice bubble: "groq-whisper · ar · 1.2 s", then what the recognizer really heard
// (before the finance corrections) when it differs from the text sent.
const STT_NAMES = { groq_whisper: 'groq-whisper', faster_whisper: 'faster-whisper', browser: 'browser' };
function SttLine({ stt, text }) {
  const parts = [STT_NAMES[stt.path] || stt.path, stt.lang_sent || 'auto'];
  if (typeof stt.ms === 'number') parts.push(`${(stt.ms / 1000).toFixed(1)} s`);
  return (
    <div className="stt-line" dir="ltr">
      <span>{parts.join(' · ')}</span>
      {stt.raw && <span className="stt-raw" dir="auto">« {stt.raw} »{stt.raw.trim() === text.trim() ? '' : ' →'}</span>}
    </div>
  );
}

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [lang, setLang] = useState('auto'); // sent as `lang`; 'auto' lets the backend detect
  const [replyLang, setReplyLang] = useState('tn'); // language of the last reply: drives the UI and the voice
  const [health, setHealth] = useState(null);
  const [catalogue, setCatalogue] = useState({ offres: {}, notions: {} });
  const [readAloud, setReadAloud] = useState(true);
  const [askConsent, setAskConsent] = useState(false);
  const [netError, setNetError] = useState(false);
  const listRef = useRef(null);

  const secure = !!health?.secure_mode;
  const uiLang = lang === 'auto' ? replyLang : lang;
  const t = strings(uiLang);
  const uiDir = LANG_BY_CODE[uiLang]?.dir === 'rtl' && uiLang === 'ar' ? 'rtl' : 'ltr';

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setNetError(true));
    getCatalogue()
      .then((c) => setCatalogue({
        offres: Object.fromEntries((c.offres || []).map((o) => [o.id, o])),
        notions: Object.fromEntries(c.notions.map((n) => [n.id, n])),
      }))
      .catch(() => setNetError(true));
  }, []);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages]);

  const voiceRef = useRef(null);

  const send = useCallback(async (text, meta = {}) => {
    const message = String(text || '').trim().slice(0, MAX_MESSAGE);
    if (!message || sending) return;
    setInput('');
    setSending(true);
    setNetError(false);
    const stt = meta.provenance === 'voice' && meta.stt?.path ? meta.stt : null;
    setMessages((m) => [...m, { id: nextId++, role: 'user', text: message, voice: meta.provenance === 'voice', stt }]);
    try {
      const r = await sendChat({ message, sessionId, lang, secure, stt });
      setSessionId(r.session_id);
      setReplyLang(r.lang === 'tn' || r.lang === 'ar' || r.lang === 'fr' || r.lang === 'en' ? r.lang : 'fr');
      const msg = { id: nextId++, role: 'assistant', ...r, text: r.reply_text };
      setMessages((m) => [...m, msg]);
      if (readAloud) voiceRef.current?.speak(msg.id, r.reply_text, { replyLang: r.lang, script: r.script });
    } catch {
      setNetError(true);
    } finally {
      setSending(false);
    }
  }, [sending, sessionId, lang, secure, readAloud]);

  const voice = useVoice({ lang: lang === 'auto' ? replyLang : lang, onFinal: (text, meta) => send(text, meta), secure });
  voiceRef.current = voice;

  // Where this recording's audio will go: the browser (Google) only without MediaRecorder; otherwise our backend,
  // which uses Groq Whisper unless secure mode (or no Groq key) keeps it on the local faster-whisper.
  const sttPath = voice.recognizer === 'browser' ? 'browser' : secure ? 'faster_whisper' : (health?.stt_path || 'faster_whisper');
  const st = sttText(uiLang);

  const onMic = () => {
    if (voice.listening) {
      voice.stopListening();
      return;
    }
    if (localStorage.getItem(consentKey(sttPath)) !== 'yes') {
      setAskConsent(true);
      return;
    }
    voice.startListening();
  };

  const voiceError = voice.error && { denied: t.errDenied, busy: t.errBusy }[voice.error] || (voice.error ? t.errUnavailable : null);
  const status = voice.listening ? (voice.interim || t.listening) : voice.transcribing ? t.transcribing : null;
  // The path actually used last time (a Groq failure falls back to our server), else the one about to be used.
  const pathLabel = st.label[voice.transcribing || voice.listening ? sttPath : (voice.lastSttPath || sttPath)];

  const providerLabel = useMemo(() => (p) => t.provider[p] || p, [t]);

  return (
    <div className="app" dir={uiDir}>
      <header className="top">
        <div>
          <h1>{t.title}</h1>
          <p className="subtitle">{t.subtitle}</p>
        </div>
        <div className="controls">
          {secure && <span className="badge secure">🔒 {t.secure}</span>}
          <select value={lang} onChange={(e) => setLang(e.target.value)} aria-label="langue">
            <option value="auto">{t.langAuto}</option>
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.native}</option>)}
          </select>
          <label className="toggle">
            <input type="checkbox" checked={readAloud} onChange={(e) => { setReadAloud(e.target.checked); if (!e.target.checked) voice.stopSpeaking(); }} />
            {t.readAloud}
          </label>
        </div>
      </header>

      <main className="list" ref={listRef}>
        {messages.length === 0 && (
          <div className="welcome">
            <p>{t.welcome}</p>
            <p className="muted">{t.examples}</p>
            <div className="choices">
              {EXAMPLES.map((ex) => (
                <button key={ex} type="button" className="choice" dir="auto" onClick={() => send(ex)}>{ex}</button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m) => {
          if (m.role === 'user') {
            return (
              <div key={m.id} className="user-turn">
                <div className="bubble user" dir="auto">{m.voice && '🎤 '}{m.text}</div>
                {m.stt && <SttLine stt={m.stt} text={m.text} />}
              </div>
            );
          }
          const rtl = m.script === 'arabic';
          const offers = m.products || [];
          const notions = (m.notion_ids || []).map((id) => catalogue.notions[id]).filter(Boolean);
          const fictif = new Set(m.fictif_ids || []);
          const mt = strings(m.lang);
          const last = m.id === messages[messages.length - 1]?.id;
          return (
            <div key={m.id} className="turn">
              <div className={`bubble bot${rtl ? ' rtl' : ''}`} dir={rtl ? 'rtl' : 'ltr'}>
                <div className="text">{displayText(m.text, offers.length + notions.length > 0)}</div>
                <div className="meta" dir="ltr">
                  <span className={`badge provider p-${m.provider}`}>{providerLabel(m.provider)}</span>
                  {fictif.size > 0 && <span className="badge fictif">{mt.fictif}</span>}
                  {m.data_source === 'cache' && (
                    <span className="badge fictif">{mt.snapshot} {(m.data_snapshot_at || '').slice(0, 16).replace('T', ' ')}</span>
                  )}
                  {voice.ttsSupported && (
                    <button type="button" className="link" onClick={() => voice.speak(m.id, m.text, { replyLang: m.lang, script: m.script })}>
                      🔊 {mt.replay}
                    </button>
                  )}
                </div>
              </div>
              {(offers.length > 0 || notions.length > 0) && (
                <div className="cards">
                  {notions.map((n) => <NotionCard key={n.id} notion={n} fictif={fictif.has(n.id)} t={mt} />)}
                  {offers.map((p) => <ProductCard key={p.id} product={p} t={mt} />)}
                </div>
              )}
              {last && m.choices?.length > 0 && (
                <div className="choices" dir={rtl ? 'rtl' : 'ltr'}>
                  {m.choices.map((c) => (
                    <button key={c} type="button" className="choice" disabled={sending} onClick={() => send(c)}>{c}</button>
                  ))}
                </div>
              )}
            </div>
          );
        })}
        {sending && <div className="bubble bot typing">…</div>}
      </main>

      <footer className="composer">
        {(status || voiceError || netError || voice.dialectNotice || voice.noLocalVoice || voice.voiceNotice || voice.autoplayBlocked) && (
          <div className="status" dir="auto">
            {status && <span>{status}</span>}
            {(voice.listening || voice.transcribing) && <span className="muted">{pathLabel}</span>}
            {voiceError && <span className="warn">{voiceError}</span>}
            {netError && <span className="warn">{t.errNetwork}</span>}
            {voice.dialectNotice && <span className="muted">{t.dialect}</span>}
            {voice.noLocalVoice && <span className="muted">{t.noLocalVoice}</span>}
            {voice.voiceNotice === 'secure' && !voice.noLocalVoice && <span className="muted">🔒 {t.voiceSecure}</span>}
            {voice.voiceNotice === 'offline' && <span className="muted">{t.voiceOffline}</span>}
            {voice.autoplayBlocked && (
              <button type="button" className="link" onClick={() => voice.speak(voice.autoplayBlocked.id, voice.autoplayBlocked.text, voice.autoplayBlocked.opts)}>
                🔊 {t.replay}
              </button>
            )}
          </div>
        )}
        <form onSubmit={(e) => { e.preventDefault(); send(input); }}>
          <button
            type="button"
            className={`mic${voice.listening ? ' on' : ''}`}
            onClick={onMic}
            disabled={!voice.sttSupported || voice.transcribing || sending}
            aria-label={voice.listening ? t.stop : t.mic}
            title={voice.listening ? t.stop : t.mic}
          >
            {voice.listening ? '■' : '🎤'}
          </button>
          <textarea
            value={voice.listening ? voice.interim : input}
            onChange={(e) => setInput(e.target.value.slice(0, MAX_MESSAGE))}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(input); } }}
            maxLength={MAX_MESSAGE}
            placeholder={t.placeholder}
            dir="auto"
            rows={2}
            disabled={voice.listening}
          />
          <button type="submit" className="primary" disabled={sending || !input.trim()}>{t.send}</button>
        </form>
        {input.length > MAX_MESSAGE * 0.8 && (
          <div className="counter">{input.length} / {MAX_MESSAGE} {t.chars}</div>
        )}
      </footer>

      {askConsent && (
        <ConsentDialog
          t={t}
          dir={uiDir}
          sttPath={sttPath}
          sttConsent={st.consent[sttPath]}
          secure={secure}
          onCancel={() => setAskConsent(false)}
          onAccept={() => {
            localStorage.setItem(consentKey(sttPath), 'yes');
            setAskConsent(false);
            voice.startListening();
          }}
        />
      )}
    </div>
  );
}
