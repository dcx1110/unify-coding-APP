(function () {
  'use strict';
  const UC = window.UC;
  const { icon, esc } = UC;
  const sessions = new Map();
  UC.hasTerminal = alias => [...sessions.values()].some(s => s.alias === alias && !s.done);
  let current, page;

  function tellHost() {
    const count = [...sessions.values()].filter(s => !s.done).length;
    window.webkit?.messageHandlers?.ucRunning?.postMessage(count);
  }

  function disconnect(s, err, action) {
    if (s.removed || s.done || s.error) return;
    s.error = `${action}失败，${String(err?.message || err || '连接已中断')}`;
    s.epoch++;
    clearTimeout(s.timer);
    tellHost();
    redraw();
  }

  async function poll(s) {
    if (s.reading || s.done || s.removed || s.error) return;
    s.reading = true;
    let delay = 140;
    try {
      const result = await UC.rpc('read', {key: s.key, offset: s.offset});
      if (s.removed) return;
      if (result.gap) s.term.writeln('\r\n\x1b[0m[部分历史输出已超出缓冲区]');
      if (result.data) {
        const raw = atob(result.data);
        const bytes = Uint8Array.from(raw, char => char.charCodeAt(0));
        await new Promise(resolve => s.term.write(bytes, resolve));
        delay = 25;
      }
      if (s.removed) return;
      s.offset = result.next;
      if (result.done) {
        s.done = true;
        s.epoch++;
        s.error = '';
        s.term.options.disableStdin = true;
        tellHost();
        redraw();
      }
    } catch (err) {
      disconnect(s, err, '读取输出');
    } finally {
      s.reading = false;
      if (!s.removed && !s.done && !s.error) s.timer = setTimeout(() => poll(s), delay);
    }
  }

  // Serialize paste, keystrokes and resizes. Never replay input across reconnections.
  function send(s, op, payload) {
    if (s.error || s.done || s.removed || s.closing) return;
    const epoch = s.epoch;
    s.queue = s.queue.then(async () => {
      if (s.epoch !== epoch || s.removed || s.closing) return;
      try {
        await UC.rpc(op, {key: s.key, ...payload});
      } catch (err) {
        if (epoch === s.epoch) disconnect(s, err, op === 'input' ? '发送输入' : '调整尺寸');
      }
    });
  }

  function fit(s) {
    const el = s?.el;
    if (!el?.isConnected || el.clientWidth < 30 || el.clientHeight < 30 || s.removed) return;
    if (s.addon) s.addon.fit();
    else {
      const term = s.term;
      const screen = el.querySelector('.xterm-screen');
      const cell = term._core?._renderService?.dimensions?.css?.cell;
      const w = cell?.width || screen?.clientWidth / term.cols;
      const h = cell?.height || screen?.clientHeight / term.rows;
      if (!(w > 0 && h > 0)) return;
      const cols = Math.max(2, Math.floor((el.clientWidth - 16) / w));
      const rows = Math.max(1, Math.floor(el.clientHeight / h));
      if (cols !== term.cols || rows !== term.rows) term.resize(cols, rows);
    }
    const {cols, rows} = s.term;
    if (s.size !== `${cols}x${rows}` && !s.error && !s.done) {
      s.size = `${cols}x${rows}`;
      send(s, 'size', {cols, rows});
    }
  }
  const observer = new ResizeObserver(entries => {
    if (current && entries.some(entry => entry.target === current.el)) fit(current);
  });

  function mount(s, slot) {
    if (slot.firstElementChild !== s.el) slot.replaceChildren(s.el);
    if (!s.opened) {
      s.term.open(s.el);
      s.opened = true;
      s.term.onData(text => send(s, 'input', {text}));
      observer.observe(s.el);
      poll(s);
    }
    requestAnimationFrame(() => {
      if (current !== s || !s.el.isConnected) return;
      fit(s);
      if (!s.done && !s.error && !page.querySelector('dialog[open]')) s.term.focus();
    });
  }

  function create() {
    UC.newChat({host: UC.S.host, mode: 'terminal'});
  }

  function confirmClose(s) {
    const dlg = page.querySelector('dialog');
    const ok = dlg.querySelector('.lt-confirm');
    dlg.querySelector('p').textContent = s.done
      ? '关闭后将丢弃此标签页的终端输出。'
      : `将结束 ${s.alias} 上的会话，正在运行的进程可能会中断。`;
    dlg.querySelector('.lt-cancel').onclick = () => dlg.close();
    dlg.oncancel = e => { if (s.closing) e.preventDefault(); };
    ok.onclick = async () => {
      if (s.closing || s.removed) return;
      s.closing = true;
      ok.disabled = dlg.querySelector('.lt-cancel').disabled = true;
      try {
        await UC.rpc('close', {key: s.key});
        s.removed = true;
        clearTimeout(s.timer);
        sessions.delete(s.key);
        observer.unobserve(s.el);
        s.term.dispose();
        s.el.remove();
        if (current === s) current = [...sessions.values()].at(-1);
        tellHost();
      } catch (err) {
        UC.toast('关闭失败，' + String(err?.message || err));
      } finally {
        s.closing = false;
        ok.disabled = dlg.querySelector('.lt-cancel').disabled = false;
        dlg.close();
        redraw();
      }
    };
    dlg.showModal();
  }

  function redraw() {
    if (!page) return;
    const bar = page.querySelector('.lt-tabs');
    const info = page.querySelector('.lt-info');
    const slot = page.querySelector('.lt-slot');
    const status = page.querySelector('.lt-status');
    const warning = page.querySelector('.lt-warning');
    const s = current;
    bar.replaceChildren();
    for (const session of sessions.values()) {
      const tab = document.createElement('button');
      tab.className = 'lt-tab' + (session === s ? ' lt-selected' : '');
      tab.setAttribute('aria-pressed', String(session === s));
      tab.innerHTML = `${icon('terminal', 15)}<span>${esc(session.alias === '@local' ? '这台 Mac' : String(session.alias))} · ${esc(String(session.agent || 'Shell'))}</span><i class="${session.done ? 'lt-done' : session.error ? 'lt-error' : ''}"></i>`;
      tab.onclick = () => { current = session; redraw(); };
      bar.append(tab);
    }
    const active = bar.querySelector('.lt-selected');
    if (active) {
      if (active.offsetLeft < bar.scrollLeft) bar.scrollLeft = active.offsetLeft;
      if (active.offsetLeft + active.offsetWidth > bar.scrollLeft + bar.clientWidth)
        bar.scrollLeft = active.offsetLeft + active.offsetWidth - bar.clientWidth;
    }
    info.hidden = !s;
    warning.hidden = !s?.error;
    page.querySelector('.lt-close').disabled = !s;
    if (!s) {
      bar.innerHTML = '<strong>终端</strong>';
      slot.innerHTML = `<div class="lt-empty">${icon('terminal', 36)}<h2>尚未打开终端</h2><p>选择本机或远程主机，启动交互式会话。</p><button class="btn primary">${icon('plus', 15)}新建终端</button></div>`;
      slot.querySelector('button').onclick = create;
      return;
    }
    const selectedHost = UC.S.hosts.find(h => h.alias === s.alias);
    if (page.isConnected && selectedHost && UC.S.host !== selectedHost.id) {
      UC.S.host = selectedHost.id; UC.rail(); UC.status();
    }
    status.textContent = s.done ? '已结束' : s.error ? '连接中断' : '运行中';
    info.querySelector('.lt-dir').textContent = String(s.cwd || '~');
    if (s.error) {
      warning.querySelector('span').textContent = s.error + '。未确认的输入不会重发。';
      warning.querySelector('button').onclick = () => {
        s.error = '';
        s.size = '';
        redraw();
        poll(s);
      };
    }
    mount(s, slot);
  }

  UC.openTerm = meta => {
    if (!sessions.has(meta.key)) {
      const el = document.createElement('div');
      el.className = 'lt-screen';
      const term = new window.Terminal({
        fontFamily: 'Menlo, Monaco, monospace', fontSize: 13, lineHeight: 1.23,
        cursorBlink: true, cursorStyle: 'block', scrollback: 8000,
        theme: {background:'#101827', foreground:'#e0e8f6', cursor:'#98baff', selectionBackground:'#365783', blue:'#80acff', green:'#70dcb2'}
      });
      const addon = window.FitAddon?.FitAddon ? new window.FitAddon.FitAddon() : null;
      if (addon) term.loadAddon(addon);
      sessions.set(meta.key, {...meta, el, term, addon, epoch:0, offset:0, queue:Promise.resolve()});
    }
    current = sessions.get(meta.key);
    tellHost();
    UC.go('terminal');
    if (page?.isConnected) redraw();
  };

  UC.pages.terminal = root => {
    root.innerHTML = `<section class="lt-page">
      <header class="lt-bar">
        <div class="lt-tabs"></div>
        <button class="btn lt-new">${icon('plus', 15)}新建终端</button>
        <button class="iconbtn lt-close" title="关闭当前终端" aria-label="关闭当前终端">${icon('x', 16)}</button>
      </header>
      <div class="lt-warning" hidden><span></span><button class="btn">重新连接</button></div>
      <div class="lt-slot"></div>
      <footer class="lt-info" hidden><b class="lt-status"></b>${icon('folder', 14)}<span class="lt-dir"></span></footer>
      <dialog class="lt-dialog"><h3>关闭终端？</h3><p></p>
        <div><button class="btn lt-cancel" autofocus>取消</button><button class="btn lt-confirm">关闭终端</button></div>
      </dialog>
    </section>`;
    page = root.querySelector('.lt-page');
    page.querySelector('.lt-new').onclick = create;
    page.querySelector('.lt-close').onclick = () => { if (current) confirmClose(current); };
    redraw();
  };
})();
