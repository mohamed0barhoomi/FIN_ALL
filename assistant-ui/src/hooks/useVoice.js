// Voice layer, copied from Dalila (frontend/src/hooks/useVoice.js) and adapted to FinAll.
// Kept: silence detection, 30 s cap, generation counters, speech queue, autoplay-blocked replay,
// server audio with the browser voice as fallback.
// Changed:
//  - order: MediaRecorder -> POST /api/voice/stt first, as in Dalila's live mode: Chrome's Web Speech API locks
//    one language (Tunisian speech came back as French phonetics: "Niro, crédit") and uploads to Google. The
//    backend picks Groq Whisper or local faster-whisper (secure mode) and forces Arabic for tn/ar. The browser
//    recognizer is only a last resort where MediaRecorder does not exist, and never in secure mode.
//  - PRIVACY: edge-tts sends the text to Microsoft: with `secure` on the server voice is never asked and the
//    browser speaks with local voices only.
//  - speakableText() strips FinAll's source lines and fictitious markers instead of Dalila's [[ZONE:...]] tags.
import { useCallback, useEffect, useRef, useState } from 'react';
import { LANG_BY_CODE } from '../i18n/languages';
import { synthesize, transcribe } from '../services/api';
import { voiceResult } from '../lib/voiceResult';

const SR = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
const HAS_RECORDER = typeof window !== 'undefined' && typeof MediaRecorder !== 'undefined';

// Dictation ends after this much silence once the user has started talking.
export const SILENCE_MS = 1800;
// Before the first word, wait longer so the user has time to start speaking.
const START_GRACE_MS = 8000;
// Mic level (RMS, 0..1) above which the recording fallback counts it as speech.
const SPEECH_LEVEL = 0.02;

const SOURCE_LINE = /^\s*(Source\s*:|El masdar\s*:|المصدر\s*:)/;
const MARKERS = /\[(exemple fictif|fictitious example|mithel wahmi|مثال وهمي)\]|\(The offer details below are in French\.\)/g;

/** Remove sources, markers and bullets so the synthesizer reads clean text. */
export function speakableText(msg) {
  return String(msg || '')
    .split('\n')
    .filter((line) => !SOURCE_LINE.test(line))
    .join('\n')
    .replace(MARKERS, '')
    .replace(/^\s*[•·-]\s*/gm, '')
    .replace(/\s+\n/g, '\n')
    .trim();
}

// localOnly: in secure mode only voices synthesized on this machine (Chrome's "Google ..." voices are remote).
function pickVoice(code, localOnly = false) {
  const voices = (window.speechSynthesis?.getVoices?.() || []).filter((v) => !localOnly || v.localService);
  const exact = voices.find((v) => v.lang?.toLowerCase() === code.toLowerCase());
  if (exact) return exact;
  const base = code.split('-')[0].toLowerCase();
  return voices.find((v) => v.lang?.toLowerCase().startsWith(base)) || null;
}

/**
 * Calls onSilence once the mic has been quiet for SILENCE_MS after the user
 * started talking (or for START_GRACE_MS if they never do). Returns a cleanup.
 */
export function watchSilence(stream, onSilence) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return () => {};
  const ctx = new Ctx();
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 2048;
  ctx.createMediaStreamSource(stream).connect(analyser);
  const buf = new Float32Array(analyser.fftSize);
  const started = Date.now();
  let spoke = false;
  let lastSound = started;
  const timer = setInterval(() => {
    analyser.getFloatTimeDomainData(buf);
    let sum = 0;
    for (let i = 0; i < buf.length; i += 1) sum += buf[i] * buf[i];
    const now = Date.now();
    if (Math.sqrt(sum / buf.length) > SPEECH_LEVEL) {
      spoke = true;
      lastSound = now;
    }
    if (spoke ? now - lastSound >= SILENCE_MS : now - started >= START_GRACE_MS) onSilence();
  }, 100);
  return () => {
    clearInterval(timer);
    ctx.close().catch(() => {});
  };
}

/** Which recognizer a recording will use: 'server' (our backend: Groq Whisper or local faster-whisper) or,
 *  only without MediaRecorder and outside secure mode, 'browser' (Google, via Chrome). */
export function recognizerFor(secure) {
  if (HAS_RECORDER) return 'server';
  return !secure && SR ? 'browser' : null;
}

// Language sent to the recognizer (user rule): tn / ar -> forced Arabic (a short Derja utterance gives detection too
// little signal); fr / en -> 'auto', because a Tunisian with a French interface speaks Derja more often than French
// and the backend's restricted fr/ar/en probe (+ second pass) decides better than the selector. An explicit user
// action ("transcribe this as French") can still force a language through forceSttLang.
export function sttLang(uiLang, forced = null) {
  if (forced) return forced;
  return uiLang === 'tn' || uiLang === 'ar' ? uiLang : 'auto';
}

