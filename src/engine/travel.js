// Переходы между локациями (наш мир ↔ Долина Тлеющего Света). Каждая локация грузится отдельно:
// переход — это затемнение экрана и загрузка страницы с другим адресом (?vale — долина), а в адресе
// ?at=… — где появиться (arrivals локации). Пока грузится, экран чёрный; когда готово — светлеет.
//
// Проход (portal): { id, to: 'vale' | 'world', arrive — куда в другой локации, x, z } и форма:
//   r — круг радиуса r, или ax, az (куда ведёт проход), halfW, halfD — прямоугольник между колоннами.

const FADE = 0.6; // с

/** Адрес из параметров: флаги без «=» (?vale&debug, а не ?vale=&debug=). */
function query(params) {
  const s = [...params].map(([k, v]) => (v === '' ? encodeURIComponent(k) : `${encodeURIComponent(k)}=${encodeURIComponent(v)}`)).join('&');
  return `${location.pathname}${s ? '?' + s : ''}`;
}

/** Чёрный экран поверх игры (под надписью «Загрузка…»). На старте после перехода — сразу чёрный. */
export function createFade(beforeEl) {
  const el = document.createElement('div');
  Object.assign(el.style, { position: 'fixed', inset: '0', background: '#000', pointerEvents: 'none',
    opacity: '0', transition: `opacity ${FADE}s ease` });
  document.body.insertBefore(el, beforeEl ?? null);
  const params = new URLSearchParams(location.search);
  if (params.has('at')) {
    el.style.transition = 'none'; el.style.opacity = '1';
    if (beforeEl) beforeEl.style.background = '#000';   // заставка «Загрузка…» — тоже на чёрном
  }
  return {
    /** Игра загрузилась: убрать черноту. Адрес без ?at — чтобы обновление страницы не повторяло прибытие. */
    show() {
      requestAnimationFrame(() => { el.style.transition = `opacity ${FADE * 1.4}s ease`; el.style.opacity = '0'; });
      if (params.has('at')) { params.delete('at'); history.replaceState(null, '', query(params)); }
    },
    /** Затемнить и перейти по адресу. */
    goTo(url) {
      el.style.transition = `opacity ${FADE}s ease`; el.style.opacity = '1';
      setTimeout(() => { location.href = url; }, FADE * 1000 + 50);
    },
  };
}

/** Где появиться после перехода: arrivals[?at], иначе null. */
export function arrivalFromUrl(arrivals = {}) {
  const at = new URLSearchParams(location.search).get('at');
  return at && arrivals[at] ? arrivals[at] : null;
}

/**
 * Проверка проходов: check(pos) раз в кадр. Срабатывает, когда герой зашёл в проход, — но только
 * если до этого был вне его (после прибытия рядом с проходом сразу назад не перебросит).
 */
export function createPortals(portals = [], fade) {
  let armed = false, gone = false;
  const inside = (p, pos) => {
    const dx = pos.x - p.x, dz = pos.z - p.z;
    if (p.r) return dx * dx + dz * dz < p.r * p.r;
    const along = dx * p.ax + dz * p.az, across = -dx * p.az + dz * p.ax;
    return Math.abs(along) < p.halfD && Math.abs(across) < p.halfW;
  };
  return {
    check(pos) {
      if (gone) return;
      const hit = portals.find((p) => inside(p, pos));
      if (!hit) { armed = true; return; }
      if (!armed) return;
      gone = true;
      const params = new URLSearchParams(location.search);
      if (hit.to === 'vale') params.set('vale', ''); else params.delete('vale');
      params.set('at', hit.arrive);
      fade.goTo(query(params));
    },
  };
}
