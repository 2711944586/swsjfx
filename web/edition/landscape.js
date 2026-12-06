(() => {
  if (!window.HTMLDialogElement?.prototype.showModal) return;
  const portrait = matchMedia('screen and (max-width: 599px) and (pointer: coarse) and (orientation: portrait)');
  let notice;

  function update() {
    if (!portrait.matches) {
      if (notice?.open) notice.close();
      return;
    }
    if (!notice) {
      notice = document.createElement('dialog');
      notice.className = 'landscape-notice';
      notice.setAttribute('aria-labelledby', 'landscape-title');
      notice.setAttribute('aria-describedby', 'landscape-hint');
      notice.innerHTML = `
        <svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <rect x="7" y="21" width="34" height="21" rx="3"/>
          <path d="M35 30v3M11 16a12 12 0 0 1 21-6l4 4m0-7v7h-7"/>
        </svg>
        <h2 id="landscape-title">请横屏浏览</h2>
        <p id="landscape-hint">将手机横过来继续。若屏幕未旋转，请先关闭竖屏锁定。</p>`;
      // Keep the current page and any underlying chart dialog intact while rotating.
      notice.addEventListener('cancel', event => event.preventDefault());
      document.body.append(notice);
    }
    if (!notice.open) notice.showModal();
  }

  portrait.addEventListener('change', update);
  update();
})();