export function useVoice({ lang, onFinal, secure = false }) {
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [interim, setInterim] = useState('');
  const [speakingId, setSpeakingId] = useState(null);
  const [autoplayBlocked, setAutoplayBlocked] = useState(null); // { id, text, opts } | null
  const [error, setError] = useState(null); // 'unavailable' | 'denied' | 'busy' | null
  const [dialectNotice, setDialectNotice] = useState(false);
  const [noLocalVoice, setNoLocalVoice] = useState(false);
  // Why the server voice was not used for the last reply: 'secure' (refused on purpose, the text stays on the
  // machine) or 'offline' (the voice service could not be reached). null when the server voice played.
  const [voiceNotice, setVoiceNotice] = useState(null);
  const [lastSttPath, setLastSttPath] = useState(null); // 'groq_whisper' | 'faster_whisper' (from the response)
  const recRef = useRef(null);
  const recognitionGenRef = useRef(0);
  const listeningIntentRef = useRef(false);
  const recognitionAbortRef = useRef(null);
  const recordingCleanupRef = useRef(null);
  const maxRecordTimerRef = useRef(null);
  const mediaRef = useRef(null);
  const audioRef = useRef(null);
  const audioUrlRef = useRef(null);
  const speechGenRef = useRef(0);
  const queueRef = useRef([]); // [{ id, text, opts }]
  const playingQueueRef = useRef(false);
  const forceSttLangRef = useRef(null); // set by an explicit user action only
  const finalRef = useRef(onFinal);
  finalRef.current = onFinal;

  const recognizer = recognizerFor(secure);
  const sttSupported = !!recognizer;
  const secureContext = typeof window !== 'undefined' && (window.isSecureContext || location.hostname === 'localhost');

  const cleanupAudio = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.onended = null;
      audioRef.current.onerror = null;
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      try {
        URL.revokeObjectURL(audioUrlRef.current);
      } catch {
        /* ignore */
      }
      audioUrlRef.current = null;
    }
  }, []);

  // Some browsers load voices asynchronously.
  useEffect(() => {
    if (!window.speechSynthesis) return undefined;
    const noop = () => {};
    window.speechSynthesis.addEventListener?.('voiceschanged', noop);
    window.speechSynthesis.getVoices();
    return () => window.speechSynthesis.removeEventListener?.('voiceschanged', noop);
  }, []);

  const stopSpeaking = useCallback(() => {
    speechGenRef.current += 1;
    queueRef.current = [];
    playingQueueRef.current = false;
    window.speechSynthesis?.cancel();
    cleanupAudio();
    setSpeakingId(null);
    setAutoplayBlocked(null);
  }, [cleanupAudio]);

  const stopListening = useCallback(() => {
    recRef.current?.stop?.();
    if (mediaRef.current?.state === 'recording') mediaRef.current.stop();
  }, []);

  const cancelListening = useCallback(() => {
    listeningIntentRef.current = false;
    recognitionGenRef.current += 1;
    recognitionAbortRef.current?.abort();
    clearTimeout(maxRecordTimerRef.current);
    recRef.current?.abort?.();
    if (mediaRef.current?.state === 'recording') mediaRef.current.stop();
    recordingCleanupRef.current?.();
    recordingCleanupRef.current = null;
    setListening(false);
    setTranscribing(false);
  }, []);

  // MediaRecorder -> our faster-whisper (auto language). The only path in secure mode.
  const recordToServer = useCallback(async (gen) => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (gen !== recognitionGenRef.current) { stream.getTracks().forEach((tr) => tr.stop()); return; }
      const chunks = [];
      const mr = new MediaRecorder(stream);
      const stopSilenceWatch = watchSilence(stream, () => mr.state === 'recording' && mr.stop());
      recordingCleanupRef.current = () => { stopSilenceWatch(); stream.getTracks().forEach((tr) => tr.stop()); };
      mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      mr.onstop = async () => {
        stopSilenceWatch();
        stream.getTracks().forEach((tr) => tr.stop());
        clearTimeout(maxRecordTimerRef.current);
        if (gen !== recognitionGenRef.current) return;
        listeningIntentRef.current = false;
        setListening(false);
        if (!chunks.length) return;
        setTranscribing(true);
        try {
          const controller = new AbortController();
          recognitionAbortRef.current = controller;
          const res = await transcribe(new Blob(chunks, { type: mr.mimeType }), sttLang(lang, forceSttLangRef.current), { signal: controller.signal, secure });
          if (gen !== recognitionGenRef.current) return;
          setLastSttPath(res?.stt_path || null);
          if (res?.ok && res.text) {
            const parsed = voiceResult(res);
            // How it was heard, shown under the voice bubble: path, language forced, raw text before corrections.
            const stt = { path: res.stt_path, lang_sent: res.language_forced || null, raw: (res.raw_text || '').slice(0, 2000), ms: res.latency_ms ?? null };
            finalRef.current?.(parsed.text, { ...parsed.metadata, stt });
          } else {
            setError('unavailable');
          }
        } catch (e) {
          if (gen === recognitionGenRef.current) setError(e?.status === 503 ? 'busy' : 'unavailable');
        } finally {
          if (gen === recognitionGenRef.current) setTranscribing(false);
        }
      };
      mediaRef.current = mr;
      mr.start();
      setListening(true);
      maxRecordTimerRef.current = setTimeout(() => mr.state === 'recording' && mr.stop(), 30000);
    } catch {
      if (gen === recognitionGenRef.current) listeningIntentRef.current = false;
      setError('denied');
    }
  }, [lang, secure]);

  const startListening = useCallback(async () => {
    cancelListening();
    const gen = recognitionGenRef.current;
    // Immediately interrupt any active TTS playback before recording
    stopSpeaking();
    setError(null);
    setInterim('');
    if (!secureContext || !recognizer) {
      setError('unavailable');
      return;
    }
    listeningIntentRef.current = true;
    if (recognizer === 'server') {
      await recordToServer(gen);
      return;
    }

    const meta = LANG_BY_CODE[lang] || { speech: lang || 'fr-FR' };
    const rec = new SR();
    rec.lang = meta.speech;
    rec.interimResults = true;
    // Continuous: the browser's own end-of-speech cut (~1-2 s) is too short,
    // so we end the dictation ourselves after SILENCE_MS without new words.
    rec.continuous = true;
    rec.maxAlternatives = 1;
    // Keep the whole transcript heard so far. Some browsers end recognition
    // (user presses stop, silence timeout) without ever flagging a result as
    // final: the last interim text is then what the user said.
    let heard = '';
    let silenceTimer = null;
    const recStarted = Date.now();
    let failed = false;
    const stopAfter = (ms) => {
      clearTimeout(silenceTimer);
      silenceTimer = setTimeout(() => rec.stop(), ms);
    };
    rec.onresult = (e) => {
      let txt = '';
      for (let i = 0; i < e.results.length; i += 1) txt += e.results[i][0].transcript;
      heard = txt;
      setInterim(txt);
      stopAfter(SILENCE_MS);
    };
    rec.onerror = (e) => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') setError('denied');
      else if (e.error === 'network' || e.error === 'language-not-supported') failed = true; // -> server fallback
      else if (e.error !== 'no-speech' && e.error !== 'aborted') setError('unavailable');
    };
    rec.onend = () => {
      clearTimeout(silenceTimer);
      if (gen !== recognitionGenRef.current) return;
      recRef.current = null;
      setInterim('');
      if (failed && HAS_RECORDER) {
        recordToServer(gen); // the browser recognizer is down: record and send to our faster-whisper
        return;
      }
      listeningIntentRef.current = false;
      setListening(false);
      if (heard.trim()) {
        const stt = { path: 'browser', lang_sent: rec.lang || null, raw: heard.trim().slice(0, 2000), ms: Date.now() - recStarted };
        finalRef.current?.(heard.trim(), { provenance: 'voice', stt });
      }
    };
    recRef.current = rec;
    try {
      rec.start();
      setListening(true);
      stopAfter(START_GRACE_MS);
    } catch {
      if (HAS_RECORDER) {
        await recordToServer(gen);
      } else {
        listeningIntentRef.current = false;
        setError('unavailable');
      }
    }
  }, [lang, secureContext, recognizer, stopSpeaking, cancelListening, recordToServer]);

  const playSingleItem = useCallback(
    async (item, gen) => {
      if (listeningIntentRef.current) return false;
      const { id, text, opts = {} } = item;
      const code = opts.replyLang || lang || 'fr';
      const meta =
        LANG_BY_CODE[code] ||
        (code === 'tn'
          ? { speech: 'ar-TN', ttsFallback: 'ar-SA' }
          : { speech: code, ttsFallback: null });
      const clean = speakableText(text);
      if (!clean) return true;
      if (gen !== speechGenRef.current) return false;
      setSpeakingId(id);

      // Server voice (edge-tts) only outside secure mode: it sends the text to Microsoft.
      if (secure) setVoiceNotice('secure');
      if (!secure) {
        try {
          const url = await synthesize({
            text: clean,
            lang: code,
            script: opts.script || (code === 'tn' ? 'arabizi' : code === 'ar' ? 'arabic' : 'latin'),
            secure,
          });
          if (gen !== speechGenRef.current) {
            if (url) URL.revokeObjectURL(url);
            return false;
          }
          if (url) {
            setVoiceNotice(null);
            cleanupAudio();
            const a = new Audio(url);
            audioRef.current = a;
            audioUrlRef.current = url;
            return await new Promise((resolve) => {
              a.onended = () => {
                cleanupAudio();
                resolve(true);
              };
              a.onerror = () => {
                cleanupAudio();
                resolve(true);
              };
              a.play().catch((err) => {
                cleanupAudio();
                if (gen === speechGenRef.current) {
                  // Autoplay blocked by browser policy -> expose non-blocking one-click Replay
                  if (err?.name === 'NotAllowedError' || String(err?.message || '').toLowerCase().includes('play')) {
                    setAutoplayBlocked({ id, text: opts.fullText || text, opts });
                    setSpeakingId(null);
                    resolve(false);
                    return;
                  }
                }
                resolve(true);
              });
            });
          }
        } catch (err) {
          // 403 TTS_REFUSED_SECURE_MODE: the backend runs in secure mode. Status 0: network down / offline.
          if (err?.status === 403) setVoiceNotice('secure');
          else if (err?.status === 0 || err?.message === 'network' || !navigator.onLine) setVoiceNotice('offline');
          else setVoiceNotice(null);
          /* fall back to the browser voice below */
        }
      }

      if (gen !== speechGenRef.current) return false;
      if (!window.speechSynthesis) return true;
      return await new Promise((resolve) => {
        let voice = pickVoice(meta.speech, secure);
        let usedLang = meta.speech;
        const isDialect = !!meta.ttsFallback;
        if (isDialect && (!voice || !voice.lang.toLowerCase().startsWith(meta.speech.toLowerCase()))) {
          voice = pickVoice(meta.ttsFallback, secure) || voice;
          usedLang = meta.ttsFallback;
          setDialectNotice(true);
        } else {
          setDialectNotice(false);
        }
        if (secure && !voice) {
          // No local voice for this language: stay silent rather than let the browser pick a remote one.
          setNoLocalVoice(true);
          resolve(true);
          return;
        }
        setNoLocalVoice(false);
        const u = new SpeechSynthesisUtterance(clean);
        u.lang = usedLang;
        if (voice) u.voice = voice;
        u.rate = 1;
        u.onend = () => resolve(true);
        u.onerror = () => resolve(true);
        window.speechSynthesis.speak(u);
      });
    },
    [lang, secure, cleanupAudio]
  );

  const drainQueue = useCallback(
    async (gen) => {
      if (playingQueueRef.current) return;
      playingQueueRef.current = true;
      try {
        while (queueRef.current.length > 0 && gen === speechGenRef.current) {
          const next = queueRef.current.shift();
          const ok = await playSingleItem(next, gen);
          if (!ok) {
            queueRef.current = [];
            break;
          }
        }
      } finally {
        playingQueueRef.current = false;
        if (gen === speechGenRef.current && queueRef.current.length === 0) {
          setSpeakingId(null);
        }
      }
    },
    [playSingleItem]
  );

  const speak = useCallback(
    async (id, text, opts = {}) => {
      stopSpeaking();
      const gen = speechGenRef.current;
      queueRef.current.push({ id, text, opts });
      await drainQueue(gen);
    },
    [stopSpeaking, drainQueue]
  );

  // On unmount, stop only what this hook started.
  const speakingRef = useRef(null);
  speakingRef.current = speakingId;
  useEffect(() => () => {
    recognitionGenRef.current += 1;
    recognitionAbortRef.current?.abort();
    recordingCleanupRef.current?.();
    clearTimeout(maxRecordTimerRef.current);
    speechGenRef.current += 1;
    queueRef.current = [];
    recRef.current?.abort?.();
    if (mediaRef.current?.state === 'recording') mediaRef.current.stop();
    if (speakingRef.current) window.speechSynthesis?.cancel();
    cleanupAudio();
  }, [cleanupAudio]);

  return {
    listening, transcribing, interim, error, setError, startListening, stopListening, cancelListening,
    speak, stopSpeaking, speakingId, autoplayBlocked, dialectNotice, noLocalVoice, voiceNotice, recognizer, lastSttPath,
    forceSttLang: (code) => { forceSttLangRef.current = code || null; },
    sttSupported: sttSupported && secureContext,
    ttsSupported: !!window.speechSynthesis || !secure,
  };
}
