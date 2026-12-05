// Microphone consent, asked once before the first recording. It says where the audio really goes:
// our own faster-whisper (secure mode, or no browser recognizer) or Google (Chrome's recognizer).
export default function ConsentDialog({ t, recognizer, secure, onAccept, onCancel, dir }) {
  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-labelledby="consent-title">
      <div className="dialog" dir={dir}>
        <h2 id="consent-title">{t.consentTitle}</h2>
        <p>{recognizer === 'browser' ? t.consentBrowser : t.consentServer}</p>
        <p>{secure ? t.consentTtsLocal : t.consentTts}</p>
        <div className="row">
          <button type="button" className="secondary" onClick={onCancel}>{t.cancel}</button>
          <button type="button" className="primary" onClick={onAccept} autoFocus>{t.accept}</button>
        </div>
      </div>
    </div>
  );
}
