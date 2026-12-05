// Microphone consent, asked once per speech-to-text path before the first recording. It says where the audio
// really goes for this request: Groq (external), our own server (faster-whisper), or Google (browser fallback).
export default function ConsentDialog({ t, sttPath, sttConsent, secure, onAccept, onCancel, dir }) {
  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-labelledby="consent-title">
      <div className="dialog" dir={dir}>
        <h2 id="consent-title">{t.consentTitle}</h2>
        <p>{sttPath === 'browser' ? t.consentBrowser : sttConsent}</p>
        <p>{secure ? t.consentTtsLocal : t.consentTts}</p>
        <div className="row">
          <button type="button" className="secondary" onClick={onCancel}>{t.cancel}</button>
          <button type="button" className="primary" onClick={onAccept} autoFocus>{t.accept}</button>
        </div>
      </div>
    </div>
  );
}
