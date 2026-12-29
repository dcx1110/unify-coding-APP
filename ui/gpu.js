(() => {
  const UC = window.UC;
  const view = {
    mode: 'card', host: '', min: '', idle: false,
    cardSort: 'index', userSort: 'gb', folded: new Set(), opened: new Set(),
  };
  const pending = new Map();
  const known = Number.isFinite;
  const fmt = v => known(v) ? (v > 0 && v < .05 ? '＜0.1' : Number(v.toFixed(1)).toString()) : '—';
  const pct = v => known(v) ? fmt(v) + '%' : '—';
  const free = g => g.free;
  const complete = g => g.ownersKnown === true && [g.total, g.used, g.free, g.util].every(known);
  const idle = g => complete(g) && !g.owners.length && g.util === 0 && g.used === 0;
  const idleCount = all => all.length && all.every(g => complete(g) || g.owners.length) ? all.filter(idle).length : '—';
  const sum = (items, field) => items.reduce((n, item) => known(n) && known(field(item)) ? n + field(item) : null, 0);
  const ratio = (n, total) => known(n) && known(total) && total > 0 ? Math.max(0, Math.min(n / total * 100, 100)) : null;
  const sortKnown = (a,b,order) => known(a) && known(b) ? (a-b)*order : Number(known(b))-Number(known(a));
  const busyFirst = (a, b) => sortKnown(a.gb, b.gb, -1);
  const cardOrders = {
    index: ['显卡编号', (a, b) => a.index - b.index],
    free: ['可用显存从高到低', (a, b) => sortKnown(free(a), free(b), -1)],
    util: ['利用率从低到高', (a, b) => sortKnown(a.util, b.util, 1)]
  };
  const userOrders = {
    gb: ['显存占用从高到低', busyFirst],
    cards: ['显卡数从多到少', (a, b) => b.cards.length - a.cards.length],
    count: ['进程数从多到少', (a, b) => b.count - a.count]
  };

  UC.pages.gpu = root => {
    const { S, esc, icon } = UC;
    const hosts = S.hosts.filter(h => !h.local && h.monitor);
    const eligible = h => !h.local && h.monitor && (h.saved || h.online);
    const loading = h => h.gpuLoading || pending.has(h.id);
    const ready = h => !h.gpuError && h.online && h.gpuTime && h.gpus.length > 0;
    const current = () => hosts.filter(ready);
    const time = h => new Date(h.gpuTime).toTimeString().slice(0, 8);
    if (!hosts.some(h => h.id === view.host)) view.host = '';
    root.innerHTML = '<section class="gu-page" aria-labelledby="gu-title"></section>';
    const page = root.firstElementChild;
    const select = selector => page.querySelector(selector);
    const me = '<span class="gu-me">我</span>';
    const meter = (value, total, style = '') => {
      const width = ratio(value, total);
      return known(width) ? `<div class="gu-meter ${style}" aria-hidden="true"><i style="width:${width}%"></i></div>`
        : '<div class="gu-meter gu-unknown" title="数据不可用"></div>';
    };
    const option = (value, name, selected) =>
      `<option value="${esc(value)}"${value === selected ? ' selected' : ''}>${esc(name)}</option>`;
    const action = (host, card, compact = false) => {
      const label = `在 ${esc(host.name)} 的 GPU ${card.index} 上新建会话`;
      return `<button class="${compact ? 'gu-launch' : 'btn gu-chat'}" data-chat="${card.index}" data-host="${esc(host.id)}" title="${label}" aria-label="${label}">
        ${icon('message-square-plus', 15)}${compact ? '' : '新建会话'}</button>`;
    };
    function summary() {
      const online = current();
      const all = online.flatMap(h => h.gpus);
      const ownersKnown = all.length && online.every(h => h.user && h.gpus.every(g => g.ownersKnown));
      const mine = online.flatMap(h => h.gpus.flatMap(g => g.owners.filter(owner => owner.user === h.user)));
      const available = all.length ? sum(all, free) : null;
      const capacity = all.length ? sum(all, g => g.total) : null;
      const util = sum(all, g => g.util);
      const percent = all.length && known(util) ? Math.round(util / all.length) : '—';
      const metric = (glyph, name, value, unit, extra = '') =>
        `<div class="gu-metric"><div>${icon(glyph, 15)}${name}</div>
         <strong>${value}</strong> <span>${unit}</span>${extra}</div>`;
      return `<div class="gu-summary card" aria-label="全部在线 GPU 主机合计">
        ${metric('cpu', '空闲显卡', idleCount(all), all.length ? `/ ${all.length} 张` : '')}
        ${metric('memory-stick', '可用显存', fmt(available), all.length ? `/ ${fmt(capacity)} GiB` : '')}
        ${metric('activity', '平均利用率', percent, known(percent) ? '%' : '',
          all.length <= 12 && known(percent) ? `<div class="gu-hist" title="各卡利用率">${all.map(g =>
            `<i style="height:${Math.max(7, g.util)}%"></i>`).join('')}</div>` : '')}
        ${metric('user-round', '我的占用', ownersKnown ? fmt(sum(mine, o => o.gb)) : '—', ownersKnown ? `GiB · ${mine.length} 张卡` : '')}
      </div>`;
    }
    function toolbar() {
      const byCard = view.mode === 'card';
      const orders = byCard ? cardOrders : userOrders;
      const mode = (id, name, glyph) =>
        `<button data-mode="${id}" class="${view.mode === id ? 'active' : ''}" aria-pressed="${view.mode === id}">${icon(glyph, 15)}${name}</button>`;
      return `<div class="gu-tools">
        <div class="seg gu-switch" role="group" aria-label="查看方式">
          ${mode('card', '按显卡', 'layout-grid')}${mode('user', '按用户', 'users')}
        </div>
        ${byCard ? `<label class="gu-idle"><input type="checkbox" data-idle ${view.idle ? 'checked' : ''}>仅空闲</label>` : ''}
        <div class="gu-filters">
          <label class="gu-choice">${icon('server', 14)}
            <select class="field" aria-label="选择主机" data-select="host">
              ${option('', '全部主机', view.host)}${hosts.map(h => option(h.id, h.name, view.host)).join('')}
            </select>${icon('chevron-down', 13)}
          </label>
          <label class="gu-min">可用显存 ≥
            <input type="number" min="0" step="any" placeholder="0" data-min aria-label="最低可用显存（GiB）" value="${esc(view.min)}">GiB
          </label>
          <label class="gu-choice">${icon('arrow-down-wide-narrow', 15)}
            <select class="field" aria-label="排序" data-select="${view.mode}Sort">
              ${Object.entries(orders).map(([key, [name]]) => option(key, name, view[view.mode + 'Sort'])).join('')}
            </select>${icon('chevron-down', 13)}
          </label>
        </div>
      </div>`;
    }

    function ownerTag(host, g) {
      if (idle(g)) return '<span class="gu-free"><i></i>空闲</span>';
      const own = g.owners.find(o => o.user === host.user);
      const primary = own || [...g.owners].sort(busyFirst)[0];
      if (!primary) return `<span class="gu-owner">${!complete(g) ? '状态未知' : g.util ? '使用中' : '无计算进程'}</span>`;
      const names = g.owners.map(o => o.user).join('、');
      return `<span class="gu-owner" title="${esc(names)}">
        <span>${esc(primary.user)}</span>${own ? me : ''}${g.owners.length > 1 ? ` +${g.owners.length - 1}` : ''}
      </span>`;
    }
    function tile(host, g) {
      const label = `查看 ${esc(host.name)} · GPU ${g.index} 详情`;
      return `<article class="gu-tile card">
        <div class="gu-top">
          <button class="gu-detail" data-info="${g.index}" data-host="${esc(host.id)}" aria-label="${label}" title="${label}">GPU ${g.index}</button>
          ${ownerTag(host, g)}${action(host, g, true)}
        </div>
        <div class="gu-reading"><span>可用显存</span>
          <span><b>${fmt(free(g))}</b> / ${fmt(g.total)} GiB</span></div>
        ${meter(free(g), g.total, free(g) < g.total * .1 ? 'gu-low' : '')}
        <div class="gu-reading gu-usage"><span>利用率</span>
          ${meter(g.util, 100, 'gu-load')}<b>${pct(g.util)}</b></div>
      </article>`;
    }
    function server({ host, cards }) {
      const folded = view.folded.has(host.id);
      const models = [...new Set(cards.map(g => g.model))].join(' / ');
      const available = fmt(sum(cards, free));
      return `<section class="gu-host">
        <div class="gu-bar"><button class="gu-heading" data-fold="${esc(host.id)}" aria-expanded="${!folded}">
          ${icon(folded ? 'chevron-right' : 'chevron-down', 15)}
          <span class="gu-server-icon">${icon('server', 16)}</span>
          <strong>${esc(host.name)}</strong><span class="gu-model" title="${esc(models)}">${esc(models)} × ${cards.length}</span>
          <span class="gu-rule"></span>
          <span>${idleCount(cards)} 张空闲</span><i></i>
          <span>${available} GiB 可用</span>
        </button><span class="gu-stamp">${time(host)}</span>${retry(host)}</div>
        ${folded ? '' : `<div class="gu-grid">${cards.map(g => tile(host, g)).join('')}</div>`}
      </section>`;
    }
    function byUser(groups) {
      const users = new Map();
      for (const { host, cards } of groups) {
        for (const g of cards) {
          for (const owner of g.owners) {
            const name = owner.user || '未知用户';
            if (!users.has(name)) users.set(name, { name, mine: false, gb: 0, count: 0, cards: [] });
            const u = users.get(name);
            u.mine ||= name === host.user;
            u.gb = known(u.gb) && known(owner.gb) ? u.gb + owner.gb : null;
            u.count += owner.count;
            u.cards.push({ host, g, owner });
          }
        }
      }
      const list = Array.from(users.values()).sort(userOrders[view.userSort][1]);
      if (!list.length) return '';
      const total = sum(list, u => u.gb);
      return `<div class="gu-users card">
        <div class="gu-person gu-labels"><span>用户（${list.length}）</span><span>使用范围</span><span>进程数</span><span>占用显存</span><span>已用显存占比</span></div>
        ${list.map(u => {
          const open = view.opened.has(u.name);
          const servers = new Set(u.cards.map(c => c.host.id));
          return `<div class="gu-user">
            <button class="gu-person" data-user="${esc(u.name)}" aria-expanded="${open}">
              <span class="gu-name">${icon(open ? 'chevron-down' : 'chevron-right', 15)}
                <span class="gu-avatar">${esc(u.name.charAt(0).toUpperCase())}</span>
                <b>${esc(u.name)}</b>${u.mine ? me : ''}</span>
              <span>${servers.size} 台主机 · ${u.cards.length} 张卡</span><span>${u.count}</span>
              <span><b>${fmt(u.gb)}</b> GiB</span>
              <span class="gu-share">${meter(u.gb, total)}<span>${known(ratio(u.gb, total)) ? Math.round(ratio(u.gb, total)) + '%' : '—'}</span></span>
            </button>
            ${open ? `<div class="gu-lines">${u.cards.map(({ host, g, owner }) =>
              `<div class="gu-person gu-line">
                <span>${esc(host.name)} · GPU ${g.index}</span><span>${esc(g.model)}</span>
                <span>${owner.count}</span><span>${fmt(owner.gb)} GiB</span>${action(host, g)}
              </div>`).join('')}</div>` : ''}
          </div>`;
        }).join('')}
      </div>`;
    }
    function renderResults() {
      const byCard = view.mode === 'card';
      const min = Math.max(0, Number(view.min) || 0);
      const onlyIdle = byCard && view.idle;
      const selected = hosts.filter(h => !view.host || h.id === view.host);
      const groups = selected.filter(ready).map(host => ({
        host, cards: host.gpus.filter(g => (!min || (known(free(g)) && free(g) >= min - 1e-8)) && (!onlyIdle || idle(g)))
          .sort(cardOrders[view.cardSort][1])
      })).filter(group => group.cards.length);
      const filtered = view.host || onlyIdle || min;
      const count = sum(groups, group => group.cards.length);
      const content = byCard ? groups.map(server).join('') : byUser(groups);
      const incomplete = groups.some(({cards}) => cards.some(g => !complete(g) || g.owners.some(o => !known(o.gb))));
      const empty = !hosts.length ? '暂无启用 GPU 监控的主机' : !count ? '没有符合条件的显卡' :
        incomplete ? '没有可显示的用户进程数据' : '所选显卡暂无用户进程';
      const status = selected.filter(h => !ready(h) || !byCard || !groups.some(group => group.host === h))
        .map(h => hostStatus(h)).join('');
      select('.gu-results').innerHTML = `
        ${filtered ? `<div class="gu-matches">符合条件的显卡共 ${count} 张<button data-clear>清除筛选</button></div>` : ''}
        ${incomplete ? '<p class="gu-hint">部分指标或进程信息不可用。缺失数值以「—」表示，仅汇总可识别的用户。</p>' : ''}
        ${status ? `<div class="gu-status card">${status}</div>` : ''}
        ${content || (!hosts.length || selected.some(ready) ? `<div class="gu-empty card">${icon('search-x', 28)}${empty}</div>` : '')}`;
    }
    function retry(h) {
      return eligible(h) ? `<button class="gu-retry" data-retry="${esc(h.id)}" title="刷新 ${esc(h.name)}" aria-label="刷新 ${esc(h.name)}" ${loading(h) ? 'disabled' : ''}>${icon('refresh-cw', 14)}</button>` : '';
    }
    function hostStatus(h) {
      const message = loading(h) ? '正在读取 GPU 数据…' : h.gpuError ? esc(String(h.gpuError)) :
        ready(h) ? h.gpus.length + ' 张显卡 · ' + time(h) + ' 更新' : !eligible(h) ? '连接此设备后可查看 GPU 数据' :
        h.gpuTime ? '未检测到显卡' : '等待读取 GPU 数据';
      return `<div class="gu-status-row">
        ${icon('server', 15)}<strong>${esc(h.name)}</strong>
        <span class="${h.gpuError && !loading(h) ? 'gu-error' : ''}">${message}</span>
        ${!ready(h) && !loading(h) ? `<button class="gu-device" data-uc="device:${esc(h.id)}">${eligible(h) ? '设备设置' : '连接设备'}</button>` : ''}
        ${retry(h)}
      </div>`;
    }
    function update() {
      if (!page.isConnected) return;
      const busy = hosts.filter(loading).length;
      select('.gu-header .subtitle').textContent = `${current().length} / ${hosts.length} 台主机有数据`;
      select('.gu-time').textContent = busy ? `正在刷新 ${busy} 台主机…` : '合计仅含读取成功的主机';
      const button = select('[data-refresh]');
      button.disabled = Boolean(busy) || !hosts.some(eligible);
      button.setAttribute('aria-busy', String(!!busy));
      select('.gu-totals').innerHTML = summary();
      renderResults();
    }
    function render() {
      page.innerHTML = `
        <header class="gu-header">
          <h1 id="gu-title" class="page-title">GPU 资源</h1>
          <span class="subtitle"></span>
          <span class="gu-time" aria-live="polite"></span>
          <button class="btn" data-refresh>${icon('refresh-cw', 14)}全部刷新</button>
        </header>
        <div class="gu-totals"></div>
        ${toolbar()}
        <div class="gu-results"></div>`;
      update();
    }
    function startChat(host, card) {
      UC.newChat({ host: host.id, gpu: card.index });
    }
    function details(host, card) {
      const body = UC.modal(`${host.name} · GPU ${card.index}`, `
        <div class="gu-modal">
          <div class="gu-meta"><span>${esc(card.model)} · ${fmt(card.total)} GiB</span>${ownerTag(host, card)}</div>
          <div class="gu-reading"><span>可用显存</span><b>${fmt(free(card))} GiB</b></div>
          ${meter(free(card), card.total)}
          <div class="gu-reading"><span>GPU 利用率</span><b>${pct(card.util)}</b></div>
          ${meter(card.util, 100, 'gu-load')}
          <div class="gu-owners">
            <div><span>用户</span><span>进程数</span><span>占用显存</span></div>
            ${[...card.owners].sort(busyFirst).map(o =>
              `<div><span>${esc(o.user)} ${o.user === host.user ? me : ''}</span><span>${o.count}</span><span>${fmt(o.gb)} GiB</span></div>`
            ).join('') || (card.ownersKnown ? '<p>暂无计算进程</p>' : '<p>未能读取进程信息</p>')}
          </div>
          <p class="gu-tip">会话将使用此主机和显卡编号，不会预占显卡。</p>
          <button class="btn primary" data-start>${icon('message-square-plus', 16)}在此主机新建会话</button>
        </div>`);
      body.querySelector('[data-start]').onclick = () => {
        UC.closeModal();
        startChat(host, card);
      };
    }
    async function refresh(list, manual = true) {
      const targets = list.filter(h => eligible(h) || pending.has(h.id));
      if (!targets.length) return;
      const work = targets.map(async h => {
        if (!pending.has(h.id)) {
          if (h.gpuLoading) return;
          const task = Promise.resolve().then(() => UC.fetchGPU(h))
            .finally(() => pending.delete(h.id));
          pending.set(h.id, task);
        }
        await pending.get(h.id);
        update();
      });
      update();
      await Promise.all(work);
      if (manual && page.isConnected) {
        const errors = targets.filter(h => h.gpuError).length;
        UC.toast(errors ? `${errors} 台主机读取失败，请检查设备设置` : 'GPU 资源已刷新');
      }
    }
    page.oninput = e => {
      if (e.target.matches('[data-min]')) {
        if (Number(e.target.value) < 0) e.target.value = '0';
        view.min = e.target.value;
        renderResults();
      }
    };
    page.onchange = e => {
      const el = e.target;
      if (el.matches('[data-select]')) view[el.dataset.select] = el.value;
      else if (el.matches('[data-idle]')) view.idle = el.checked;
      else return;
      renderResults();
    };
    page.onclick = e => {
      const button = e.target.closest('button');
      if (!button) return;
      const d = button.dataset;
      if ('refresh' in d) return refresh(hosts);
      if ('retry' in d) return refresh(hosts.filter(h => h.id === d.retry));
      if ('host' in d) {
        const host = hosts.find(h => h.id === d.host);
        const g = host.gpus.find(g => g.index === Number(d.info ?? d.chat));
        return 'info' in d ? details(host, g) : startChat(host, g);
      }
      if ('mode' in d) {
        view.mode = d.mode;
        render();
        select('.gu-switch .active').focus({ preventScroll: true });
      } else if ('clear' in d) {
        Object.assign(view, { host: '', min: '', idle: false });
        render();
      } else if ('fold' in d || 'user' in d) {
        const key = d.fold ?? d.user;
        const set = 'fold' in d ? view.folded : view.opened;
        set.has(key) ? set.delete(key) : set.add(key);
        renderResults();
        select(`[data-${'fold' in d ? 'fold' : 'user'}="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
      }
    };
    render();
    refresh(hosts, false);
  };
})();
