// =====================================================================
//  オンライン出動（マルチ）。本部の マルチ募集から ?net=h（ホスト）／?net=g（ゲスト）＆tag=… で 来る
//   ・つなぎ方は 本部と 同じ PeerJS。ホストの ページが 中継役（ゲストは ホストとだけ つながる）
//   ・敵の 出現は ホストが 決める。はじめの 配置は 全員 同じ 順で 作るので、番号（nid）が そろう
//     そのあとに 出る敵は ホストの 知らせで 出す（ゲストの 画面では 自分で 出さない）
//   ・敵の HP は 全員で 共有：だれかの 攻撃は 全員の 画面の 同じ 敵に 当たる。ホストが ときどき HP・位置を そろえる
//   ・ほかの 隊員（と ホストの CPU）は 分身として 表示（位置・向き・アニメ・名前）
//   ・ミッションの 結果は ホストが 決めて 全員に 知らせる
// =====================================================================
const PEER_PREFIX = 'fuzei-watch-busters-v1-';
const PEERJS_URL = 'https://cdn.jsdelivr.net/npm/peerjs@1.5.4/dist/peerjs.min.js';
const TURN = [
  { urls: 'stun:stun.relay.metered.ca:80' },
  { urls: 'turn:global.relay.metered.ca:80', username: '0c2b1b37b268b211dcdfe5f4', credential: 'mBlKia4x1M5cxexA' },
  { urls: 'turn:global.relay.metered.ca:80?transport=tcp', username: '0c2b1b37b268b211dcdfe5f4', credential: 'mBlKia4x1M5cxexA' },
  { urls: 'turn:global.relay.metered.ca:443', username: '0c2b1b37b268b211dcdfe5f4', credential: 'mBlKia4x1M5cxexA' },
  { urls: 'turns:global.relay.metered.ca:443?transport=tcp', username: '0c2b1b37b268b211dcdfe5f4', credential: 'mBlKia4x1M5cxexA' },
];
const SEND_HZ = 10, EN_HZ = 4, WAIT_HOST = 40, WAIT_GUEST = 150;   // ゲストは ホストの 戦闘の 読みこみ（重い PC だと 長い）を 待つ

