// 在 Facebook 照片檢視器頁面中執行，翻完整組照片並記錄每張的心情總數。
// 結果存在 window.__res，完成時 window.__fin = true。
() => {
  window.__grab = () => {
    const cap = [...document.querySelectorAll('span,div')].find(e => e.children.length == 0 && /班\s*\d+\s*號/.test(e.innerText || ''));
    if (!cap) return { cap: 'ERR', total: null };
    let c = cap;
    for (let i = 0; i < 20 && c.parentElement; i++) { c = c.parentElement; if (c.querySelector('[aria-label*="看看誰"]')) break; }
    const btn = c.querySelector('[aria-label*="看看誰"]');
    let r = btn;
    for (let i = 0; i < 4 && r && !/\d/.test(r.innerText); i++) r = r.parentElement;
    const first = r ? r.innerText.split('\n').map(x => x.trim()).filter(x => /^\d[\d,]*$/.test(x))[0] : null;
    return { cap: cap.innerText.trim(), total: first };
  };
  window.__res = []; window.__fin = false;
  (async () => {
    const seen = new Set();
    const fbid = () => new URLSearchParams(location.search).get('fbid');
    let last = '';
    for (let k = 0; k < 50; k++) {
      let g, id;
      for (let t = 0; t < 15; t++) {
        await new Promise(r => setTimeout(r, 400));
        id = fbid(); g = __grab();
        if (id !== last && g.cap !== (__res.at(-1) || {}).cap) break;
      }
      await new Promise(r => setTimeout(r, 1200));
      g = __grab();
      if (seen.has(id)) break;
      seen.add(id); last = id;
      __res.push({ id, cap: g.cap, total: g.total });
      const next = document.querySelector('[aria-label="下一張相片"],[aria-label="下一張"],[aria-label="Next photo"]');
      if (next) next.click(); else document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    }
    window.__fin = true;
  })();
  return 'started';
}
