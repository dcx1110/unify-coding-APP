// Installed by the macOS host in an isolated WebKit world. Only the direct,
// loopback session frame has this structure and the current hub's origin.
((hub, logo) => {
  if (window === top || parent !== top || location.protocol !== 'http:' ||
      location.hostname !== '127.0.0.1' || location.pathname !== '/' ||
      location.origin === hub || document.querySelector('meta[name="deck-hub"]')?.content !== hub) return;

  const link = document.querySelector('body > aside#side > .mast > a.brand');
  if (!link || !document.querySelector('#side > button#new')) return;

  // Retain the original link and handlers. The only markup we add is our
  // bundled SVG, shared with the outer sidebar.
  const icon = new DOMParser().parseFromString(logo, 'image/svg+xml').documentElement;
  if (icon.localName !== 'svg') return;
  const product = 'Unify Coding';
  icon.removeAttribute('aria-label');
  icon.setAttribute('aria-hidden', 'true');
  Object.assign(icon.style, {
    background: 'transparent', padding: '0', borderRadius: '0',
    width: '27px', height: '27px', flex: 'none'
  });
  link.replaceChildren(document.importNode(icon, true), product);
  link.setAttribute('aria-label', product);
  link.style.gap = '8px';
  link.style.whiteSpace = 'nowrap';

  // The session renderer changes the title on selection and unread updates.
  // Keep user-defined titles and unread counts intact.
  const title = document.head.querySelector('title');
  if (!title) return;
  const syncTitle = () => {
    const current = document.title;
    const next = current.replace(/ · AgentDeck$/, ' · ' + product)
      .replace(/^AgentDeck · (会话管理|Sessions)$/, product + ' · $1');
    if (current !== next) document.title = next;
  };
  syncTitle();
  new MutationObserver(syncTitle).observe(title, {subtree: true, childList: true, characterData: true});
})(__UC_HUB__, __UC_LOGO__);