function loadPeerJS() {
  if (window.Peer) return Promise.resolve(true);
  return new Promise(res => { const s = document.createElement('script'); s.src = PEERJS_URL; s.onload = () => res(!!window.Peer); s.onerror = () => res(false); document.head.appendChild(s); });
}
function peerOptions(QS) {
  const o = { config: { iceServers: [{ urls: 'stun:stun.l.google.com:19302' }, ...TURN] } };
  // テスト用：?peerhost=localhost:9000 で 手元の PeerServer を 使う
  const ph = QS.get('peerhost'); if (ph) { const [host, port] = ph.split(':'); Object.assign(o, { host, port: +port || 9000, path: '/', secure: false, config: { iceServers: [] } }); }
  return o;
}
const clean = (s) => String(s || '').replace(/[<>&"']/g, '').slice(0, 10) || '隊員';

export function setupNet(ctx) {
  const { QS, ES, enemies, Vec3 } = ctx;
  const role = QS.get('net'), tag = (QS.get('tag') || '').replace(/[^A-Za-z0-9]/g, '').slice(0, 16);
  if (!(role === 'h' || role === 'g') || !tag) return null;
  const N = {
    on: true, host: role === 'h', started: false, me: role === 'h' ? 'host' : null, name: clean(QS.get('nm')),
    want: Math.max(0, Math.min(3, +(QS.get('n') || 0))), peer: null, conns: new Map(), hostConn: null,
    avatars: {}, sendT: 0, enT: 0, applying: false, ended: false, resCache: {},
  };
  const send = (c, m) => { try { if (c && c.open) c.send(JSON.stringify(m)); } catch (e) { } };
  const bcast = (m, except) => { for (const [id, c] of N.conns) if (id !== except) send(c, m); };
  const out = (m) => N.host ? bcast(m) : send(N.hostConn, m);
  const enOf = (nid) => enemies.find(e => e.nid === nid);
  const setWait = (txt) => { const L = document.getElementById('loading'); if (L) L.textContent = txt; };

  // ---- 敵の 出現・ダメージを ネットに つなぐ ----
  ES.onSpawn = (en, o) => {
    if (!N.host || !N.started || !N.on) return;
    bcast({ t: 'sp', nid: en.nid, key: en.key, x: +en.pos.x.toFixed(2), z: +en.pos.z.toFixed(2), f: +en.face.toFixed(2), lv: en.lv });
  };
  const origHit = ES.onPlayerHit;
  ES.onPlayerHit = (en, dmg, o) => {
    origHit(en, dmg, o);
    if (N.applying || !N.on || !N.started || en.nid == null) return;
    const oo = {}; if (o) for (const k in o) if (['number', 'string', 'boolean'].includes(typeof o[k])) oo[k] = o[k];
    out({ t: 'hit', nid: en.nid, dmg, o: oo });
  };
  function applyHit(m) {
    const en = enOf(m.nid); if (!en || en.hp <= 0) return;
    N.applying = true;
    try { origHit(en, m.dmg | 0, { ...(m.o || {}), hitstopT: 0 }); ctx.popNum(m.dmg | 0, en.pos.clone().add(new Vec3((Math.random() - .5) * .6, en.top * .7, 0)), ''); } catch (e) { console.warn(e); }
    N.applying = false;
  }
  // ホスト：敵の HP・位置を ときどき 送る。ゲスト：ずれていたら そろえる
  function enList() { return enemies.filter(e => e.nid != null).map(e => [e.nid, +e.pos.x.toFixed(2), +e.pos.z.toFixed(2), +e.face.toFixed(2), Math.round(e.hp), e.state === 'Dead' || e.state === 'Despawn' ? 1 : 0]); }
  function applyEnList(list) {
    for (const [nid, x, z, f, hp, dead] of list) {
      const en = enOf(nid); if (!en) continue;
      if (en.state === 'Dead' || en.state === 'Despawn') continue;
      if (dead) { if (!en.boss) { en.hp = 0; try { ES.kill(en); } catch (e) { } } continue; }
      if (!en.sen && Math.abs(en.hp - hp) > en.hpMax * .05) en.hp = Math.max(1, Math.min(en.hpMax, hp));
      if (en.boss || en.sen) continue;
      const d = Math.hypot(en.pos.x - x, en.pos.z - z);
      if (d > 10 || (['Idle', 'Patrol', 'Return', 'Spawn'].includes(en.state) && d > .3)) { const k = d > 10 ? 1 : .5; en.pos.x += (x - en.pos.x) * k; en.pos.z += (z - en.pos.z) * k; if (d > 10) en.face = f; }
    }
  }

  // ---- 分身（ほかの 隊員） ----
  async function resFor(ch) { if (!N.resCache[ch]) N.resCache[ch] = ctx.loadRes(ch).catch(() => null); return N.resCache[ch]; }
  function avatarState(id, ps) {
    ps.forEach((s, i) => {
      const k = id + ':' + i; let A = N.avatars[k];
      if (!A) {
        A = N.avatars[k] = { body: null, loading: true, x: s.x, z: s.z, f: s.f, clip: '', seen: 0 };
        const tagEl = document.createElement('div'); tagEl.className = 'netName'; ctx.numLayer.appendChild(tagEl); A.tagEl = tagEl;
        resFor(s.ch).then(res => { if (!res || !N.avatars[k]) { A.loading = false; return; } A.body = ctx.makeBody(res); A.loading = false; A.body.hero.setLocalPosition(A.x, 0, A.z); });
      }
      Object.assign(A, { tx: s.x, tz: s.z, tf: s.f, want: s.clip || 'idle', hp: s.hp, hpMax: s.hpMax, alive: s.alive, name: clean(s.name), cpu: !!s.cpu, seen: 0 });
    });
    for (const k of Object.keys(N.avatars)) if (k.startsWith(id + ':') && +k.split(':')[1] >= ps.length) dropAvatar(k);
  }
  function dropAvatar(k) { const A = N.avatars[k]; if (!A) return; try { A.body && A.body.hero.destroy(); A.body && A.body.ghosts.forEach(g => g.e.destroy()); } catch (e) { } A.tagEl && A.tagEl.remove(); delete N.avatars[k]; }
  function dropPeer(id) { for (const k of Object.keys(N.avatars)) if (k.startsWith(id + ':')) dropAvatar(k); }
  function avatarsUpdate(dt) {
    for (const [k, A] of Object.entries(N.avatars)) {
      A.seen += dt; if (A.seen > 6) { dropAvatar(k); continue; }
      if (!A.body) continue;
      const kk = Math.min(1, dt * 10); A.x += (A.tx - A.x) * kk; A.z += (A.tz - A.z) * kk;
      let df = A.tf - A.f; while (df > Math.PI) df -= Math.PI * 2; while (df < -Math.PI) df += Math.PI * 2; A.f += df * kk;
      const h = A.body.hero; h.setLocalPosition(A.x, 0, A.z); h.setLocalEulerAngles(0, A.f * 57.3, 0);
      const want = A.alive === false ? 'dead' : A.want;
      if (want !== A.clip && A.body.clipLen[want]) { h.anim.baseLayer.transition(want, .12, 0); A.clip = want; }
      // 名前と HP（頭の 上）
      const s = ctx.toScreen(new Vec3(A.x, 2.3, A.z)), el = A.tagEl;
      if (s.z > 0) { el.style.display = ''; el.style.left = s.x + 'px'; el.style.top = s.y + 'px'; const r = A.hpMax ? Math.max(0, A.hp / A.hpMax) : 1, html = `<b>${A.name}</b><i><u style="width:${(r * 100).toFixed(0)}%"></u></i>`; if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; } el.classList.toggle('cpu', A.cpu); el.classList.toggle('down', A.alive === false); }
      else el.style.display = 'none';
    }
  }

  // ---- メッセージ ----
  function onData(conn, raw) {
    let m; try { m = JSON.parse(raw); } catch (e) { return; }
    if (N.host) {
      const id = conn.peer;
      if (m.t === 'hi') {
        N.conns.set(id, conn); conn.nm = clean(m.name);
        send(conn, { t: 'welcome', id });
        if (N.started) { send(conn, { t: 'go', late: true, en: enList(), sp: enemies.filter(e => e.nid != null && e.nid > N.baseNid).map(e => ({ nid: e.nid, key: e.key, x: e.pos.x, z: e.pos.z, f: e.face, lv: e.lv })) }); ctx.toast(`${conn.nm} さんが 合流した`); }
        else { setWait(`なかまを まっています…（${N.conns.size} / ${N.want}）`); if (N.conns.size >= N.want) startGame(); }
        return;
      }
      if (!N.conns.has(id)) return;
      if (m.t === 'st') { avatarState(id, m.ps || []); bcast({ t: 'st', id, ps: m.ps || [] }, id); }
      else if (m.t === 'hit') { applyHit(m); bcast({ ...m }, id); }
    } else {
      if (m.t === 'welcome') { N.me = m.id; setWait('ホストの 出動を まっています…'); }
      else if (m.t === 'go') {
        if (m.late) { for (const s of m.sp || []) if (!enOf(s.nid)) ES.spawn(s.key, s.x, s.z, { face: s.f, level: s.lv, net: true, nid: s.nid, silent: true }); applyEnList(m.en || []); }
        startGame();
      }
      else if (m.t === 'st') avatarState(m.id, m.ps || []);
      else if (m.t === 'hit') applyHit(m);
      else if (m.t === 'sp') { if (!enOf(m.nid)) ES.spawn(m.key, m.x, m.z, { face: m.f, level: m.lv, net: true, nid: m.nid }); }
      else if (m.t === 'en') applyEnList(m.list || []);
      else if (m.t === 'end') { N.ended = true; ctx.finishMission(!!m.win, m.why === 'リタイア' ? 'ホストが リタイアした' : (m.why || '')); }
      else if (m.t === 'bye') { dropPeer(m.id); if (m.nm) ctx.toast(`${clean(m.nm)} さんが ぬけた`); }
    }
  }
  function lost(why) {
    if (!N.on) return; N.on = false; ES.netBlock = false; N.lostWhy = why;
    for (const k of Object.keys(N.avatars)) dropAvatar(k);
    ctx.toast(why); if (!N.started) startGame(true);
  }

  // ---- 出動の 合図：ホストは 全員 そろうか 時間切れで、ゲストは ホストの 合図で ----
  let startRes = null; const startP = new Promise(r => startRes = r);
  function startGame(solo) {
    if (N.started) return; N.started = true;
    N.baseNid = ES.nidN || 0;
    if (!N.host && N.on) ES.netBlock = true;              // ここから先の 敵は ホストの 知らせで 出す
    if (N.host) bcast({ t: 'go' });
    if (solo) ctx.toast('オンラインに つながらなかったので、ひとりで 出動します');
    startRes();
  }

  // ---- つなぐ ----
  (async () => {
    setWait(N.host ? `なかまを まっています…（0 / ${N.want}）` : 'ホストに つないでいます…');
    if (!await loadPeerJS()) { lost('オンライン用の 部品を 読みこめませんでした'); return; }
    const opt = peerOptions(QS), hostId = PEER_PREFIX + 'btl-' + tag;
    if (N.host) {
      const open = (n) => {
        const peer = new Peer(hostId, opt); N.peer = peer;
        peer.on('open', () => { if (N.want === 0) startGame(); });
        peer.on('error', e => { console.warn('[net] host error', e && e.type, e); if (e && e.type === 'unavailable-id' && n < 4) { try { peer.destroy(); } catch (er) { } setTimeout(() => open(n + 1), 1500); } else if (!N.started) lost('オンラインに つながりませんでした（' + ((e && e.type) || 'エラー') + '）'); });
        peer.on('connection', conn => {
          conn.on('data', d => onData(conn, d));
          const drop = () => { if (!N.conns.has(conn.peer)) return; N.conns.delete(conn.peer); dropPeer(conn.peer); bcast({ t: 'bye', id: conn.peer, nm: conn.nm }); ctx.toast(`${conn.nm || '隊員'} さんが ぬけた`); };
          conn.on('close', drop); conn.on('error', drop);
        });
        peer.on('disconnected', () => { try { peer.reconnect(); } catch (e) { } });
      };
      open(0);
      setTimeout(() => { if (!N.started) { startGame(); if (N.conns.size < N.want) ctx.toast('そろわなかった なかまは、あとから 合流できます'); } }, WAIT_HOST * 1000);
    } else {
      // ホストの ページが まだ 読みこみ中のことが 多いので、つながるまで 何度も ためす（つながらない つなぎは 8秒で やめて やりなおす）
      const peer = new Peer(opt); N.peer = peer;
      let tries = 0, retryT = null;
      const retry = (ms = 2500) => { clearTimeout(retryT); if (!N.started && N.on) retryT = setTimeout(tryConn, ms); };
      const tryConn = () => {
        if (N.started || !N.on) return;
        tries++; N.why = `ホストを さがしています…（${tries}回目）`;
        try { N.hostConn && !N.hostConn.open && N.hostConn.close(); } catch (e) { }
        const conn = peer.connect(hostId, { reliable: true }); N.hostConn = conn;
        const giveUp = setTimeout(() => { if (!conn.open && N.hostConn === conn) { console.warn('[net] つなぎが ひらかない → やりなおし'); retry(0); } }, 8000);
        conn.on('open', () => { clearTimeout(giveUp); clearTimeout(retryT); N.why = 'ホストの 出動を まっています…'; send(conn, { t: 'hi', name: N.name }); });
        conn.on('data', d => onData(conn, d));
        conn.on('close', () => { if (N.hostConn !== conn) return; if (N.started) lost('ホストとの 接続が 切れました。ひとりで つづけます'); else retry(); });
        conn.on('error', () => { if (N.hostConn === conn && !N.started) retry(); });
      };
      peer.on('open', tryConn);
      peer.on('error', e => { console.warn('[net] error', e && e.type, e); N.lastErr = e && e.type; if (!N.started) retry(); });   // peer-unavailable：ホストが まだ いない
      peer.on('disconnected', () => { try { peer.reconnect(); } catch (e) { } });
      setTimeout(() => { if (!N.started) lost('ホストに つながりませんでした' + (N.lastErr ? '（' + N.lastErr + '）' : '')); }, WAIT_GUEST * 1000);
    }
  })();

  // 画面の 左上：オンラインの 人数（つながっているか すぐ わかるように）
  const info = document.createElement('div'); info.id = 'netInfo';
  info.style.cssText = "position:fixed;left:12px;top:112px;z-index:20;padding:3px 10px;border-radius:8px;background:rgba(18,48,106,.75);color:#fff;font:15px 'FWB',sans-serif;pointer-events:none";
  document.body.appendChild(info);
  let infoT = 0;
  function infoUpdate(dt) { infoT -= dt; if (infoT > 0) return; infoT = .5; if (!N.started && N.on && N.why && !N.host) setWait(N.why); const t = !N.on ? `オンライン：${N.lostWhy || '切れました'}（ひとりで出動中）` : !N.started ? `オンライン：${N.why || 'つないでいます…'}` : `オンライン　${N.count()}人${N.host ? '（ホスト）' : ''}`; if (info.textContent !== t) info.textContent = t; }
  N.waitStart = () => startP;
  N.update = (dt) => {
    infoUpdate(dt);
    if (!N.on) return;
    avatarsUpdate(dt);
  };
  // 送るのは タイマーで（タブが うしろに あって 描画が 止まっていても とどく）
  setInterval(() => { if (!N.on || !N.started) return; try { const ps = ctx.getPlayers(); if (N.host) bcast({ t: 'st', id: 'host', ps }); else send(N.hostConn, { t: 'st', ps }); } catch (e) { } }, 1000 / SEND_HZ);
  setInterval(() => { if (N.on && N.started && N.host) bcast({ t: 'en', list: enList() }); }, 1000 / EN_HZ);
  N.onFinish = (win, why) => { if (N.host && N.on && !N.ended) { N.ended = true; bcast({ t: 'end', win, why }); } };
  N.count = () => 1 + (N.host ? N.conns.size : new Set(Object.keys(N.avatars).map(k => k.split(':')[0])).size);
  return N;
}
