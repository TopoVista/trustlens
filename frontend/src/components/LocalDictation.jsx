import React, {useEffect, useRef, useState} from 'react';

const STOP_MS = 30000;
const OPTIONS = {langs: ['en-US'], processLocally: true};

export function createLocalDictation({Recognition, onTranscript, onStatus, schedule = setTimeout, clear = clearTimeout}) {
  let sequence = 0, active = null, timer = null, busy = false;
  const finish = (status, notify = true) => {
    sequence++;
    busy = false;
    if (timer !== null) { clear(timer); timer = null; }
    const recognition = active;
    active = null;
    if (recognition) {
      recognition.onresult = recognition.onerror = recognition.onend = null;
      try { recognition.abort(); } catch { /* browser already ended */ }
    }
    if (notify) onStatus(status);
  };
  async function start() {
    if (busy) return;
    const run = ++sequence;
    busy = true;
    onStatus('checking');
    timer = schedule(() => finish('timeout'), STOP_MS);
    try {
      if (typeof Recognition !== 'function' || typeof Recognition.available !== 'function') {
        finish('unavailable'); return;
      }
      const recognition = new Recognition();
      if (!('processLocally' in recognition)) { finish('unavailable'); return; }
      recognition.processLocally = true;
      if (recognition.processLocally !== true) { finish('unavailable'); return; }
      const availability = await Recognition.available(OPTIONS);
      if (run !== sequence) return;
      if (availability !== 'available') { finish('unavailable'); return; }
      recognition.lang = 'en-US';
      recognition.interimResults = false;
      recognition.continuous = true;
      if (recognition.processLocally !== true) { finish('unavailable'); return; }
      const seen = new Set();
      let remaining = 4000;
      recognition.onresult = event => {
        if (run !== sequence) return;
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const result = event.results[i];
          if (!result.isFinal || seen.has(i)) continue;
          seen.add(i);
          const text = String(result[0]?.transcript || '').trim().slice(0, remaining);
          if (text) { remaining -= text.length; onTranscript(text); }
          if (!remaining) { finish('limit'); return; }
        }
      };
      recognition.onerror = () => { if (run === sequence) finish('error'); };
      recognition.onend = () => { if (run === sequence) finish('done'); };
      active = recognition;
      recognition.start();
      if (run === sequence) onStatus('listening');
    } catch {
      if (run === sequence) finish('unavailable');
    }
  }
  return {start, stop: () => finish('done'), dispose: () => finish('idle', false)};
}

const MESSAGES = {
  idle: 'Dictate locally, then review and submit the text yourself.',
  checking: 'Checking whether English on-device recognition is available…',
  listening: 'Listening on-device. Select Stop when finished (30 seconds maximum).',
  unavailable: 'On-device English dictation is not available. Type your question instead.',
  error: 'Dictation stopped. Edit your text or try typing.',
  done: 'Dictation stopped. Review and edit the text before verifying.',
  timeout: 'Dictation stopped after 30 seconds. Review your text.',
  limit: 'Dictation text limit reached. Review your text before verifying.'
};

export default function LocalDictation({enabled, onTranscript}) {
  const [status, setStatus] = useState('idle');
  const running = useRef(null);
  const latest = useRef({enabled, onTranscript});
  latest.current = {enabled, onTranscript};
  useEffect(() => {
    setStatus('idle');
    if (!enabled) return undefined;
    const controller = createLocalDictation({
      Recognition: globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition,
      onTranscript: text => { if (latest.current.enabled) latest.current.onTranscript(text); },
      onStatus: setStatus
    });
    running.current = controller;
    return () => { running.current = null; controller.dispose(); };
  }, [enabled]);
  const busy = status === 'checking' || status === 'listening';
  return React.createElement('div', {className:'mt-3 flex flex-wrap items-center gap-2'},
    React.createElement('button', {
      type:'button', disabled:!enabled, 'aria-pressed':busy,
      className:'tl-secondary px-3 py-2 text-xs font-semibold min-h-11 disabled:opacity-45',
      onClick:() => busy ? running.current?.stop() : running.current?.start()
    }, busy ? 'Stop dictation' : 'Dictate locally'),
    React.createElement('p', {role:'status', className:'text-xs text-trust-muted leading-5'}, MESSAGES[status]));
}
