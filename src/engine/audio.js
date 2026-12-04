// Звуки через WebAudio. Браузер разрешает звук только после первого клика или клавиши —
// до этого файлы просто скачиваются, а включается всё при первом нажатии.

/**
 * sounds — { имя: 'путь/к/файлу.wav' }, volume — общая громкость 0..1.
 * play(имя, { volume, pitch, vary }) — vary: случайный разброс высоты, чтобы удары не звучали одинаково.
 */
export function createAudio(sounds = {}, volume = 0.7, bust = (u) => u) {
  const raw = {};      // скачанные файлы (ещё не разобранные)
  const buffers = {};  // готовые к проигрыванию
  let ctx = null, master = null;

  for (const [name, url] of Object.entries(sounds)) {
    raw[name] = fetch(bust(url)).then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null);
  }

  const start = () => {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      ctx = new AC();
      master = ctx.createGain();
      master.gain.value = volume;
      master.connect(ctx.destination);
      for (const [name, p] of Object.entries(raw)) {
        p.then((data) => data && ctx.decodeAudioData(data))
          .then((buf) => { if (buf) buffers[name] = buf; })
          .catch((e) => console.warn('Звук не разобрался:', name, e));
      }
    }
    if (ctx.state === 'suspended') ctx.resume();
  };
  window.addEventListener('pointerdown', start);
  window.addEventListener('keydown', start);

  return {
    play(name, { volume: v = 1, pitch = 1, vary = 0.06 } = {}) {
      const buf = buffers[name];
      if (!ctx || !buf || ctx.state !== 'running') return;
      const src = ctx.createBufferSource();
      src.buffer = buf;
      src.playbackRate.value = pitch * (1 + (Math.random() * 2 - 1) * vary);
      const g = ctx.createGain();
      g.gain.value = v;
      src.connect(g).connect(master);
      src.start();
    },
  };
}
