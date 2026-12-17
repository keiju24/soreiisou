// =====================================================================
//  風情ウォッチバスターズ：敵（ザコ・強化・中型・ビッグボス）の しくみ
//   データは data/fwb-enemies.json（長さ・速さは 身長1m のときの値 → U 倍）。プレイヤーがわは debug-battle.html
//   ・EnemyData / SkillData（JSON）→ 敵の ステートマシン（Spawn Idle Patrol Alert Chase Positioning AttackWindup AttackActive
//     AttackRecovery Guard Dodge Hit Knockback Stun Down GetUp Return Dead Despawn）
//   ・索敵（距離・角度・壁ごし）・追跡（A* の 経路探索・見失い・持ち場へもどる）・集団（攻撃の順番・位置のとりあい・間隔）
//   ・技（近接・連続・突進・飛翔体・落雷・回復・状態異常・ガード・回避）と クールタイム（技ごと・判定の終わりから）
//   ・攻撃予告（地面に 同じ形のデータから）、ヒットストップ（当たった キャラだけ）、怯み値・のけぞり・ノックバック
//   ・ビッグボス（登場・HP バー・フェーズ・怒り・ダウン・部位・ツノ破壊・撃破）
//   ・鬼玉（とびちって はねる・すいよせ）・アイテム、効果音（左右の位置・音程のゆらぎ・同時に鳴る数の上限）と BGM（つくった曲）
// =====================================================================
import { Entity, Color, Vec3, Quat, StandardMaterial, Mesh, MeshInstance, BLEND_NORMAL, BLEND_ADDITIVEALPHA, CULLFACE_NONE } from 'playcanvas';

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, k) => a + (b - a) * k;
const rnd = (a, b) => a + Math.random() * (b - a);
const angTo = (a, b) => { let d = b - a; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; return d; };
const deg = (d) => d * Math.PI / 180;
const sm = (t) => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };

export function createEnemySystem(ctx) {
  const { app, U, data, P, enemies, camE } = ctx;
  const G = data.global, SKD = data.skills, TYPES = data.types;
  const ES = { list: enemies, boss: null, kills: 0, killsBy: {}, orbs: 0, orbTotal: 0, items: {}, attackId: 1, nidN: 0, time: 0, debug: false, testMode: false, stats: { spawned: 0, fx: 0 } };
  const listeners = { kill: [], boss: [], bossDead: [], orb: [], item: [], playerStatus: [], sensei: [] };
  ES.on = (k, fn) => listeners[k].push(fn);
  const emit = (k, ...a) => listeners[k].forEach(f => f(...a));
  const V = (x = 0, y = 0, z = 0) => new Vec3(x, y, z);
  const fwdOf = (f) => V(Math.sin(f), 0, Math.cos(f));

  // =====================================================================
  //  音：左右の位置・距離で小さく・音程を ±5% ゆらす・同じ音は 同時に 3 つまで
  // =====================================================================
  const A = { voices: {}, bgm: null };
  function audio() { return ctx.getAC ? ctx.getAC() : null; }
  function noiseBuf(AC) { if (A.nb) return A.nb; const b = AC.createBuffer(1, AC.sampleRate * .8, AC.sampleRate), d = b.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; return (A.nb = b); }
  function out(AC, pos, vol) {           // 3D っぽく：カメラの右むきで 左右、プレイヤーからの距離で 小さく
    const g = AC.createGain(), pan = AC.createStereoPanner ? AC.createStereoPanner() : null; let v = vol;
    if (pos) {
      const c = camE.getPosition(), r = camE.right, dx = pos.x - P.pos.x, dz = pos.z - P.pos.z, d = Math.hypot(dx, dz);
      v *= clamp(1 - d / (28 * U / 1.8), 0, 1) ** 1.3;
      if (pan) pan.pan.value = clamp(((pos.x - c.x) * r.x + (pos.z - c.z) * r.z) / (8 * U / 1.8), -.9, .9);
    }
    g.gain.value = v; if (pan) { g.connect(pan); pan.connect(ctx.getMaster()); } else g.connect(ctx.getMaster());
    return { g, v };
  }
  function nz(AC, o, dur, f0, f1, q, vol, type = 'bandpass', t0 = 0, pm = 1) {
    const t = AC.currentTime + t0, s = AC.createBufferSource(), f = AC.createBiquadFilter(), g = AC.createGain();
    s.buffer = noiseBuf(AC); f.type = type; f.Q.value = q; f.frequency.setValueAtTime(f0 * pm, t); f.frequency.exponentialRampToValueAtTime(Math.max(30, f1 * pm), t + dur);
    g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.001, t + dur); s.connect(f).connect(g).connect(o.g); s.start(t); s.stop(t + dur + .02);
  }
  function tn(AC, o, dur, f0, f1, vol, type = 'sine', t0 = 0, pm = 1) {
    const t = AC.currentTime + t0, osc = AC.createOscillator(), g = AC.createGain();
    osc.type = type; osc.frequency.setValueAtTime(f0 * pm, t); osc.frequency.exponentialRampToValueAtTime(Math.max(20, f1 * pm), t + dur);
    g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.001, t + dur); osc.connect(g).connect(o.g); osc.start(t); osc.stop(t + dur + .02);
  }
  const SOUNDS = {
    swing: (a, o, p) => nz(a, o, .14, 2600, 900, 1.3, .35, 'bandpass', 0, p),
    slash: (a, o, p) => { nz(a, o, .12, 5000, 2000, 2, .3, 'bandpass', 0, p); nz(a, o, .1, 4200, 1600, 2, .25, 'bandpass', .06, p); },
    heavy: (a, o, p) => { nz(a, o, .25, 1800, 300, 1, .45, 'bandpass', 0, p); tn(a, o, .2, 150, 60, .3, 'triangle', 0, p); },
    hitE: (a, o, p) => { tn(a, o, .09, 300, 110, .45, 'triangle', 0, p); nz(a, o, .07, 2800, 1100, 2, .25, 'bandpass', 0, p); },
    dash: (a, o, p) => { nz(a, o, .5, 600, 2400, .8, .35, 'bandpass', 0, p); },
    spin: (a, o, p) => { nz(a, o, .45, 900, 2600, 1.2, .35, 'bandpass', 0, p); nz(a, o, .3, 2600, 900, 1.2, .25, 'bandpass', .2, p); },
    cast: (a, o, p) => { tn(a, o, .35, 500, 1300, .14, 'triangle', 0, p); nz(a, o, .3, 1500, 4500, 1, .15, 'bandpass', 0, p); },
    impact: (a, o, p) => { nz(a, o, .3, 1200, 160, .8, .45, 'lowpass', 0, p); tn(a, o, .25, 140, 50, .3, 'sine', 0, p); },
    wind: (a, o, p) => nz(a, o, .4, 900, 3000, 1.5, .3, 'bandpass', 0, p),
    earth: (a, o, p) => { nz(a, o, .5, 500, 90, .6, .55, 'lowpass', 0, p); tn(a, o, .3, 90, 40, .4, 'sine', 0, p); },
    heal: (a, o, p) => { tn(a, o, .25, 660, 990, .12, 'sine', 0, p); tn(a, o, .3, 990, 1320, .1, 'sine', .12, p); tn(a, o, .4, 1320, 1760, .08, 'sine', .24, p); },
    status: (a, o, p) => { tn(a, o, .4, 420, 210, .15, 'sawtooth', 0, p); nz(a, o, .3, 800, 400, 2, .12, 'bandpass', .05, p); },
    spot: (a, o, p) => { tn(a, o, .07, 880, 880, .18, 'square', 0, p); tn(a, o, .1, 1320, 1320, .16, 'square', .07, p); },
    cry: (a, o, p) => { tn(a, o, .22, 380, 260, .18, 'sawtooth', 0, p * rnd(.85, 1.2)); },
    die: (a, o, p) => { tn(a, o, .3, 600, 120, .2, 'square', 0, p); nz(a, o, .5, 3000, 300, .7, .3, 'lowpass', .05, p); },
    poof: (a, o, p) => nz(a, o, .4, 1800, 400, .7, .3, 'lowpass', 0, p),
    orb: (a, o, p) => { tn(a, o, .08, 1400 * p, 1800, .12, 'sine'); tn(a, o, .12, 2100 * p, 2400, .1, 'sine', .05); },
    item: (a, o, p) => { tn(a, o, .1, 900, 900, .16, 'square', 0, p); tn(a, o, .12, 1200, 1200, .16, 'square', .09, p); tn(a, o, .2, 1600, 1600, .14, 'square', .18, p); },
    guard: (a, o, p) => { tn(a, o, .12, 1800, 1500, .25, 'square', 0, p); nz(a, o, .1, 5000, 3000, 3, .2, 'bandpass', 0, p); },
    foot: (a, o, p) => { tn(a, o, .18, 70, 40, .5, 'sine', 0, p); nz(a, o, .2, 400, 80, .6, .3, 'lowpass', 0, p); },
    roar: (a, o, p) => { tn(a, o, 1.2, 160, 80, .45, 'sawtooth', 0, p); nz(a, o, 1.3, 600, 150, .5, .5, 'lowpass', 0, p); tn(a, o, 1.0, 230, 110, .25, 'square', .05, p); },
    bslam: (a, o, p) => { nz(a, o, .6, 900, 70, .6, .7, 'lowpass', 0, p); tn(a, o, .45, 110, 35, .6, 'sine', 0, p); },
    bland: (a, o, p) => { nz(a, o, .8, 700, 50, .6, .8, 'lowpass', 0, p); tn(a, o, .6, 90, 30, .7, 'sine', 0, p); },
    breath: (a, o, p) => { nz(a, o, 1.5, 700, 2500, .6, .35, 'bandpass', 0, p); },
    bmulti: (a, o, p) => { nz(a, o, .4, 1200, 300, .8, .4, 'lowpass', 0, p); },
    victory: (a, o, p) => { [523, 659, 784, 1047].forEach((f, i) => tn(a, o, .3, f, f, .16, 'square', i * .12, 1)); tn(a, o, .9, 1047, 1047, .14, 'triangle', .5, 1); },
    warn: (a, o, p) => { tn(a, o, .1, 700, 700, .12, 'square', 0, p); },
    // 見回り袋
    bagRustle: (a, o, p) => { nz(a, o, .16, 3500, 5200, 3, .05, 'bandpass', 0, p); nz(a, o, .1, 4200, 3000, 3, .04, 'bandpass', .08, p); },
    bagSpot: (a, o, p) => { tn(a, o, .08, 700, 1100, .16, 'square', 0, p); tn(a, o, .14, 1100, 1500, .14, 'square', .07, p); nz(a, o, .15, 3000, 5000, 3, .06, 'bandpass', 0, p); },
    bagChase: (a, o, p) => { nz(a, o, .3, 700, 2200, 1.2, .22, 'bandpass', 0, p); },
    bagWhoosh: (a, o, p) => { nz(a, o, .16, 1800, 700, 1.4, .3, 'bandpass', 0, p); nz(a, o, .1, 4500, 3000, 3, .08, 'bandpass', 0, p); },
    bagSlapHit: (a, o, p) => { nz(a, o, .09, 2600, 900, 1.2, .4, 'bandpass', 0, p); tn(a, o, .1, 260, 120, .35, 'triangle', 0, p); },
    bagCharge: (a, o, p) => { nz(a, o, .6, 300, 1600, 1, .22, 'bandpass', 0, p); tn(a, o, .6, 180, 420, .1, 'triangle', 0, p); },
    bagRocket: (a, o, p) => { nz(a, o, .5, 700, 2800, .9, .38, 'bandpass', 0, p); nz(a, o, .3, 4500, 3500, 3, .08, 'bandpass', 0, p); },
    bagInhale: (a, o, p) => { nz(a, o, 1.0, 250, 1400, .9, .28, 'bandpass', 0, p); tn(a, o, .9, 160, 330, .06, 'sine', .1, p); },
    bagRelease: (a, o, p) => { nz(a, o, .45, 2600, 300, .8, .5, 'bandpass', 0, p); tn(a, o, .3, 130, 55, .35, 'sine', 0, p); },
    bagHurt: (a, o, p) => { tn(a, o, .12, 520, 300, .16, 'triangle', 0, p); nz(a, o, .1, 4000, 2500, 3, .1, 'bandpass', 0, p); },
    bagStun: (a, o, p) => { [0, .12, .24].forEach((t, i) => tn(a, o, .12, 1000 - i * 120, 800 - i * 120, .1, 'sine', t, p)); },
    bagDeflate: (a, o, p) => { nz(a, o, .9, 1400, 180, .9, .32, 'bandpass', 0, p); tn(a, o, .8, 420, 110, .1, 'sawtooth', 0, p); },
    bagVanish: (a, o, p) => { nz(a, o, .3, 2200, 600, .7, .25, 'lowpass', 0, p); tn(a, o, .22, 1200, 1900, .1, 'sine', .05, p); },
    // シンメトリ仙生
    senseiAppear: (a, o, p) => { tn(a, o, 1.6, 90, 180, .3, 'sawtooth', 0, p); tn(a, o, 1.6, 135, 270, .2, 'triangle', .1, p); nz(a, o, 1.6, 300, 1500, .7, .3, 'bandpass', 0, p); },
    senseiFloat: (a, o, p) => { tn(a, o, 1.4, 58, 62, .22, 'sine', 0, p); tn(a, o, 1.4, 116, 120, .07, 'triangle', 0, p); },
    senseiSwing: (a, o, p) => { nz(a, o, .35, 400, 1600, .8, .45, 'bandpass', 0, p); nz(a, o, .3, 600, 2000, .8, .3, 'bandpass', .05, p); },
    senseiFist: (a, o, p) => { nz(a, o, .5, 900, 80, .6, .75, 'lowpass', 0, p); tn(a, o, .4, 120, 40, .6, 'sine', 0, p); tn(a, o, .3, 180, 60, .3, 'square', 0, p); },
    senseiShot: (a, o, p) => { nz(a, o, .3, 500, 2200, 1, .3, 'bandpass', 0, p); tn(a, o, .25, 300, 700, .12, 'triangle', 0, p); },
    senseiShotBoom: (a, o, p) => { nz(a, o, .35, 1400, 200, .7, .4, 'lowpass', 0, p); tn(a, o, .2, 200, 80, .2, 'sine', 0, p); },
    senseiPress: (a, o, p) => { nz(a, o, .9, 700, 40, .5, .9, 'lowpass', 0, p); tn(a, o, .7, 80, 28, .8, 'sine', 0, p); },
    senseiBoom: (a, o, p) => { nz(a, o, .7, 1600, 90, .6, .8, 'lowpass', 0, p); tn(a, o, .5, 140, 40, .5, 'sine', 0, p); },
    senseiMirror: (a, o, p) => { [0, .06, .12].forEach((t, i) => tn(a, o, .5, 1500 + i * 400, 1200 + i * 300, .1, 'sine', t, p)); nz(a, o, .4, 5000, 7000, 4, .06, 'bandpass', 0, p); },
    senseiSummon: (a, o, p) => { tn(a, o, .8, 220, 440, .18, 'triangle', 0, p); tn(a, o, .8, 330, 660, .12, 'triangle', .1, p); nz(a, o, .7, 800, 3000, 1, .15, 'bandpass', 0, p); },
    beamCharge: (a, o, p) => { tn(a, o, 1.5, 180, 900, .16, 'sawtooth', 0, p); nz(a, o, 1.5, 400, 3500, 1.2, .14, 'bandpass', 0, p); },
    beamFire: (a, o, p) => { nz(a, o, .9, 2500, 600, .6, .55, 'bandpass', 0, p); tn(a, o, .9, 200, 150, .3, 'sawtooth', 0, p); },
    senseiPhase: (a, o, p) => { tn(a, o, 1.2, 110, 55, .4, 'sawtooth', 0, p); [0, .15, .3].forEach((t, i) => tn(a, o, .5, 660 - i * 110, 640 - i * 110, .12, 'square', t, p)); },
    ultimate: (a, o, p) => { tn(a, o, 2.2, 70, 140, .35, 'sawtooth', 0, p); tn(a, o, 2.2, 105, 210, .25, 'square', 0, p); nz(a, o, 2.2, 200, 2500, .6, .3, 'bandpass', 0, p); },
    senseiDown: (a, o, p) => { nz(a, o, .8, 600, 60, .6, .7, 'lowpass', 0, p); tn(a, o, .6, 220, 70, .3, 'triangle', 0, p); },
    senseiDefeat: (a, o, p) => { tn(a, o, 2.5, 300, 60, .35, 'sawtooth', 0, p); nz(a, o, 2.5, 2000, 150, .6, .4, 'lowpass', .3, p); },
    chime: (a, o, p) => { [[659, 0], [523, .55], [587, 1.1], [392, 1.65], [392, 2.6], [587, 3.15], [659, 3.7], [523, 4.25]].forEach(([f, t]) => { tn(a, o, 1.4, f, f, .14, 'sine', t, 1); tn(a, o, 1.0, f * 2, f * 2, .03, 'sine', t, 1); }); },
    rage: (a, o, p) => { tn(a, o, 1.4, 120, 60, .5, 'sawtooth', 0, p); nz(a, o, 1.5, 1500, 100, .4, .5, 'lowpass', 0, p); },
  };
  function sfx(name, pos = null, vol = 1) {
    const AC = audio(); if (!AC || !SOUNDS[name]) return;
    const t = AC.currentTime, vs = (A.voices[name] ||= []);
    while (vs.length && vs[0] < t - .25) vs.shift();
    if (vs.length >= 3) return;                                          // 同じ音が 一度に たくさん鳴らないように
    vs.push(t);
    const o = out(AC, pos, vol); if (o.v < .01) return;
    SOUNDS[name](AC, o, 1 + (Math.random() - .5) * .1);                  // 音程 ±5%
  }
  ES.sfx = sfx;

  // ---- BGM（つくった曲）：探索・戦闘・ボス・勝利。切りかえは フェード ----
  const SONGS = {
    explore: { bpm: 96, bass: [48, 0, 55, 0, 53, 0, 55, 0, 45, 0, 52, 0, 50, 0, 52, 0], lead: [72, 0, 0, 76, 0, 74, 0, 0, 72, 0, 69, 0, 0, 67, 0, 0, 69, 0, 0, 72, 0, 74, 0, 0, 76, 0, 74, 0, 72, 0, 0, 0], lvol: .05, bvol: .07, wave: 'triangle', drum: false },
    battle: { bpm: 150, bass: [45, 45, 57, 45, 45, 57, 48, 50, 41, 41, 53, 41, 43, 43, 55, 47], lead: [69, 0, 72, 0, 76, 0, 74, 72, 69, 0, 67, 0, 69, 0, 0, 0, 65, 0, 69, 0, 72, 0, 71, 69, 67, 0, 71, 0, 74, 0, 76, 0], lvol: .045, bvol: .08, wave: 'square', drum: true },
    boss: { bpm: 168, bass: [40, 40, 52, 40, 41, 41, 53, 41, 43, 43, 55, 43, 39, 39, 51, 46], lead: [64, 0, 67, 0, 70, 0, 69, 0, 64, 0, 63, 0, 64, 0, 76, 0, 65, 0, 68, 0, 71, 0, 70, 0, 67, 0, 66, 0, 67, 0, 79, 0], lvol: .05, bvol: .09, wave: 'sawtooth', drum: true },
    victory: { bpm: 132, bass: [48, 0, 0, 0, 53, 0, 0, 0, 55, 0, 0, 0, 48, 0, 0, 0], lead: [72, 76, 79, 84, 0, 0, 81, 0, 84, 0, 0, 0, 0, 0, 0, 0], lvol: .06, bvol: .07, wave: 'square', drum: false, once: true },
  };
  const midi = (n) => 440 * Math.pow(2, (n - 69) / 12);
  function bgmTick() {
    const AC = audio(); if (!AC || !A.bgm) return;
    const B = A.bgm; if (!B.song) return;
    const S = SONGS[B.song], step = 60 / S.bpm / 2;
    while (B.next < AC.currentTime + .15) {
      const i = B.step, t = B.next;
      const bn = S.bass[i % S.bass.length], ln = S.lead[i % S.lead.length];
      const note = (f, dur, vol, type) => { const o = AC.createOscillator(), g = AC.createGain(); o.type = type; o.frequency.value = f; g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.0005, t + dur); o.connect(g).connect(B.gain); o.start(t); o.stop(t + dur + .02); };
      if (bn) note(midi(bn), step * .9, S.bvol, 'triangle');
      if (ln) note(midi(ln), step * 1.6, S.lvol, S.wave);
      if (S.drum) {
        const k = i % 4; const nb = noiseBuf(AC);
        if (k === 0 || (k === 2 && i % 8 === 6)) { const o = AC.createOscillator(), g = AC.createGain(); o.frequency.setValueAtTime(140, t); o.frequency.exponentialRampToValueAtTime(40, t + .12); g.gain.setValueAtTime(.18, t); g.gain.exponentialRampToValueAtTime(.001, t + .14); o.connect(g).connect(B.gain); o.start(t); o.stop(t + .15); }
        if (k === 2 || k === 3 && i % 8 === 7) { const s = AC.createBufferSource(), f = AC.createBiquadFilter(), g = AC.createGain(); s.buffer = nb; f.type = 'highpass'; f.frequency.value = k === 2 ? 1800 : 6000; g.gain.setValueAtTime(k === 2 ? .12 : .05, t); g.gain.exponentialRampToValueAtTime(.001, t + (k === 2 ? .1 : .04)); s.connect(f).connect(g).connect(B.gain); s.start(t); s.stop(t + .12); }
      }
      B.step++; B.next += step;
      if (S.once && B.step >= S.lead.length) { B.song = null; setTimeout(() => ES.setBgm(B.after || 'explore'), 400); break; }
    }
  }
  ES.bgmState = 'none';
  ES.setBgm = (name, after) => {
    const AC = audio(); if (!AC || ES.bgmState === name) return; ES.bgmState = name;
    const fade = G.bgmFade || .9, old = A.bgm;
    if (old) { old.gain.gain.cancelScheduledValues(AC.currentTime); old.gain.gain.setValueAtTime(old.gain.gain.value, AC.currentTime); old.gain.gain.linearRampToValueAtTime(0, AC.currentTime + fade); setTimeout(() => { try { old.gain.disconnect(); } catch (e) { } }, fade * 1000 + 100); old.song = null; }
    if (!name || name === 'none') { A.bgm = null; return; }
    const gain = AC.createGain(); gain.gain.value = 0; gain.connect(ctx.getMaster()); gain.gain.linearRampToValueAtTime(ctx.bgmVolume ? ctx.bgmVolume() : 1, AC.currentTime + fade);
    A.bgm = { song: name, gain, step: 0, next: AC.currentTime + .05, after };
  };

  // =====================================================================
  //  エフェクトの 絵（属性・回復・状態異常・鬼玉など。debug-battle の fx の しくみを 使う）
  // =====================================================================
  const T = ctx.TEX, ct = ctx.canvasTex;
  const addTex = (k, size, fn) => { if (!T[k]) T[k] = ct(size, fn); };
  addTex('water', 128, (g) => { const gr = g.createRadialGradient(52, 50, 6, 64, 64, 58); gr.addColorStop(0, '#ffffff'); gr.addColorStop(.3, '#9fe0ff'); gr.addColorStop(.85, '#2f7fe0'); gr.addColorStop(1, 'rgba(40,110,220,0)'); g.fillStyle = gr; g.beginPath(); g.arc(64, 64, 58, 0, 7); g.fill(); });
  addTex('bolt', 128, (g) => { g.lineJoin = 'miter'; for (const [w, c] of [[14, '#ffe44a'], [6, '#ffffff']]) { g.beginPath(); g.moveTo(70, 2); g.lineTo(42, 58); g.lineTo(66, 60); g.lineTo(36, 126); g.lineTo(92, 50); g.lineTo(66, 48); g.lineTo(88, 2); g.lineWidth = w; g.strokeStyle = c; g.stroke(); } });
  addTex('swirl', 128, (g) => { g.translate(64, 64); for (let k = 0; k < 3; k++) { g.beginPath(); for (let a = 0; a < 5.5; a += .1) { const r = 8 + a * 9; g.lineTo(Math.cos(a + k * 2.1) * r, Math.sin(a + k * 2.1) * r); } g.lineWidth = 7 - k; g.strokeStyle = `rgba(${200 - k * 30},255,${200 - k * 20},.9)`; g.stroke(); } });
  addTex('crystal', 128, (g) => { g.translate(64, 64); for (let k = 0; k < 6; k++) { g.save(); g.rotate(k / 6 * Math.PI * 2); g.beginPath(); g.moveTo(0, 0); g.lineTo(10, -20); g.lineTo(0, -60); g.lineTo(-10, -20); g.closePath(); g.fillStyle = 'rgba(200,245,255,.95)'; g.fill(); g.strokeStyle = '#5ab8e8'; g.lineWidth = 3; g.stroke(); g.restore(); } });
  addTex('rock', 128, (g) => { g.beginPath(); g.moveTo(20, 90); g.lineTo(40, 30); g.lineTo(80, 18); g.lineTo(110, 60); g.lineTo(96, 104); g.lineTo(44, 112); g.closePath(); g.fillStyle = '#9a7350'; g.fill(); g.lineWidth = 6; g.strokeStyle = '#4a3220'; g.stroke(); g.beginPath(); g.moveTo(48, 40); g.lineTo(70, 70); g.lineTo(60, 100); g.strokeStyle = '#6a4a30'; g.lineWidth = 4; g.stroke(); });
  addTex('heal', 128, (g) => { const gr = g.createRadialGradient(64, 64, 4, 64, 64, 62); gr.addColorStop(0, 'rgba(230,255,220,1)'); gr.addColorStop(.4, 'rgba(120,240,120,.7)'); gr.addColorStop(1, 'rgba(60,200,80,0)'); g.fillStyle = gr; g.fillRect(0, 0, 128, 128); g.fillStyle = '#fff'; g.fillRect(54, 28, 20, 72); g.fillRect(28, 54, 72, 20); });
  addTex('healRing', 256, (g) => { g.beginPath(); g.arc(128, 128, 110, 0, 7); g.lineWidth = 14; g.strokeStyle = 'rgba(140,255,140,.95)'; g.stroke(); g.beginPath(); g.arc(128, 128, 86, 0, 7); g.lineWidth = 5; g.strokeStyle = 'rgba(220,255,200,.9)'; g.stroke(); });
  addTex('bubble', 64, (g) => { g.beginPath(); g.arc(32, 32, 26, 0, 7); g.fillStyle = 'rgba(170,90,220,.75)'; g.fill(); g.lineWidth = 4; g.strokeStyle = 'rgba(90,30,140,.9)'; g.stroke(); g.beginPath(); g.arc(24, 22, 7, 0, 7); g.fillStyle = 'rgba(255,255,255,.8)'; g.fill(); });
  addTex('starY', 64, (g) => { g.translate(32, 32); g.beginPath(); for (let i = 0; i < 10; i++) { const r = i % 2 ? 11 : 28, a = i / 10 * Math.PI * 2 - Math.PI / 2; g.lineTo(Math.cos(a) * r, Math.sin(a) * r); } g.closePath(); g.fillStyle = '#ffe44a'; g.fill(); g.lineWidth = 3; g.strokeStyle = '#a06000'; g.stroke(); });
  addTex('smokeP', 128, (g) => { for (const [x, y, r] of [[64, 66, 40], [36, 74, 28], [92, 74, 28], [52, 44, 28], [80, 46, 26]]) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = 'rgba(160,110,210,.9)'; g.fill(); } g.globalCompositeOperation = 'source-atop'; g.fillStyle = 'rgba(90,50,140,.5)'; g.fillRect(0, 80, 128, 48); });
  addTex('orb', 128, (g) => { const gr = g.createRadialGradient(64, 64, 4, 64, 64, 62); gr.addColorStop(0, 'rgba(255,255,230,1)'); gr.addColorStop(.25, 'rgba(255,200,90,1)'); gr.addColorStop(.5, 'rgba(255,110,40,.75)'); gr.addColorStop(1, 'rgba(255,60,20,0)'); g.fillStyle = gr; g.fillRect(0, 0, 128, 128); });
  addTex('mark', 128, (g) => { g.font = '900 110px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineWidth = 14; g.strokeStyle = '#3a1400'; g.strokeText('!', 64, 70); g.fillStyle = '#ffd23a'; g.fillText('!', 64, 70); });
  addTex('qmark', 128, (g) => { g.font = '900 104px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineWidth = 14; g.strokeStyle = '#102a44'; g.strokeText('?', 64, 70); g.fillStyle = '#8fd0ff'; g.fillText('?', 64, 70); });
  addTex('claw', 256, (g) => { g.translate(128, 128); for (let k = -1; k <= 1; k++) { g.beginPath(); g.moveTo(-100, -60 + k * 30); g.quadraticCurveTo(0, k * 30 + 10, 100, 60 + k * 30); g.lineWidth = 16; g.strokeStyle = 'rgba(255,160,60,.9)'; g.lineCap = 'round'; g.stroke(); g.lineWidth = 6; g.strokeStyle = '#fff'; g.stroke(); } });
  addTex('arrowD', 64, (g) => { g.beginPath(); g.moveTo(20, 6); g.lineTo(44, 6); g.lineTo(44, 30); g.lineTo(58, 30); g.lineTo(32, 60); g.lineTo(6, 30); g.lineTo(20, 30); g.closePath(); g.fillStyle = '#fff'; g.fill(); g.lineWidth = 4; g.strokeStyle = 'rgba(0,0,0,.6)'; g.stroke(); });
  addTex('crack', 256, (g) => { g.translate(128, 128); g.strokeStyle = 'rgba(60,40,25,.85)'; g.lineCap = 'round'; for (let k = 0; k < 8; k++) { let x = 0, y = 0, a = k / 8 * Math.PI * 2; g.beginPath(); g.moveTo(0, 0); for (let s = 0; s < 6; s++) { a += (Math.random() - .5) * .8; x += Math.cos(a) * 18; y += Math.sin(a) * 18; g.lineTo(x, y); } g.lineWidth = 6; g.stroke(); } });
  const fx = (t, p, o) => { ES.stats.fx++; return ctx.fx(t, p, o); };
  const burst = ctx.burst;

  // =====================================================================
  //  地面の判定・経路探索（A*：0.5m のマス。通れるかは マップの当たり判定で しらべて おぼえる）
  // =====================================================================
  const NAV = { cell: .5, grid: new Map() };
  const nkey = (i, j) => i * 65536 + j;
  function walkable(i, j) {
    const k = nkey(i, j); let v = NAV.grid.get(k); if (v !== undefined) return v;
    const x = (i + .5) * NAV.cell, z = (j + .5) * NAV.cell, p = V(x, 0, z); ctx.collide(p, .42);
    v = Math.abs(p.x - x) + Math.abs(p.z - z) < .01 && (!ctx.inBounds || ctx.inBounds(x, z)); NAV.grid.set(k, v); return v;
  }
  const cellOf = (p) => [Math.floor(p.x / NAV.cell), Math.floor(p.z / NAV.cell)];
  function lineFree(a, b) {        // マス で まっすぐ 行けるか（低いものも ふくめて）
    const d = Math.hypot(b.x - a.x, b.z - a.z), n = Math.ceil(d / (NAV.cell * .5));
    for (let k = 1; k < n; k++) { const t = k / n, [i, j] = cellOf(V(lerp(a.x, b.x, t), 0, lerp(a.z, b.z, t))); if (!walkable(i, j)) return false; }
    return true;
  }
  function findPath(from, to, maxNodes = 2500) {
    const [si, sj] = cellOf(from); let [ti, tj] = cellOf(to);
    if (!walkable(ti, tj)) {               // ゴールが 通れない（木のそば など）→ 近くの 通れるマス
      let best = null, bd = 1e9; for (let r = 1; r <= 3 && !best; r++) for (let di = -r; di <= r; di++) for (let dj = -r; dj <= r; dj++) if (walkable(ti + di, tj + dj)) { const d = di * di + dj * dj; if (d < bd) { bd = d; best = [ti + di, tj + dj]; } }
      if (!best) return null; [ti, tj] = best;
    }
    const open = [[0, si, sj]], g = new Map([[nkey(si, sj), 0]]), came = new Map(); let n = 0;
    const h = (i, j) => { const dx = Math.abs(i - ti), dz = Math.abs(j - tj); return (dx + dz) + (1.414 - 2) * Math.min(dx, dz); };
    while (open.length && n++ < maxNodes) {
      let bi = 0; for (let k = 1; k < open.length; k++) if (open[k][0] < open[bi][0]) bi = k;
      const [, i, j] = open[bi]; open[bi] = open[open.length - 1]; open.pop();
      if (i === ti && j === tj) {
        const pts = [V(to.x, 0, to.z)]; let k = nkey(i, j);
        while (came.has(k)) { const [ci, cj] = came.get(k); k = nkey(ci, cj); pts.push(V((ci + .5) * NAV.cell, 0, (cj + .5) * NAV.cell)); }   // マイナスの 座標でも ただしく もどす
        pts.reverse();
        const sm2 = [from.clone()]; let a = 0;             // 見通しで まびく
        while (a < pts.length - 1) { let b = pts.length - 1; while (b > a + 1 && !lineFree(pts[a], pts[b])) b--; sm2.push(pts[b]); a = b; }
        return sm2.slice(1);
      }
      const gc = g.get(nkey(i, j));
      for (const [di, dj, c] of [[1, 0, 1], [-1, 0, 1], [0, 1, 1], [0, -1, 1], [1, 1, 1.414], [1, -1, 1.414], [-1, 1, 1.414], [-1, -1, 1.414]]) {
        const ni = i + di, nj = j + dj; if (!walkable(ni, nj)) continue;
        if (di && dj && (!walkable(i + di, j) || !walkable(i, j + dj))) continue;
        const k = nkey(ni, nj), ng = gc + c; if (g.has(k) && g.get(k) <= ng) continue;
        g.set(k, ng); came.set(k, [i, j]); open.push([ng + h(ni, nj), ni, nj]);
      }
    }
    return null;
  }
  ES.findPath = findPath; ES.walkable = walkable; ES.lineFree = lineFree;
  // =====================================================================
  //  大きい キャラ用の 経路探索：2m の あらい マス（体の はばぶん あいているか）＋ ヒープの A*
  //   せまい 路地には 入らない。長い きょり（街の はしから 学校まで）でも 重くならない
  // =====================================================================
  const WIDE = { cell: 2, grid: new Map() };
  function wideOK(i, j, r) {
    const k = nkey(i, j) + r * 1e10; let v = WIDE.grid.get(k); if (v !== undefined) return v;
    const cx = (i + .5) * WIDE.cell, cz = (j + .5) * WIDE.cell; v = true;
    for (let a = -1; a < 8 && v; a++) { const x = a < 0 ? cx : cx + Math.sin(a / 8 * 6.283) * r, z = a < 0 ? cz : cz + Math.cos(a / 8 * 6.283) * r; const [fi, fj] = cellOf(V(x, 0, z)); if (!walkable(fi, fj)) v = false; }
    WIDE.grid.set(k, v); return v;
  }
  function lineFreeWide(a, b, r) {
    const dx = b.x - a.x, dz = b.z - a.z, d = Math.hypot(dx, dz) || 1, px = -dz / d * r * .85, pz = dx / d * r * .85;
    return lineFree(a, b) && lineFree(V(a.x + px, 0, a.z + pz), V(b.x + px, 0, b.z + pz)) && lineFree(V(a.x - px, 0, a.z - pz), V(b.x - px, 0, b.z - pz));
  }
  function findPathWide(from, to, r, maxNodes = 6000) {
    const C = WIDE.cell, cw = (p) => [Math.floor(p.x / C), Math.floor(p.z / C)];
    let [si, sj] = cw(from), [ti, tj] = cw(to);
    const near = (i0, j0) => { if (wideOK(i0, j0, r)) return [i0, j0]; for (let rr = 1; rr <= 3; rr++) for (let di = -rr; di <= rr; di++) for (let dj = -rr; dj <= rr; dj++) if (wideOK(i0 + di, j0 + dj, r)) return [i0 + di, j0 + dj]; return null; };
    const s0 = near(si, sj), t0 = near(ti, tj); if (!s0 || !t0) return null; [si, sj] = s0; [ti, tj] = t0;
    const heap = [], push = (f, i, j) => { heap.push([f, i, j]); let k = heap.length - 1; while (k) { const p = (k - 1) >> 1; if (heap[p][0] <= heap[k][0]) break; [heap[p], heap[k]] = [heap[k], heap[p]]; k = p; } };
    const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { heap[0] = last; let k = 0; for (;;) { const l = k * 2 + 1, rr = l + 1; let m = k; if (l < heap.length && heap[l][0] < heap[m][0]) m = l; if (rr < heap.length && heap[rr][0] < heap[m][0]) m = rr; if (m === k) break; [heap[m], heap[k]] = [heap[k], heap[m]]; k = m; } } return top; };
    const h = (i, j) => { const dx = Math.abs(i - ti), dz = Math.abs(j - tj); return (dx + dz) + (1.414 - 2) * Math.min(dx, dz); };
    const g = new Map([[nkey(si, sj), 0]]), came = new Map(); push(h(si, sj), si, sj); let n = 0;
    while (heap.length && n++ < maxNodes) {
      const [f, i, j] = pop(), gc = g.get(nkey(i, j)); if (f - h(i, j) > gc + 1e-6) continue;
      if (i === ti && j === tj) {
        const pts = [V(to.x, 0, to.z)]; let k = nkey(i, j);
        while (came.has(k)) { const [ci, cj] = came.get(k); k = nkey(ci, cj); pts.push(V((ci + .5) * C, 0, (cj + .5) * C)); }
        pts.reverse(); const out = [from.clone()]; let a = 0;
        while (a < pts.length - 1) { let b = pts.length - 1; while (b > a + 1 && !lineFreeWide(pts[a], pts[b], r)) b--; out.push(pts[b]); a = b; }
        return out.slice(1);
      }
      for (const [di, dj, c] of [[1, 0, 1], [-1, 0, 1], [0, 1, 1], [0, -1, 1], [1, 1, 1.414], [1, -1, 1.414], [-1, 1, 1.414], [-1, -1, 1.414]]) {
        const ni = i + di, nj = j + dj; if (!wideOK(ni, nj, r)) continue; if (di && dj && (!wideOK(i + di, j, r) || !wideOK(i, j + dj, r))) continue;
        const k = nkey(ni, nj), ng = gc + c; if (g.has(k) && g.get(k) <= ng) continue;
        g.set(k, ng); came.set(k, [i, j]); push(ng + h(ni, nj), ni, nj);
      }
    }
    return null;
  }
  ES.findPathWide = findPathWide; ES.wideOK = wideOK;

  // =====================================================================
  //  判定の形（地面の 2D）：扇・円・ドーナツ・長方形・直線・十字・複数円・広がる輪・カプセル。予告と判定は 同じデータ
  // =====================================================================
  function mkShape(spec, o, face, scale = 1) {
    const s = { ...spec, o: o.clone(), face, R: (spec.range || spec.radius || 1) * U * scale, inner: (spec.inner || 0) * U * scale, W: (spec.width || 1) * U * scale, L: (spec.length || spec.range || 1) * U * scale,
      y0: o.y + (spec.yMin ?? 0) * U, y1: o.y + (spec.yMax ?? 1.6) * U * Math.max(1, scale * .6) };
    if (spec.points) s.points = spec.points.map(p => p.clone());
    return s;
  }
  function inShape(sh, x, z, r) {
    const dx = x - sh.o.x, dz = z - sh.o.z, d = Math.hypot(dx, dz);
    switch (sh.type) {
      case 'circle': return d <= sh.R + r;
      case 'donut': return d <= sh.R + r && d >= sh.inner - r;
      case 'wave': return d <= sh.R + r && d >= Math.max(0, sh.R - sh.W) - r;
      case 'sector': { if (d - r > sh.R) return false; if (d <= r) return true; return Math.abs(angTo(sh.face, Math.atan2(dx, dz))) <= deg(sh.angle) / 2 + Math.asin(Math.min(1, r / d)); }
      case 'rect': case 'line': { const lz = dx * Math.sin(sh.face) + dz * Math.cos(sh.face), lx = dx * Math.cos(sh.face) - dz * Math.sin(sh.face); return Math.abs(lx) <= sh.W / 2 + r && lz >= -r && lz <= sh.L + r; }
      case 'cross': { for (const f of [sh.face, sh.face + Math.PI / 2]) { const lz = dx * Math.sin(f) + dz * Math.cos(f), lx = dx * Math.cos(f) - dz * Math.sin(f); if (Math.abs(lx) <= sh.W / 2 + r && Math.abs(lz) <= sh.R + r) return true; } return false; }
      case 'multi': return sh.points.some(p => Math.hypot(x - p.x, z - p.z) <= sh.R + r);
      case 'ult': { if (x < sh.a[0] - r || x > sh.b[0] + r || z < sh.a[1] - r || z > sh.b[1] + r) return false; return !sh.safe.some(c => Math.abs(x - c.x) <= c.w / 2 && Math.abs(z - c.z) <= c.h / 2); }
      case 'capsule': { const ax = sh.a.x, az = sh.a.z, bx = sh.b.x, bz = sh.b.z, ux = bx - ax, uz = bz - az, L2 = ux * ux + uz * uz || 1e-9, t = clamp(((x - ax) * ux + (z - az) * uz) / L2, 0, 1); return Math.hypot(x - (ax + ux * t), z - (az + uz * t)) <= sh.R + r; }
    }
    return false;
  }
  function hitsPlayer(sh) {
    for (const hb of ctx.playerHurtbox()) {
      for (let k = 0; k <= 4; k++) { const p = hb.a.clone().lerp(hb.a, hb.b, k / 4); if (sh.y0 != null && (p.y + hb.r < sh.y0 || p.y - hb.r > sh.y1)) continue; if (inShape(sh, p.x, p.z, hb.r)) return true; }
    }
    return false;
  }
  ES.inShape = inShape; ES.mkShape = mkShape; ES.hitsPlayer = hitsPlayer;

  // ---- 予告（地面）：うすい外がわ ＋ 中が だんだん うまる。攻撃の直前に こく ----
  const TELE = []; const meshCache = {};
  function discMesh(n = 40) { if (meshCache.disc) return meshCache.disc; const pos = [0, 0, 0], idx = []; for (let i = 0; i <= n; i++) { const a = i / n * Math.PI * 2; pos.push(Math.sin(a), 0, Math.cos(a)); if (i) idx.push(0, i, i + 1); } const m = new Mesh(app.graphicsDevice); m.setPositions(pos); m.setIndices(idx); m.update(); return (meshCache.disc = m); }
  function sectorMesh(angle) { const k = 'sec' + angle; if (meshCache[k]) return meshCache[k]; const n = 32, A2 = deg(angle) / 2, pos = [0, 0, 0], idx = []; for (let i = 0; i <= n; i++) { const a = -A2 + 2 * A2 * i / n; pos.push(Math.sin(a), 0, Math.cos(a)); if (i) idx.push(0, i, i + 1); } const m = new Mesh(app.graphicsDevice); m.setPositions(pos); m.setIndices(idx); m.update(); return (meshCache[k] = m); }
  function ringMesh(inner) { const k = 'ring' + inner.toFixed(3); if (meshCache[k]) return meshCache[k]; const n = 48, pos = [], idx = []; for (let i = 0; i <= n; i++) { const a = i / n * Math.PI * 2; pos.push(Math.sin(a) * inner, 0, Math.cos(a) * inner, Math.sin(a), 0, Math.cos(a)); if (i) { const b = (i - 1) * 2; idx.push(b, b + 1, b + 3, b, b + 3, b + 2); } } const m = new Mesh(app.graphicsDevice); m.setPositions(pos); m.setIndices(idx); m.update(); return (meshCache[k] = m); }
  function rectMesh() { if (meshCache.rect) return meshCache.rect; const m = new Mesh(app.graphicsDevice); m.setPositions([-.5, 0, 0, .5, 0, 0, .5, 0, 1, -.5, 0, 1]); m.setIndices([0, 1, 2, 0, 2, 3]); m.update(); return (meshCache.rect = m); }
  function crossMesh() { if (meshCache.cross) return meshCache.cross; const m = new Mesh(app.graphicsDevice); m.setPositions([-.5, 0, -1, .5, 0, -1, .5, 0, 1, -.5, 0, 1, -1, 0, -.5, 1, 0, -.5, 1, 0, .5, -1, 0, .5]); m.setIndices([0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]); m.update(); return (meshCache.cross = m); }
  function teleMat(col, op) { const m = new StandardMaterial(); m.useLighting = false; m.diffuse = new Color(0, 0, 0); m.emissive = new Color(...col); m.opacity = op; m.blendType = BLEND_NORMAL; m.depthWrite = false; m.cull = CULLFACE_NONE; m.depthBias = -2; m.slopeDepthBias = -2; m.update(); return m; }
  function teleParts(sh) {
    const R = sh.R;
    switch (sh.type) {
      case 'circle': case 'wave': return [{ mesh: discMesh(), sx: R, sz: R }];
      case 'sector': return [{ mesh: sectorMesh(sh.angle), sx: R, sz: R, yaw: sh.face }];
      case 'donut': return [{ mesh: ringMesh(sh.inner / R), sx: R, sz: R }];
      case 'rect': case 'line': return [{ mesh: rectMesh(), sx: sh.W, sz: sh.L, yaw: sh.face }];
      case 'cross': return [{ mesh: crossMesh(), sx: sh.W, sz: sh.R, yaw: sh.face }, { mesh: crossMesh(), sx: sh.R * 2, sz: sh.W / 2 * 2, yaw: sh.face, hide: true }];
      case 'multi': return sh.points.map(p => ({ mesh: discMesh(), sx: R, sz: R, at: p }));
    }
    return [];
  }
  let teleY = 0;
  function showTele(sh, time, o = {}) {
    const parts = teleParts(sh).filter(p => !p.hide), y = .04 + (teleY = (teleY + 1) % 8) * .004, items = [];
    for (const pt of parts) {
      // 使いまわす形は 予告を消しても こわさない（こわすと 次の予告で 描画が止まる＝フリーズ）
      if (!pt.mesh.__kept) { pt.mesh.incRefCount(); pt.mesh.__kept = 1; }
      const at = pt.at || sh.o;
      const mk = (op, col) => { const m = teleMat(col, op), e = new Entity(); e.addComponent('render', { meshInstances: [new MeshInstance(pt.mesh, m)], castShadows: false, receiveShadows: false }); app.root.addChild(e); e.setPosition(at.x, (at.y || 0) + y, at.z); e.setEulerAngles(0, (pt.yaw || 0) * 57.2958, 0); return { e, m }; };
      const outer = mk(.18, o.color || [1, .45, .1]), inner = mk(.32, o.inner || [1, .2, .08]);
      if (sh.type === 'cross') { outer.e.setLocalScale(sh.W, 1, sh.R); inner.e.setLocalScale(0, 1, 0); const o2 = mk(.18, o.color || [1, .45, .1]); o2.e.setEulerAngles(0, (pt.yaw || 0) * 57.2958 + 90, 0); o2.e.setLocalScale(sh.W, 1, sh.R); const i2 = mk(.32, [1, .2, .08]); i2.e.setEulerAngles(0, (pt.yaw || 0) * 57.2958 + 90, 0); items.push({ ...o2, sx: sh.W, sz: sh.R, kind: 'outer' }, { ...i2, sx: sh.W, sz: sh.R, kind: 'inner', grow: 'width' }); }
      else outer.e.setLocalScale(pt.sx, 1, pt.sz);
      items.push({ ...outer, sx: pt.sx, sz: pt.sz, kind: 'outer' }, { ...inner, sx: pt.sx, sz: pt.sz, kind: 'inner', grow: sh.type === 'rect' || sh.type === 'line' ? 'len' : sh.type === 'cross' ? 'width' : 'r' });
    }
    const t = { sh, time, t: 0, items, done: false, owner: o.owner || null, follow: o.follow || null, custom: !!o.color };
    TELE.push(t); return t;
  }
  function killTele(t) { if (!t || t.done) return; t.done = true; t.items.forEach(i => i.e.destroy()); }
  function teleUpdate(dt) {
    for (let i = TELE.length - 1; i >= 0; i--) {
      const t = TELE[i]; if (t.done) { TELE.splice(i, 1); continue; }
      t.t += dt; const k = clamp(t.t / t.time, 0, 1);
      for (const it of t.items) {
        if (it.kind === 'inner') {
          if (it.grow === 'len') it.e.setLocalScale(it.sx, 1, Math.max(.001, it.sz * k));
          else if (it.grow === 'width') it.e.setLocalScale(Math.max(.001, it.sx * k), 1, it.sz);
          else it.e.setLocalScale(Math.max(.001, it.sx * k), 1, Math.max(.001, it.sz * k));
          it.m.opacity = .22 + .25 * k; it.m.update();
        } else { it.m.opacity = k > .8 ? .3 + .25 * Math.sin(t.t * 40) * .5 + .15 : .16 + k * .1; if (!t.custom) it.m.emissive.set(1, lerp(.5, .15, k), lerp(.12, .05, k)); it.m.update(); }
      }
      if (t.t > t.time + 2) killTele(t);
    }
  }
  ES.showTele = showTele; ES.killTele = killTele; ES.TELE = TELE;

  // =====================================================================
  //  敵の モデル（キャラごとに 形と 動かす部品が ちがう）。マテリアルは 1体ずつ（白く光らせる ため）
  // =====================================================================
  function mat(hex, o = {}) { const m = new StandardMaterial(); m.diffuse = new Color().fromString(hex); m.gloss = o.gloss ?? .25; m.useMetalness = false; m.specularityFactor = .3; if (o.emi) m.emissive = new Color().fromString(o.emi); if (o.op != null) { m.opacity = o.op; m.blendType = BLEND_NORMAL; m.depthWrite = false; } m.update(); return m; }
  function prim(type, m, p, s, parent, r) { const e = new Entity(); e.addComponent('render', { type, material: m }); e.setLocalPosition(...p); e.setLocalScale(...s); if (r) e.setLocalEulerAngles(...r); parent.addChild(e); return e; }
  function eyeBig(parent, y, z, s, iris = '#3fb08a', sclera = '#fff8c8') {
    const g = new Entity(); g.setLocalPosition(0, y, z); parent.addChild(g);
    prim('sphere', mat(sclera), [0, 0, 0], [s, s * 1.05, s * .45], g); prim('sphere', mat(iris), [0, 0, s * .2], [s * .55, s * .62, s * .2], g);
    prim('box', mat('#111'), [0, 0, s * .3], [s * .1, s * .45, s * .05], g); prim('sphere', mat('#fff', { emi: '#ffffff' }), [-s * .16, s * .18, s * .32], [s * .14, s * .14, s * .06], g);
    return g;
  }
  function eyesTwo(parent, y, z, s, gap) { const g = new Entity(); g.setLocalPosition(0, y, z); parent.addChild(g); for (const sx of [-1, 1]) { prim('sphere', mat('#fff'), [sx * gap, 0, 0], [s, s * 1.2, s * .5], g); prim('sphere', mat('#1a1a1a'), [sx * gap, -s * .1, s * .2], [s * .45, s * .6, s * .25], g); } return g; }
  function arm(parent, side, y, len, r, m, fist = 0) { const pv = new Entity(); pv.setLocalPosition(side * .36, y, 0); parent.addChild(pv); prim('capsule', m, [side * .02, -len / 2, 0], [r, len, r], pv); if (fist) prim('sphere', m, [side * .02, -len, 0], [fist, fist, fist], pv); return pv; }
  const BUILD = {
    dummy(B) { const b = mat('#7a4fb0'); prim('cylinder', mat('#5a4a3a'), [0, .08, 0], [.45, .16, .45], B.body); prim('capsule', b, [0, .55, 0], [.55, .9, .55], B.body); B.eye = eyesTwo(B.body, .72, .25, .1, .1); B.mats.push(b); B.top = 1.1; },
    punch(B) { const b = mat('#7a4fb8'), d = mat('#5a3a90'); prim('sphere', b, [0, .55, 0], [.75, .8, .7], B.body); prim('cylinder', d, [0, .14, 0], [.5, .2, .45], B.body);
      for (const s of [-1, 1]) prim('cone', mat('#ffcf3a'), [s * .18, 1.02, 0], [.12, .24, .12], B.body, [0, 0, -s * 14]);
      B.eye = eyeBig(B.body, .65, .3, .26); B.armL = arm(B.body, -1, .62, .3, .1, d, .17); B.armR = arm(B.body, 1, .62, .3, .1, d, .17); B.mats.push(b, d); B.top = 1.2; },
    bag(B) {                                                      // ふくろブスイ：コンビニ袋の おばけ（結んだ持ち手が ツノ・一つ目・しっぽ）
      const w = mat('#f4f5f2', { gloss: .55 }), g2 = mat('#e2e6e2', { gloss: .5 });
      prim('sphere', w, [0, .55, 0], [.72, .62, .6], B.body); prim('sphere', w, [0, .35, 0], [.66, .45, .55], B.body);
      prim('cone', g2, [0, .14, -.18], [.3, .45, .3], B.body, [-120, 0, 0]);                       // しっぽ（すそ）
      prim('cylinder', g2, [0, .92, 0], [.12, .16, .12], B.body);                                   // 結び目
      for (const s of [-1, 1]) prim('capsule', w, [s * .1, 1.14, 0], [.07, .34, .07], B.body, [0, 0, s * 28]);   // 持ち手（ツノ）
      prim('box', mat('#2f9a4a'), [-.18, .34, .3], [.14, .1, .01], B.body); prim('sphere', mat('#2f9a4a'), [.12, .34, .3], [.08, .1, .01], B.body);   // 緑の印刷
      B.eye = eyeBig(B.body, .62, .3, .22, '#2fb07a', '#ffffff');
      B.armL = arm(B.body, -1, .45, .2, .05, w); B.armR = arm(B.body, 1, .45, .2, .05, w); B.mats.push(w, g2); B.top = 1.35; },
    mage(B, tint) { const b = mat('#6a5aa8'), c = mat(tint || '#ff7a3a', { emi: tint || '#ff7a3a' }); prim('sphere', b, [0, .7, 0], [.6, .62, .58], B.body); prim('cone', b, [0, .3, 0], [.5, .5, .5], B.body, [180, 0, 0]); prim('cone', mat('#3a2f70'), [0, 1.12, 0], [.55, .5, .55], B.body);
      B.eye = eyesTwo(B.body, .75, .26, .09, .12); B.orb = prim('sphere', c, [0, .6, .5], [.2, .2, .2], B.body); B.armL = arm(B.body, -1, .65, .22, .06, b); B.armR = arm(B.body, 1, .65, .22, .06, b); B.mats.push(b); B.top = 1.35; B.float = .25; },
    tank(B) { const b = mat('#7d828a'), d = mat('#55595f'); prim('box', b, [0, .55, 0], [.9, .8, .7], B.body); prim('box', d, [0, .98, 0], [.6, .2, .5], B.body); prim('cylinder', d, [0, .1, 0], [.7, .2, .6], B.body);
      B.eye = eyesTwo(B.body, .7, .36, .09, .16); B.armL = arm(B.body, -1.4, .7, .4, .16, d, .24); B.armR = arm(B.body, 1.4, .7, .4, .16, d, .24); B.mats.push(b, d); B.top = 1.3; },
    healer(B) { const b = mat('#f2a0c0'); prim('sphere', b, [0, .5, 0], [.62, .62, .6], B.body); prim('cylinder', mat('#fff6a0', { emi: '#a89030' }), [0, 1.0, 0], [.42, .03, .42], B.body); prim('cone', mat('#7ad070'), [0, .86, 0], [.14, .2, .14], B.body);
      B.eye = eyesTwo(B.body, .58, .27, .08, .11); B.armL = arm(B.body, -1, .5, .2, .06, b); B.armR = arm(B.body, 1, .5, .2, .06, b); B.mats.push(b); B.top = 1.2; B.float = .15; },
    ranger(B) { const b = mat('#5aa060'), d = mat('#3a7040'); prim('sphere', b, [0, .55, 0], [.66, .7, .6], B.body); for (let k = 0; k < 4; k++) { const a = k / 4 * Math.PI * 2 + .4; prim('capsule', d, [Math.sin(a) * .22, .12, Math.cos(a) * .22], [.09, .32, .09], B.body, [Math.cos(a) * 40, 0, -Math.sin(a) * 40]); }
      B.eye = eyeBig(B.body, .65, .28, .2, '#c03ad0'); B.armL = arm(B.body, -1, .55, .3, .06, d); B.armR = arm(B.body, 1, .55, .3, .06, d); B.mats.push(b, d); B.top = 1.2; },
    elite(B) { const b = mat('#c8403a'), d = mat('#8a2620'); prim('sphere', b, [0, .55, 0], [.82, .85, .74], B.body); prim('cylinder', d, [0, .14, 0], [.56, .2, .5], B.body);
      for (const s of [-1, 1]) prim('cone', mat('#ffd34a', { emi: '#806010' }), [s * .2, 1.07, 0], [.15, .34, .15], B.body, [0, 0, -s * 16]);
      B.eye = eyeBig(B.body, .65, .32, .26, '#ffb020'); B.armL = arm(B.body, -1.1, .62, .34, .12, d, .2); B.armR = arm(B.body, 1.1, .62, .34, .12, d, .2); B.mats.push(b, d); B.top = 1.3; },
    mid(B) { const b = mat('#8a6a4a'), d = mat('#5a4030'); prim('sphere', b, [0, .55, 0], [.95, .85, .85], B.body); prim('cylinder', mat('#e8e0d0'), [0, .3, 0], [.92, .12, .82], B.body);
      for (const s of [-1, 1]) prim('cone', mat('#f0f0e8'), [s * .3, .95, .05], [.14, .3, .14], B.body, [0, 0, -s * 30]);
      B.eye = eyesTwo(B.body, .7, .38, .1, .18); B.armL = arm(B.body, -1.3, .62, .36, .14, d, .22); B.armR = arm(B.body, 1.3, .62, .36, .14, d, .22); B.mats.push(b, d); B.top = 1.2; },
    boss(B) { const b = mat('#5a3a8a'), d = mat('#3a2560'), h = mat('#ffd34a', { emi: '#604000' });
      prim('capsule', b, [0, .62, 0], [.7, .75, .6], B.body); prim('sphere', b, [0, 1.12, .05], [.5, .45, .45], B.body);
      for (const s of [-1, 1]) prim('capsule', d, [s * .2, .15, 0], [.22, .35, .22], B.body);
      B.hornE = new Entity(); B.body.addChild(B.hornE); for (const s of [-1, 1]) prim('cone', h, [s * .14, 1.42, .02], [.1, .26, .1], B.hornE, [0, 0, -s * 18]);
      B.eye = eyeBig(B.body, 1.12, .32, .2, '#e03a3a', '#fff4a0'); B.mouth = prim('box', mat('#1a0a20'), [0, .95, .36], [.22, .05, .04], B.body);
      B.armL = arm(B.body, -1.15, .78, .42, .1, d, .17); B.armR = arm(B.body, 1.15, .78, .42, .1, d, .17); B.mats.push(b, d, h); B.top = 1.6; },
  };
  function buildModel(T, tint) {
    if (T.glb) return buildGlb(T);
    const root = new Entity('enemy'), body = new Entity('body'); root.addChild(body); app.root.addChild(root);
    const B = { root, body, mats: [], top: 1.2, float: 0 }; (BUILD[T.model] || BUILD.punch)(B, tint);
    const s = (T.scale || 1) * U; body.setLocalScale(s, s, s); B.s = s;
    body.findComponents('render').forEach(r => {
      // かげは 大きい部品だけ（目・口・角・手などの 小さい部品は かげを出さない）
      const sc = r.entity.getLocalScale(); r.castShadows = Math.max(sc.x, sc.y, sc.z) >= .3; r.receiveShadows = true;
      r.meshInstances.forEach(mi => { if (!B.mats.includes(mi.material)) B.mats.push(mi.material); }); });
    B.baseEmi = B.mats.map(m => m.emissive.clone());
    return B;
  }

  // =====================================================================
  //  敵を つくる
  // =====================================================================
  function typeOf(key) {
    if (TYPES[key]) return { key, ...TYPES[key] };
    const v = data.variants && data.variants[key]; if (!v) return null;
    return { key, ...TYPES[v.base], ...v, base: v.base };
  }
  const roles = { melee: 'melee', fast: 'melee', tank: 'melee', elite: 'melee', mid: 'melee', ranged: 'ranged', ranger: 'ranged', healer: 'healer', boss: 'boss', dummy: 'none' };
  function spawn(key, x, z, o = {}) {
    const T = typeOf(key); if (!T) { console.warn('敵の種類がない', key); return null; }
    if (ES.netBlock && !o.net) return null;          // オンラインの ゲスト：敵は ホストの 知らせ（o.net）でだけ 出す
    const lv = o.level || 1, lm = 1 + (lv - 1) * .08;
    const M = buildModel(T, T.tint), s = M.s;
    const hpMax = Math.round(T.hp * lm);
    const en = {
      key, T, kind: key, E: { name: T.name, hurtboxes: T.hurtboxes.map(h => ({ ...h, p0: h.p0.map(v => v * s), p1: h.p1 ? h.p1.map(v => v * s) : null, r: h.r * s })) },
      root: M.root, body: M.body, M, pos: V(x, 0, z), home: V(x, 0, z), face: o.face ?? Math.random() * 6.28, r: T.collider * s, large: T.size !== 'small', size: T.size,
      hp: hpMax, hpMax, st: { chi: T.chi * lm, you: T.you * lm, mam: T.mam * lm, speed: T.speed }, lv,
      state: 'Spawn', stT: 0, cds: {}, poise: 0, statuses: {}, immune: 0, stop: 0, flash: 0, alertT: 0, seen: false, lastSeen: null, lostT: 0,
      path: null, pathT: 0, slot: null, token: false, tokenWait: 0, skill: null, step: 0, attack: null, kbV: V(), kbLeft: 0, shake: 0, top: M.top * s + (M.float || 0) * s,
      phase: Math.random() * 10, blink: rnd(1, 4), look: 0, patrol: null, patrolWait: rnd(.5, 2), ai: o.ai || T.ai || roles[T.role] || 'melee', aiT: Math.random() * .2, group: o.group || null,
      spawnT: 0, deadT: 0, rewarded: false, hpShowT: 0, guardT: 0, dmgCut: 1, placed: !!o.placed, id: ++ES.attackId,
    };
    en.hpEl = document.createElement('div'); en.hpEl.className = 'ehp' + (en.large ? ' big' : ''); en.hpEl.innerHTML = `<i style="width:100%"></i><u style="width:100%"></u><b>${T.name}</b>`; ctx.numLayer.appendChild(en.hpEl); en.hpEl.style.opacity = 0;
    en.hpGhost = 1;
    en.root.setPosition(x, 0, z);            // 出現の 大きさは body で（root は 1 のまま）
    if (T.role === 'boss') { en.boss = { phase: 0, rage: false, down: 0, downImmune: 0, downGauge: 0, hornHP: (T.parts.horn || {}).break || 0, hornBroken: false, partHits: {}, rest: 1.5, active: false, intro: 0 }; ES.boss = en; en.state = 'Idle'; en.root.setLocalScale(1, 1, 1); en.spawnT = 9; }
    else { fx('smokeP', en.pos.clone().add(V(0, .4 * U, 0)), { life: G.spawnTime + .3, s0: .6 * U, s1: 1.6 * U * Math.max(1, s / U), a0: .95 }); fx('glow', en.pos.clone().add(V(0, .1, 0)), { life: G.spawnTime, s0: .4, s1: 1.4 * U, a0: .8, add: true, mode: 'flat', color: [.8, .5, 1] }); if (!o.silent) sfx('poof', en.pos, .6); }
    if (en.T.ai === 'bag') bagInit(en);
    if (en.T.ai === 'sensei' || en.T.ai === 'senseiClone') { senseiInit(en); en.headHB = en.E.hurtboxes.find(h => h.part === 'head') || null; }
    en.nid = o.nid ?? ++ES.nidN;                      // オンラインで 敵を 見分ける 番号（全員 同じ 順で 出すので そろう）
    enemies.push(en); ES.stats.spawned++;
    if (ES.onSpawn) ES.onSpawn(en, o);
    return en;
  }
  ES.spawn = spawn;

  // =====================================================================
  //  状態（ステート）・のけぞり・ノックバック・ダウン
  // =====================================================================
  const targetable = (en) => en.hp > 0 && !['Spawn', 'Dead', 'Despawn'].includes(en.state) && !(en.boss && !en.boss.active && !(en.sen && ['patrol', 'search', 'escape'].includes(en.sen.mode))) && !(en.sen && en.sen.mode === 'wait');
  ES.targetable = targetable;
  function setState(en, s) { en.state = s; en.stT = 0; }
  function cancelAttack(en) {
    if (en.attack) { killTele(en.attack.tele); (en.attack.teles || []).forEach(killTele); if (en.attack.cdOnCancel != null) startCd(en, en.attack.id, en.attack.cdOnCancel); }
    en.attack = null; en.skill = null;
  }
  function startCd(en, id, mul = 1) { const S = SKD[id]; if (!S) return; let c = (S.cooldown || 0) * mul; if (en.boss) c *= curPhase(en).cdMul || 1; en.cds[id] = Math.max(en.cds[id] || 0, c); }
  function curPhase(en) { const ph = en.T.phases; return ph ? ph[en.boss.phase] : {}; }

  // プレイヤーの攻撃が 当たった（debug-battle の hitEnemy から）
  ES.onPlayerHit = (en, dmg, o) => {
    if (!targetable(en) && !(en.boss && en.boss.active)) return;
    if (en.sen && !en.T.clone) {
      if (en.sen.mode === 'patrol' || en.sen.mode === 'search') senseiFound(en);           // たたかれたら 戦闘へ
      if (en.invuln) { en.shake = .1; ctx.popNum('ノーダメージ', en.pos.clone().add(V(0, en.top * .6, 0)), 'info'); return; }
    }
    en.hp = Math.max(en.hpFloor || 0, en.hp - dmg);
    if (en.sen && en.hpFloor && en.hp <= en.hpFloor) { en.hpShowT = 4; senseiEscape(en); return; } en.hpShowT = 4; en.flash = o.stop === 'strong' ? .1 : .065;
    en.stop = Math.min(G.hitstop.max, Math.max(en.stop, o.hitstopT || 0));
    if (!en.seen) { en.seen = true; en.lastSeen = P.pos.clone(); if (['Idle', 'Patrol', 'Return'].includes(en.state)) setState(en, 'Alert'), en.alertT = .1; }
    en.lastSeen = P.pos.clone(); en.lostT = 0;
    // 怯み値：たまると 大きく のけぞる・ダウン
    const pw = o.poise ?? (o.stop === 'strong' ? 28 : 10);
    en.poise += pw;
    const away = V(en.pos.x - P.pos.x, 0, en.pos.z - P.pos.z); if (away.lengthSq() < 1e-6) away.copy(fwdOf(P.face)); away.normalize();
    en.hitDir = away.clone();
    if (en.hp <= 0) { kill(en); return; }
    if (en.bag) { bagHit(en, o, away, pw); return; }
    if (en.boss) {
      if (en.sen) { en.shake = o.stop === 'strong' ? .25 : .1; if (o.stop === 'strong') en.sen.fl.forEach(L => { L.x.v += rnd(-30, 30); L.z.v += rnd(-30, 30); }); if (en.sen.mode !== 'battle' && en.sen.mode !== 'found') return; }
      // ボス：ふつうの攻撃では とまらない。ダウンの たまり
      if (en.boss.downImmune <= 0 && en.state !== 'Down') { en.boss.downGauge += pw; if (en.boss.downGauge >= en.T.poise) bossDown(en); }
      return;
    }
    const armor = en.attack && en.attack.armor && en.state !== 'AttackRecovery';
    const T = en.T, heavyReact = o.stop === 'strong' || (o.knock || 0) > .3 * U;
    let knock = (o.knock || 0) * (en.size === 'mid' ? .35 : 1);
    if (en.state === 'Guard') { knock *= .3; return; }
    if (en.poise >= T.poise) {                                  // 怯み値が こえた → 大きく のけぞる（中型は 気絶）
      en.poise = 0; cancelAttack(en);
      if (en.size === 'mid') { setState(en, 'Stun'); en.stunT = 1.6; addStatusFx(en, 'stun'); }
      else if (knock > .6 * U) { setState(en, 'Knockback'); en.kbV = away.clone().mulScalar(knock / .35); en.kbLeft = .35; }
      else { setState(en, 'Hit'); en.hitT = rnd(.25, .4); en.kbV = away.clone().mulScalar(Math.max(knock, .15 * U) / en.hitT); }
      return;
    }
    if (armor || en.size === 'mid') { en.shake = .15; return; }   // スーパーアーマー・中型：小さく ゆれるだけ
    cancelAttack(en);
    if (heavyReact && knock > .55 * U) { setState(en, 'Knockback'); en.kbV = away.clone().mulScalar(knock / .35); en.kbLeft = .35; }
    else { setState(en, 'Hit'); en.hitT = heavyReact ? rnd(.25, .4) : rnd(.12, .2); en.kbV = away.clone().mulScalar(Math.max(knock, .06 * U) / en.hitT); }
  };
  // ダメージの計算：基礎 ＝ 攻撃 × 威力 ÷ 100、防御 ＝ 100 ÷ (100 ＋ まもり)、× 属性 × 乱数 × クリティカル（部位・ダウンも）
  ES.calcDamage = (atk, power, target, o = {}) => {
    let d = atk * power / 100 * (100 / (100 + (target.mam || 0)));
    const el = o.element || 'none';
    if (el !== 'none' && target.weak && target.weak.includes(el)) d *= G.elementMul.weak;
    if (el !== 'none' && target.resist && target.resist.includes(el)) d *= G.elementMul.resist;
    d *= ES.testMode ? 1 : rnd(G.rand[0], G.rand[1]);
    const crit = !ES.testMode && !o.noCrit && Math.random() < (o.critRate ?? G.crit.rate);
    if (crit) d *= G.crit.mul;
    d *= (o.mul || 1);
    return { dmg: Math.max(1, Math.round(d)), crit };
  };
  // ボス：部位の倍率（ツノは こわれる）
  ES.partMul = (en, part) => {
    if (!en.boss || !part) return 1;
    const pd = en.T.parts[part]; if (!pd) return 1;
    let m = pd.mul || 1; if (en.state === 'Down') m *= en.T.down.mul;
    return m;
  };
  ES.partHit = (en, part, dmg) => {
    if (!en.boss || part !== 'horn' || en.boss.hornBroken) return;
    en.boss.hornHP -= dmg;
    if (en.boss.hornHP <= 0) {             // 部位破壊：ツノが おれる（見た目と 技が かわる）
      en.boss.hornBroken = true; en.M.hornE.enabled = false; const p = en.pos.clone().add(V(0, en.top * .95, 0));
      fx('starO', p, { life: .5, s0: 1, s1: 3.5 * U, a0: 1, spin: 2 }); burst(p, 30, 8, { s: .3, color: [1, .85, .3] }); ctx.toast('ツノを へしおった！'); sfx('impact', p, 1);
      ctx.popNum('ぶい はかい！', p.clone().add(V(0, 1, 0)), 'info');
    }
  };
  function bossDown(en) {
    const B = en.boss; cancelAttack(en); B.downGauge = 0; setState(en, 'Down'); en.downT = en.T.down.time;
    ctx.popNum('ダウン！', en.pos.clone().add(V(0, en.top + .5, 0)), 'info'); sfx(en.sen ? 'senseiDown' : 'bland', en.pos, 1); if (en.sen) cancelSensei(en); ctx.shake(.3, .25, en.pos);
    fx('dust', en.pos.clone().add(V(0, .3, 0)), { life: .8, s0: 3, s1: 9, a0: .9 });
  }
  function kill(en) {
    if (en.state === 'Dead' || en.state === 'Despawn') return;
    cancelAttack(en); setState(en, 'Dead'); en.deadT = 0; en.slot = null; en.token = false;
    for (const k in en.statuses) clearStatus(en, k);
    en.hpEl.style.opacity = 0;
    if (en.boss) { bossDefeat(en); return; }
    if (en.T.clone) { for (let k = 0; k < 14; k++) fx('glow', en.pos.clone().add(V(rnd(-1, 1), rnd(.5, 2.5) * U, rnd(-1, 1))), { life: .7, s0: .7, s1: .1, a0: 1, add: true, color: [.75, .35, 1], vel: V(rnd(-2, 2), rnd(1, 4), rnd(-2, 2)) }); sfx('poof', en.pos, .6); return; }
    ES.killsBy[en.key] = (ES.killsBy[en.key] || 0) + 1;
    if (en.bag) { sfx('bagDeflate', en.pos, .8); ES.kills++; emit('kill', en); return; }
    sfx('die', en.pos, .8);
    fx('starO', en.pos.clone().add(V(0, en.top * .5, 0)), { life: .35, s0: .4, s1: 1.4 * U, a0: 1, spin: 3 });
    ES.kills++; emit('kill', en);
  }
  ES.kill = kill;

  // =====================================================================
  //  状態異常（どく・どんそく・攻撃ダウン・防御ダウン・気絶・まひ・こんらん・移動制限）
  //   同じものは 重ねずに 時間を のばす。行動不能のあとは 少しのあいだ かからない
  // =====================================================================
  const STATUS = {
    poison: { name: 'どく', icon: '☠', color: '#b060e0' }, slow: { name: 'どんそく', icon: '🐢', color: '#6a8ac0' }, atkdown: { name: '攻撃↓', icon: '⚔↓', color: '#e05050' },
    defdown: { name: '防御↓', icon: '🛡↓', color: '#5080e0' }, stun: { name: '気絶', icon: '★', color: '#ffd84a', cc: true }, paralyze: { name: 'まひ', icon: '⚡', color: '#ffe04a', cc: true },
    confuse: { name: 'こんらん', icon: '?', color: '#e080e0' }, mirror: { name: '左右反転', icon: '⇄', color: '#9a50ff' }, bind: { name: '足どめ', icon: '⛓', color: '#a0a0a0' },
  };
  ES.STATUS = STATUS;
  function addStatus(u, type, time, o = {}) {
    const S = STATUS[type]; if (!S) return false;
    if (S.cc && (u.immune || 0) > 0) return false;
    const cur = u.statuses[type];
    if (cur) { cur.t = Math.max(cur.t, time); return true; }
    u.statuses[type] = { t: time, tick: o.tick || 1, dmg: o.dmg || 0, acc: 0 };
    if (u === P) emit('playerStatus', type, true);
    return true;
  }
  function clearStatus(u, type) { const s = u.statuses[type]; if (!s) return; if (s.fxe) s.fxe.t = s.fxe.life; delete u.statuses[type]; if (STATUS[type].cc) u.immune = G.statusImmune; if (u === P) emit('playerStatus', type, false); }
  function statusUpdate(u, dt, isPlayer) {
    u.immune = Math.max(0, (u.immune || 0) - dt);
    for (const k of Object.keys(u.statuses)) {
      const s = u.statuses[k]; s.t -= dt;
      if (k === 'poison') { s.acc += dt; if (s.acc >= s.tick) { s.acc -= s.tick; const d = Math.max(1, Math.round((isPlayer ? ctx.playerHpMax() : u.hpMax) * s.dmg)); if (isPlayer) ctx.damagePlayer(d, 'none', null, { noReact: true, poison: true }); else { u.hp = Math.max(1, u.hp - d); } fx('bubble', (isPlayer ? P.pos : u.pos).clone().add(V(rnd(-.3, .3), 1.2 * U * .6, rnd(-.3, .3))), { life: .7, s0: .25, s1: .1, vel: V(0, .8, 0), a0: .9 }); } }
      if (k === 'stun' && Math.random() < dt * 6) fx('starY', (isPlayer ? P.pos : u.pos).clone().add(V(Math.cos(ES.time * 6) * .35, (isPlayer ? 1.9 : u.top / U * 1.0) * (isPlayer ? 1 : U * .55) + .2, Math.sin(ES.time * 6) * .35)), { life: .3, s0: .22, s1: .15, a0: 1 });
      if (k === 'paralyze' && Math.random() < dt * 10) fx('bolt', (isPlayer ? P.pos : u.pos).clone().add(V(rnd(-.4, .4), rnd(.3, 1.4), rnd(-.4, .4))), { life: .1, s0: .3, s1: .2, a0: 1, add: true });
      if (k === 'slow' && Math.random() < dt * 4) fx('swirl', (isPlayer ? P.pos : u.pos).clone().add(V(0, .05, 0)), { life: .5, s0: .5, s1: .9, a0: .6, mode: 'flat', spin: 4, color: [.5, .6, 1] });
      if (s.t <= 0) clearStatus(u, k);
    }
  }
  ES.addStatus = addStatus; ES.clearStatus = clearStatus;
  ES.playerMods = () => {
    const s = P.statuses || {};
    return { move: (s.slow ? .55 : 1) * (s.bind ? 0 : 1), atk: s.atkdown ? .8 : 1, def: s.defdown ? 1.25 : 1, stunned: !!(s.stun || s.paralyze), confused: !!s.confuse };
  };
  function addStatusFx(en, type) { /* 気絶の星などは statusUpdate で */ en.statuses.stun = en.statuses.stun || { t: en.stunT || 1.5, acc: 0 }; }

  // =====================================================================
  //  敵の 攻撃（技の時間：Startup → Active → Recovery、Cooldown は 判定が おわってから）
  // =====================================================================
  function enemyAtkStat(en, S) { return (S.stat === 'you' ? en.st.you : en.st.chi) * (en.boss ? (curPhase(en).atkMul || 1) : 1); }
  function enemyHitPlayer(en, S, step, o = {}) {
    // なかま（CPU）にも あたる：形の 中に いれば 1回だけ
    if (ctx.allies && o.shape) for (const a of ctx.allies()) {
      const key = 'A' + a.id, sh = o.shape; if (o.set && o.set.has(key)) continue;
      if (sh.y0 != null && (a.y1 < sh.y0 || a.y0 > sh.y1)) continue;
      if (!inShape(sh, a.pos.x, a.pos.z, a.r)) continue;
      if (o.set) o.set.add(key);
      const pw = (step && step.power) || S.power || 0; if (!pw) continue;
      const r = ES.calcDamage(enemyAtkStat(en, S), pw, { mam: a.mam, weak: [], resist: [] }, { element: S.element, noCrit: true, mul: G.enemyDamageMul * (en.T.dmgMul || 1) });
      a.hit(r.dmg, (step && step.react) || S.react || 'light', en.pos, { zako: !en.boss, knock: S.knockP != null ? S.knockP * U : undefined });
    }
    if (o.set && o.set.has('P')) return false;
    if (!hitsPlayerCheck(o.shape)) return false;
    if (o.set) o.set.add('P');
    const power = (step && step.power) || S.power || 0, mods = ES.playerMods();
    const r = ES.calcDamage(enemyAtkStat(en, S), power, { mam: ctx.playerStats().mam, weak: [], resist: [] }, { element: S.element, noCrit: true, mul: G.enemyDamageMul * mods.def * (en.T.dmgMul || 1) });
    const react = (step && step.react) || S.react || 'light';
    const res = ctx.damagePlayer(r.dmg, react === 'none' ? 'light' : react, en.pos, { element: S.element, knock: S.knockP != null ? S.knockP * U : undefined, zako: !en.boss });
    if (res) hitFxOnPlayer(en, S);
    if (res && S.status && Math.random() < (S.status.chance ?? 1)) addStatus(P, S.status.type, S.status.time, S.status);
    if (res) { const hs = S.hitstop ?? (react === 'heavy' || react === 'knockback' ? G.hitstop.heavy : G.hitstop.light); en.stop = Math.min(G.hitstop.max, Math.max(en.stop, hs)); ctx.playerHitstop && ctx.playerHitstop(hs); }
    return !!res;
  }
  function hitsPlayerCheck(sh) { return sh && P.state !== 'Dead' && hitsPlayer(sh); }
  // 技を はじめる
  function beginSkill(en, id) {
    const S = SKD[id]; if (!S) return false;
    const pp = P.pos, f = Math.atan2(pp.x - en.pos.x, pp.z - en.pos.z);
    const at = { id, S, t: 0, set: new Set(), armor: !!S.armor || en.size !== 'small', tele: null, teles: [], fired: false, face0: f, cdOnCancel: .5 };
    en.attack = at; en.skill = id; setState(en, 'AttackWindup');
    const scale = en.boss ? en.M.s / U * .26 : 1;                   // ボスの技は データが 大きさこみ（ここでは 補正しない）
    const tel = (sh, time) => { const t = showTele(sh, time, { owner: en }); at.teles.push(t); return t; };
    if (S.kind === 'melee' && S.tele) at.tele = tel(mkShape(S.shape, en.pos, f), S.windup);
    if (S.kind === 'dash') { at.dir = f; at.tele = tel(mkShape({ type: 'rect', width: S.width, range: S.dist }, en.pos, f), S.windup); }
    if (S.kind === 'strike') { at.target = pp.clone(); at.tele = tel(mkShape({ type: 'circle', radius: S.radius }, at.target, 0), S.windup); }
    if (S.kind === 'wave') at.tele = tel(mkShape({ type: 'circle', radius: S.maxR }, en.pos, 0), S.windup);
    if (S.kind === 'jump') { at.target = pp.clone(); at.from = en.pos.clone(); at.tele = tel(mkShape({ type: 'circle', radius: S.radius }, at.target, 0), S.windup + S.air); }
    if (S.kind === 'breath') at.tele = tel(mkShape({ type: 'sector', range: S.range, angle: S.angle }, en.pos, f), S.windup);
    if (S.kind === 'multi') {                                         // 地点は 予告のときに 決める（追いつづけない）。安全地帯を のこす
      const n = Math.round(rnd(S.count[0], S.count[1])), pts = [pp.clone()];
      for (let k = 1; k < n; k++) { const a = Math.random() * 6.28, d = rnd(1.5, S.spread) * U; pts.push(V(pp.x + Math.sin(a) * d, 0, pp.z + Math.cos(a) * d)); }
      at.points = pts; at.tele = tel(mkShape({ type: 'multi', radius: S.radius, points: pts }, pp, 0), S.windup);
    }
    if (S.kind === 'combo') { at.step = 0; at.stepSet = S.steps.map(() => new Set()); }
    if (S.kind === 'heal') at.target = pickHealTarget(en, S);
    sfx(S.startSfx || (S.kind === 'proj' || S.kind === 'strike' || S.kind === 'heal' || S.kind === 'multi' ? 'cast' : 'warn'), en.pos, .5);
    if (en.boss && S.tele) sfx('warn', en.pos, .8);
    return true;
  }
  function pickHealTarget(en, S) {
    let best = null, bv = 1;
    for (const o of enemies) { if (o.hp <= 0 || o.state === 'Dead') continue; const d = o.pos.distance(en.pos), r = o.hp / o.hpMax; if (d <= S.search * U && r < S.below && r < bv) { bv = r; best = o; } }
    return best;
  }
  function fireProjectile(en, S) {
    const f = en.face, dir = fwdOf(f);
    const start = en.pos.clone().add(V(0, Math.min(1.0 * U, en.top * .55), 0)).add(dir.clone().mulScalar(en.r + .2));
    const el = S.element || 'none', col = (data.elements[el] || data.elements.none).color;
    const tex = { fire: 'flame', water: 'water', thunder: 'bolt', wind: 'swirl', ice: 'crystal', earth: 'rock', none: 'bubble' }[el] || 'bubble';
    const spr = fx(tex, start, { life: 99, s0: S.radius * U * 2.2, s1: S.radius * U * 2.2, a0: 1, a1: 1, add: el === 'thunder', spin: el === 'wind' ? 12 : 0, color: el === 'none' ? [1, 1, 1] : null });
    PROJ.push({ en, S, pos: start, dir, dist: 0, spr, tex, col, set: new Set(), trailT: 0 });
  }
  const PROJ = [];
  function projUpdate(dt) {
    for (let i = PROJ.length - 1; i >= 0; i--) {
      const p = PROJ[i], S = p.S, prev = p.pos.clone(), step = Math.min(S.speed * U * dt, S.range * U - p.dist);
      p.pos.add(p.dir.clone().mulScalar(step)); p.dist += step; p.spr.pos.copy(p.pos);
      p.trailT -= dt; if (p.trailT <= 0) { p.trailT = .04; fx(p.tex === 'flame' ? 'flame' : p.tex === 'bolt' ? 'spark' : 'glow', p.pos, { life: .2, s0: S.radius * U * 1.4, s1: .05, a0: .7, add: p.tex !== 'flame', color: p.col }); }
      // 速い 飛翔体も 取りこぼさない：前の位置から 今までの カプセルで しらべる
      const sh = { type: 'capsule', a: prev, b: p.pos, R: S.radius * U, y0: p.pos.y - 1.2, y1: p.pos.y + 1.2, o: prev };
      const hitP = hitsPlayerCheck(sh);
      const wall = ctx.blocked(prev, p.pos) || (() => { const q = p.pos.clone(), b = q.clone(); ctx.collide(q, .05); return Math.abs(q.x - b.x) + Math.abs(q.z - b.z) > .001; })();
      if (hitP) enemyHitPlayer(p.en, S, null, { shape: sh, set: p.set });
      if (hitP || wall || p.dist >= S.range * U - 1e-4) {
        PROJ.splice(i, 1); p.spr.t = p.spr.life;
        const at = wall && !hitP ? prev : p.pos;
        impactFx(S.element || 'none', at, S.blast || .5);
        if (S.blast > 0) { const bs = mkShape({ type: 'circle', radius: S.blast, yMin: 0, yMax: 2 }, V(at.x, 0, at.z), 0); bs.y0 = -1; bs.y1 = 3; enemyHitPlayer(p.en, S, null, { shape: bs, set: p.set }); }
      }
    }
  }
  function impactFx(el, at, r) {
    const R = Math.max(.4, r) * U;
    const C = (data.elements[el] || data.elements.none).color;
    if (el === 'fire') { fx('flame', at, { life: .4, s0: R * .8, s1: R * 1.9, a0: 1 }); fx('shock', V(at.x, .08, at.z), { life: .3, s0: .3, s1: R * 2, a0: .9, add: true, mode: 'flat', color: [1, .5, .15] }); burst(at, 12, 4, { color: [1, .55, .2] }); fx('dust', at, { life: .7, s0: R * .5, s1: R, a0: .5 }); sfx('impact', at, .6); }
    else if (el === 'water') { fx('water', at, { life: .35, s0: R * .5, s1: R * 1.6, a0: .9 }); fx('ring', V(at.x, .06, at.z), { life: .6, s0: .3, s1: R * 2, a0: .8, mode: 'flat', color: [.5, .8, 1] }); burst(at, 14, 4, { color: [.5, .8, 1] }); sfx('impact', at, .5); }
    else if (el === 'thunder') { for (let k = 0; k < 4; k++) fx('bolt', at.clone().add(V(rnd(-R, R) * .4, rnd(.3, 1.6), rnd(-R, R) * .4)), { life: .15, s0: .9, s1: .6, a0: 1, add: true }); fx('lines', V(at.x, .3, at.z), { life: .22, s0: R * 1.2, s1: R * 1.8, a0: .9, mode: 'flat' }); sfx('impact', at, .6); }
    else if (el === 'wind') { fx('swirl', at, { life: .4, s0: R * .6, s1: R * 1.6, a0: .9, spin: 10 }); burst(at, 8, 3, { color: [.8, 1, .8] }); sfx('wind', at, .4); }
    else if (el === 'ice') { fx('crystal', at, { life: .45, s0: R * .4, s1: R * 1.6, a0: 1, spin: 1 }); fx('ring', V(at.x, .05, at.z), { life: 1.2, s0: R, s1: R * 1.2, a0: .7, mode: 'flat', color: [.8, .95, 1] }); burst(at, 12, 4, { color: [.8, .95, 1] }); sfx('impact', at, .5); }
    else if (el === 'earth') { for (let k = 0; k < 6; k++) { const a = Math.random() * 6.28, d = Math.random() * R; fx('rock', V(at.x + Math.sin(a) * d, .2, at.z + Math.cos(a) * d), { life: .6, s0: .5, s1: .3, vel: V(0, rnd(3, 6), 0), grav: 14, a0: 1 }); } fx('crack', V(at.x, .05, at.z), { life: 1.5, s0: R * 1.4, s1: R * 1.5, a0: .9, a1: 0, mode: 'flat' }); fx('dust', at, { life: .8, s0: R, s1: R * 2, a0: .9 }); sfx('earth', at, .7); }
    else { fx('smokeP', at, { life: .6, s0: R * .6, s1: R * 1.6, a0: .9 }); burst(at, 8, 3, { color: [.75, .45, 1] }); sfx('status', at, .4); }
  }
  ES.impactFx = impactFx;
  // 技の毎フレーム
  function attackUpdate(en, dt) {
    const at = en.attack, S = at.S; at.t += dt;
    const face = () => en.face;
    // Startup：ターゲットへ むく（判定が出たら 固定）
    if (en.state === 'AttackWindup') {
      const lockDir = S.kind === 'dash' || S.kind === 'breath' || (S.kind === 'melee' && S.tele);
      if (!lockDir || at.t < S.windup * (S.lockAt ?? .4)) { const want = Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z); en.face += angTo(en.face, want) * Math.min(1, dt * (en.boss ? 2.5 : 8)); if (at.tele && S.kind !== 'strike' && S.kind !== 'multi' && S.kind !== 'jump' && S.kind !== 'wave') { at.tele.items.forEach(it => it.e.setEulerAngles(0, en.face * 57.3, 0)); at.tele.sh.face = en.face; at.tele.sh.o.copy(en.pos); } }
      if (S.kind === 'dash') at.dir = en.face;
      if (S.kind === 'combo') { combo(en, at, dt); return; }
      if (at.t >= (S.windup || 0)) {
        setState(en, 'AttackActive'); at.t2 = 0;
        if (S.kind === 'proj') { fireProjectile(en, S); sfx(S.sfx || 'cast', en.pos, .6); }
        if (S.kind === 'heal') doHeal(en, at, S);
        if (S.kind === 'melee') { meleeFx(en, S); sfx(S.sfx || 'swing', en.pos, .7); if (S.shake) ctx.shake(S.shake, .2, en.pos); }
        if (S.kind === 'dash') { sfx(S.sfx || 'dash', en.pos, .8); at.dashLeft = S.dist * U; }
        if (S.kind === 'strike') strikeFx(en, S, at.target);
        if (S.kind === 'multi') { at.points.forEach(p => impactFx(S.element || 'fire', p, S.radius)); sfx('bmulti', P.pos, .9); }
        if (S.kind === 'wave') { at.waveR = 0; sfx('bslam', en.pos, 1); ctx.shake(S.shake || .2, .25, en.pos); fx('dust', en.pos.clone().add(V(0, .3, 0)), { life: .8, s0: 2, s1: 6, a0: .9 }); }
        if (S.kind === 'breath') { at.bt = 0; at.bn = 0; sfx('breath', en.pos, .9); }
        if (S.kind === 'jump') { at.air = 0; }
        if (S.kind === 'guard') { setState(en, 'Guard'); en.guardT = S.time; en.attack = null; startCd(en, 'guard'); }
      }
      return;
    }
    if (en.state === 'AttackActive') {
      at.t2 += dt;
      if (S.kind === 'melee') {
        const sh = mkShape(S.shape, en.pos, en.face); at.lastShape = sh;
        if (at.t2 <= (S.active || .12) + dt) { if (at.t2 - dt <= (S.active || .12)) enemyHitPlayer(en, S, null, { shape: sh, set: at.set }); }
        if (S.advance && at.t2 < .12) moveEnemy(en, fwdOf(en.face).mulScalar(S.advance * U * dt / .12), true);
        if (at.t2 >= (S.active || .12)) endActive(en, at);
      } else if (S.kind === 'dash') {
        const sp = S.speed * U * dt, d = Math.min(sp, at.dashLeft); at.dashLeft -= d;
        const before = en.pos.clone(); moveEnemy(en, fwdOf(at.dir).mulScalar(d), true);
        const moved = before.distance(en.pos);
        const sh = { type: 'capsule', a: before, b: en.pos.clone(), R: S.width * U / 2, y0: -1, y1: 3, o: before }; at.lastShape = sh;
        enemyHitPlayer(en, S, null, { shape: sh, set: at.set });
        if (Math.random() < .7) fx('dust', en.pos.clone().add(fwdOf(at.dir).mulScalar(-en.r)).add(V(0, .2, 0)), { life: .5, s0: .4 * en.M.s / U, s1: 1 * en.M.s / U, a0: .8 });
        if (Math.random() < .4) fx('speed', en.pos.clone().add(V(0, en.top * .5, 0)), { life: .18, s0: 1.2 * en.M.s / U, s1: 1.6, a0: .9, mode: 'yaw', yaw: at.dir + Math.PI / 2 });
        if (at.dashLeft <= 1e-3 || moved < d * .3) { fx('dust', en.pos.clone().add(V(0, .2, 0)), { life: .6, s0: .8, s1: 1.8 * en.M.s / U, a0: .8 }); if (en.boss) ctx.shake(S.shake || .15, .2, en.pos); endActive(en, at); }
      } else if (S.kind === 'strike') {
        const sh = mkShape({ type: 'circle', radius: S.radius, yMin: 0, yMax: 2 }, at.target, 0); sh.y0 = -1; sh.y1 = 3; at.lastShape = sh;
        enemyHitPlayer(en, S, null, { shape: sh, set: at.set });
        if (at.t2 >= (S.active || .12)) endActive(en, at);
      } else if (S.kind === 'multi') {
        const sh = mkShape({ type: 'multi', radius: S.radius, points: at.points }, at.points[0], 0); sh.y0 = -1; sh.y1 = 3; at.lastShape = sh;
        enemyHitPlayer(en, S, null, { shape: sh, set: at.set });
        if (at.t2 >= (S.active || .2)) endActive(en, at);
      } else if (S.kind === 'wave') {                                // 外へ 広がる 衝撃波：判定も 輪といっしょに うごく（通りすぎた所には のこさない）
        at.waveR = Math.min(S.maxR * U, at.waveR + S.speed * U * dt);
        const sh = { type: 'wave', o: en.pos.clone(), R: at.waveR, W: S.width * U, y0: -1, y1: 2.5 }; at.lastShape = sh;
        if (!at.ring || !at.ring.on) at.ring = fx('ring', V(en.pos.x, .08, en.pos.z), { life: 99, s0: .1, s1: .1, a0: 1, a1: 1, mode: 'flat', color: [1, .7, .3] });
        at.ring.s0 = at.ring.s1 = at.waveR * 1.08;
        if (Math.random() < .8) { const a = Math.random() * 6.28; fx('dust', V(en.pos.x + Math.sin(a) * at.waveR, .3, en.pos.z + Math.cos(a) * at.waveR), { life: .5, s0: .8, s1: 1.6, a0: .8 }); }
        enemyHitPlayer(en, S, null, { shape: sh, set: at.set });
        if (at.waveR >= S.maxR * U - 1e-3) { at.ring.t = at.ring.life; endActive(en, at); }
      } else if (S.kind === 'breath') {                              // 前へ 扇形の 息（0.5 秒ごとに 判定・最大 3 回）
        at.bt += dt;
        const sh = mkShape({ type: 'sector', range: S.range, angle: S.angle, yMin: 0, yMax: 3 }, en.pos, en.face); at.lastShape = sh;
        const mouth = en.pos.clone().add(V(0, en.top * .62, 0)).add(fwdOf(en.face).mulScalar(en.r * .8));
        for (let k = 0; k < 3; k++) { const a = en.face + rnd(-1, 1) * deg(S.angle) / 2, sp = rnd(.6, 1) * S.range * U / .6; fx('flame', mouth, { life: .6, s0: .6, s1: 2.4, a0: 1, vel: V(Math.sin(a) * sp, -mouth.y / .6 * .7, Math.cos(a) * sp) }); }
        if (at.bn < S.hits && at.bt >= at.bn * S.interval) { at.bn++; at.set = new Set(); enemyHitPlayer(en, S, null, { shape: sh, set: at.set }); }
        if (at.bt >= S.time) endActive(en, at);
      } else if (S.kind === 'jump') {                                // ジャンププレス：空中で 影を ついて 着地点へ
        at.air += dt; const k = clamp(at.air / S.air, 0, 1);
        en.pos.x = lerp(at.from.x, at.target.x, k); en.pos.z = lerp(at.from.z, at.target.z, k); en.jumpY = Math.sin(k * Math.PI) * 6 * U;
        if (!at.shadow) at.shadow = fx('glow', V(at.target.x, .05, at.target.z), { life: 99, s0: 1, s1: 1, a0: .6, a1: .6, mode: 'flat', color: [0, 0, 0] });
        at.shadow.pos = V(en.pos.x, .06, en.pos.z); at.shadow.s0 = at.shadow.s1 = S.radius * U * (.4 + .6 * k);
        if (k >= 1) {
          en.jumpY = 0; at.shadow.t = at.shadow.life;
          const sh = mkShape({ type: 'circle', radius: S.radius, yMin: 0, yMax: 3 }, en.pos, 0); sh.y0 = -1; sh.y1 = 4; at.lastShape = sh;
          enemyHitPlayer(en, S, null, { shape: sh, set: at.set });
          sfx('bland', en.pos, 1); ctx.shake(S.shake || .3, .3, en.pos);
          fx('dust', en.pos.clone().add(V(0, .4, 0)), { life: 1, s0: S.radius * U * .6, s1: S.radius * U * 2.2, a0: 1 }); fx('shock', V(en.pos.x, .1, en.pos.z), { life: .45, s0: 1, s1: S.radius * U * 2.4, a0: 1, add: true, mode: 'flat', color: [1, .7, .35] });
          fx('crack', V(en.pos.x, .05, en.pos.z), { life: 2, s0: S.radius * U * 1.6, s1: S.radius * U * 1.7, a0: .9, mode: 'flat' });
          endActive(en, at);
        }
      } else if (S.kind === 'heal' || S.kind === 'proj') { if (at.t2 >= .05) endActive(en, at); }
      else endActive(en, at);
      return;
    }
    if (en.state === 'AttackRecovery') {
      if (at.t >= (at.recEnd || 0)) { en.attack = null; en.skill = null; setState(en, en.boss ? 'Chase' : 'Chase'); if (en.boss) en.boss.rest = curPhase(en).rest || 1; else { en.token = false; en.tokenWait = en.bag ? rnd(en.T.bag.afterAttack[0], en.T.bag.afterAttack[1]) : rnd(G.attackStagger[0], G.attackStagger[1]) + .6; if (en.bag) en.token = true; } }
    }
  }
  function endActive(en, at) {
    const S = at.S; killTele(at.tele); setState(en, 'AttackRecovery'); at.recEnd = at.t + (S.recovery || .4);
    startCd(en, at.id); at.cdOnCancel = null;          // クールタイムは 判定が おわってから
  }
  function combo(en, at, dt) {                          // 連続こうげき：段ごとに 判定と 予告。各段の 前で 小さく 向きを なおす
    const S = at.S, st = S.steps[at.step];
    if (!st) { if (at.t >= S.total) { en.attack = null; en.skill = null; startCd(en, at.id); setState(en, 'Chase'); if (en.boss) en.boss.rest = curPhase(en).rest || 1; else { en.token = false; en.tokenWait = rnd(.4, 1); } } return; }
    if (st.tele && !at.stepTele) at.stepTele = showTele(mkShape(st.shape, en.pos, en.face, 1), st.at - (at.step ? S.steps[at.step - 1].at : 0), { owner: en }), at.teles.push(at.stepTele);
    if (at.t < st.at - .12) { const want = Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z); en.face += angTo(en.face, want) * Math.min(1, dt * (en.boss ? 2 : 5)); if (at.stepTele) { at.stepTele.items.forEach(it => { it.e.setEulerAngles(0, en.face * 57.3, 0); it.e.setPosition(en.pos.x, it.e.getPosition().y, en.pos.z); }); at.stepTele.sh.face = en.face; at.stepTele.sh.o.copy(en.pos); } }
    en.swing = { arm: st.arm, k: clamp((at.t - (st.at - .25)) / .35, 0, 1) };
    if (at.t >= st.at - .05 && !at['adv' + at.step] && st.advance) { at['adv' + at.step] = 1; moveEnemy(en, fwdOf(en.face).mulScalar(st.advance * U), true); }
    if (at.t >= st.at) {
      const sh = mkShape(st.shape, en.pos, en.face, 1); at.lastShape = sh;
      if (!at['fx' + at.step]) { at['fx' + at.step] = 1; meleeFx(en, { ...S, shape: st.shape, power: st.power }, st.big); sfx(st.big ? (en.boss ? 'bslam' : 'heavy') : 'swing', en.pos, .8); if (en.boss && st.big) ctx.shake(.2, .2, en.pos); }
      enemyHitPlayer(en, S, st, { shape: sh, set: at.stepSet[at.step] });
      if (at.t >= st.at + st.dur) { killTele(at.stepTele); at.stepTele = null; at.step++; }
    }
  }
  function meleeFx(en, S, big) {
    if (S.fx === 'bagSlap' || S.fx === 'bagBurst') return bagMeleeFx(en, S);
    const R = (S.shape.range || 1.5) * U, f = en.face, p = en.pos.clone().add(fwdOf(f).mulScalar(R * .45)).add(V(0, Math.min(en.top * .5, 1.2 * U * (en.boss ? 2 : .6)), 0));
    if (S.shape.type === 'circle' || S.shape.type === 'donut' || S.shape.type === 'cross') {
      fx('ring', V(en.pos.x, .07, en.pos.z), { life: .35, s0: R * .4, s1: R * 2, a0: 1, mode: 'flat', color: [1, .9, .5] });
      fx('dust', en.pos.clone().add(V(0, .3, 0)), { life: .6, s0: R * .4, s1: R * 1.2, a0: .9 });
      if (S.shape.type === 'donut') fx('shock', V(en.pos.x, .1, en.pos.z), { life: .4, s0: (S.shape.inner || 2) * U * 2, s1: R * 2.2, a0: 1, add: true, mode: 'flat', color: [1, .5, .3] });
      if (S.shape.type === 'cross') for (const a of [0, Math.PI / 2, Math.PI, Math.PI * 1.5]) for (let k = 1; k <= 4; k++) { const d = k / 4 * R; fx('flame', V(en.pos.x + Math.sin(f + a) * d, .4, en.pos.z + Math.cos(f + a) * d), { life: .45, s0: .8, s1: 2.2, a0: 1 }); }
      else fx('arc', en.pos.clone().add(V(0, .8, 0)), { life: .3, s0: R * 1.2, s1: R * 1.9, a0: .9, mode: 'flat', spin: 14, color: [1, .95, .6] });
      return;
    }
    if (S.fx === 'claw') { fx('claw', p, { life: .2, s0: R * .7, s1: R * .9, a0: 1, mode: 'yaw', yaw: f + Math.PI / 2, tilt: -10 }); return; }
    fx('arc', p, { life: .16, s0: R * .7, s1: R * 1.0, a0: .95, mode: 'yaw', yaw: f + (Math.random() < .5 ? .2 : -.2), tilt: -15, color: big || S.fx === 'heavy' || en.boss ? [1, .75, .35] : [1, 1, .85] });
    if (big || S.fx === 'heavy' || en.boss) { fx('shock', p, { life: .3, s0: .4, s1: R * 1.2, a0: 1, add: true, color: [1, .6, .25] }); fx('dust', en.pos.clone().add(fwdOf(f).mulScalar(R * .7)).add(V(0, .2, 0)), { life: .6, s0: R * .3, s1: R * .9, a0: .9 }); }
  }
  function strikeFx(en, S, at) {
    impactFx(S.element || 'none', at, S.radius);
    if (S.status) { const c = STATUS[S.status.type]; fx('ring', V(at.x, .07, at.z), { life: .6, s0: .3, s1: S.radius * U * 2, a0: .9, mode: 'flat', color: [.7, .5, 1] }); }
  }
  function doHeal(en, at, S) {
    const t = at.target && at.target.hp > 0 && at.target.state !== 'Dead' ? at.target : null;
    if (!t || t.pos.distance(en.pos) > S.range * U * 1.3) return;
    const amt = Math.round(t.hpMax * S.amount); t.hp = Math.min(t.hpMax, t.hp + amt); t.hpShowT = 3;
    fx('healRing', V(t.pos.x, .06, t.pos.z), { life: 1, s0: .5, s1: t.r * 3 + .8, a0: 1, mode: 'flat', spin: 1 });
    for (let k = 0; k < 8; k++) fx('heal', t.pos.clone().add(V(rnd(-.5, .5), rnd(.2, .8), rnd(-.5, .5))), { life: .9, s0: .3, s1: .1, vel: V(0, 1.6, 0), a0: 1, add: true });
    ctx.popNum('+' + amt, t.pos.clone().add(V(0, t.top + .4, 0)), 'heal'); sfx('heal', t.pos, .7);
  }

  // =====================================================================
  //  移動（マップ・ほかの敵・プレイヤーに めりこまない）
  // =====================================================================
  function moveEnemy(en, v, attack = false) {
    const n = Math.max(1, Math.ceil(v.length() / .15));
    for (let i = 0; i < n; i++) {
      en.pos.x += v.x / n; en.pos.z += v.z / n; ctx.collide(en.pos, en.r);
      const dx = en.pos.x - P.pos.x, dz = en.pos.z - P.pos.z, d = Math.hypot(dx, dz), m = en.r + ctx.playerR;
      if (d < m && d > 1e-4) { en.pos.x = P.pos.x + dx / d * m; en.pos.z = P.pos.z + dz / d * m; }
    }
  }
  function separate(dt) {                     // 敵どうしが 重ならない（間隔）
    const sp = G.groupSpacing * U * .5;
    for (let i = 0; i < enemies.length; i++) for (let j = i + 1; j < enemies.length; j++) {
      const a = enemies[i], b = enemies[j]; if (a.state === 'Dead' || b.state === 'Dead') continue;
      const dx = b.pos.x - a.pos.x, dz = b.pos.z - a.pos.z, d = Math.hypot(dx, dz), m = a.r + b.r + (a.boss || b.boss ? 0 : sp * .4);
      if (d < m && d > 1e-4) { const push = (m - d) / 2, ux = dx / d, uz = dz / d, wa = a.boss ? 0 : b.boss ? 1 : .5, wb = 1 - wa; a.pos.x -= ux * push * wa * 2; a.pos.z -= uz * push * wa * 2; b.pos.x += ux * push * wb * 2; b.pos.z += uz * push * wb * 2; ctx.collide(a.pos, a.r); ctx.collide(b.pos, b.r); }
    }
  }
  function walkTo(en, target, speed, dt) {
    en.pathT -= dt;
    const direct = lineFree(en.pos, target) && !ctx.blocked(en.pos, target);
    if (direct) en.path = [target.clone()];
    else if (!en.path || en.pathT <= 0 || (en.pathGoal && en.pathGoal.distance(target) > 1.0)) { en.path = findPath(en.pos, target) || null; en.pathGoal = target.clone(); en.pathT = en.T.repath || rnd(G.chase.repath[0], G.chase.repath[1]); }
    if (!en.path || !en.path.length) return false;
    let wp = en.path[0]; while (en.path.length > 1 && Math.hypot(wp.x - en.pos.x, wp.z - en.pos.z) < .35) { en.path.shift(); wp = en.path[0]; }
    const dx = wp.x - en.pos.x, dz = wp.z - en.pos.z, d = Math.hypot(dx, dz); if (d < .05) return false;
    const want = Math.atan2(dx, dz), tr = deg(en.T.turn || G.chase.turn) * dt;
    en.face += clamp(angTo(en.face, want), -tr, tr);
    const s = Math.min(d, speed * dt) * Math.max(.25, Math.cos(angTo(en.face, want)));
    const before = en.pos.clone(); moveEnemy(en, fwdOf(en.face).mulScalar(s));
    en.moving = before.distance(en.pos) / Math.max(dt, 1e-4);
    return true;
  }
  ES.debugPaths = () => enemies.filter(e => e.path).map(e => [e.pos, ...e.path]);

  // =====================================================================
  //  AI：見つける・追う・持ち場（攻撃の順番）・技をえらぶ
  // =====================================================================
  function canSee(en) {
    const d = en.pos.distance(P.pos); if (P.state === 'Dead') return false;
    if (d <= G.detect.near * U) return !ctx.blocked(en.pos, P.pos);
    if (d > G.detect.range * U * (en.boss ? 3 : 1)) return false;
    const a = Math.abs(angTo(en.face, Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z)));
    if (a > deg(G.detect.angle) / 2) return false;
    return !ctx.blocked(en.pos, P.pos);
  }
  function chooseSkill(en, list) {
    if (ES.passive) return null;                                        // デバッグ：敵の攻撃を とめる
    const d = en.pos.distance(P.pos) - en.r, a = Math.abs(angTo(en.face, Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z))), los = !ctx.blocked(en.pos, P.pos);
    const opts = [];
    for (const id of list) {
      const S = SKD[id]; if (!S || (en.cds[id] || 0) > 0) continue;
      const ai = S.ai || {}; if (ai.weight === 0) continue;
      if (S.kind === 'heal') { if (pickHealTarget(en, S)) opts.push([id, 8]); continue; }
      const min = (ai.min ?? 0) * U, max = (ai.max ?? 2) * U * (en.boss ? 1 : 1);
      if (d < min || d > max) continue;
      if (ai.los && !los) continue;
      let w = ai.weight || 1; if (id === en.lastSkill) w *= .35;          // 同じ強い技を つづけて つかわない
      if (S.kind === 'melee' && a > 1.2) w *= .5;
      opts.push([id, w]);
    }
    if (!opts.length) return null;
    let x = Math.random() * opts.reduce((s, o) => s + o[1], 0);
    for (const [id, w] of opts) { x -= w; if (x <= 0) return id; }
    return opts[opts.length - 1][0];
  }
  function tokens() { return enemies.filter(e => e.token && e.state !== 'Dead' && !e.boss).length; }
  function slotPos(en) {                   // プレイヤーの まわりの 持ち場（8 か所。いちばん近い あいているところ）
    const melee = en.ai === 'melee', R = melee ? (en.r + ctx.playerR + (en.token ? .25 * U : 1.6 * U)) : lerp((en.T.keep || [3, 5])[0], (en.T.keep || [3, 5])[1], .5) * U;
    if (en.slot == null || Math.random() < .01) {
      const used = new Set(enemies.filter(e => e !== en && e.slot != null && e.ai === en.ai).map(e => e.slot));
      let best = 0, bd = 1e9; for (let k = 0; k < 8; k++) { if (used.has(k)) continue; const a = k / 8 * Math.PI * 2, p = V(P.pos.x + Math.sin(a) * R, 0, P.pos.z + Math.cos(a) * R), d = p.distance(en.pos); if (d < bd) { bd = d; best = k; } }
      en.slot = best;
    }
    const a = en.slot / 8 * Math.PI * 2; return V(P.pos.x + Math.sin(a) * R, 0, P.pos.z + Math.cos(a) * R);
  }
  function aiUpdate(en, dt) {
    const T = en.T, sp = T.speed * U * ES.enemySpeedMul(en);
    const dP = en.pos.distance(P.pos), leash = G.chase.leash * U;
    const seen = canSee(en);
    switch (en.state) {
      case 'Idle': case 'Patrol': {
        if (en.ai === 'none') return;
        if (seen) { setState(en, 'Alert'); en.alertT = rnd(G.detect.react[0], G.detect.react[1]); en.seen = true; markAlert(en); return; }
        if (en.state === 'Idle') { en.patrolWait -= dt; if (en.patrolWait <= 0) { en.patrolTo = patrolPoint(en); setState(en, 'Patrol'); } en.moving = 0; }
        else { const ok = en.patrolTo && walkTo(en, en.patrolTo, sp * rnd(G.patrol.speedMul[0], G.patrol.speedMul[1]), dt); if (!ok || en.pos.distance(en.patrolTo) < .4) { setState(en, 'Idle'); en.patrolWait = rnd(G.patrol.wait[0], G.patrol.wait[1]); en.moving = 0; } }
        en.look = Math.sin(ES.time * .7 + en.phase) * .4;
        return;
      }
      case 'Alert': {
        const want = Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z); en.face += angTo(en.face, want) * Math.min(1, dt * 10);
        en.alertT -= dt; if (en.alertT <= 0) { setState(en, 'Chase'); en.lastSeen = P.pos.clone(); } return;
      }
      case 'Return': {
        if (seen && en.home.distance(P.pos) < leash) { setState(en, 'Chase'); return; }
        const ok = walkTo(en, en.home, sp * .8, dt);
        if (!ok || en.pos.distance(en.home) < .6) { setState(en, 'Idle'); en.seen = false; en.patrolWait = 1; if (G.returnHeal && !en.boss) en.hp = en.hpMax; en.hpShowT = 0; }
        return;
      }
      case 'Chase': case 'Positioning': {
        if (P.state === 'Dead') { setState(en, 'Return'); return; }
        if (seen) { en.lastSeen = P.pos.clone(); en.lostT = 0; } else en.lostT += dt;
        if (en.home.distance(en.pos) > leash || en.lostT > G.chase.lose) { en.token = false; en.slot = null; setState(en, 'Return'); en.path = null; return; }
        // 回復役：味方の HP を見る
        if (en.ai === 'healer') { const id = chooseSkill(en, ['heal']); if (id) { faceTo(en, (pickHealTarget(en, SKD.heal) || en).pos, dt); if ((pickHealTarget(en, SKD.heal) || en).pos.distance(en.pos) < SKD.heal.range * U) { beginSkill(en, id); return; } } }
        // 技
        if (seen) {
          const melee = en.ai === 'melee';
          if (melee && !en.token) { en.tokenWait -= dt; if (en.tokenWait <= 0 && tokens() < G.maxMelee && dP < 4 * U) { en.token = true; } }
          if (!melee || en.token) { const id = chooseSkill(en, T.skills); if (id) { en.lastSkill = id; beginSkill(en, id); return; } }
        }
        // 位置どり：近接は 持ち場へ、遠距離は 3〜5m を たもつ（近づかれたら はなれる）
        const target = seen || en.lastSeen ? (seen ? slotPos(en) : en.lastSeen) : en.home;
        if (en.ai !== 'melee' && seen && dP < (T.keep || [3, 5])[0] * U) {
          const away = V(en.pos.x - P.pos.x, 0, en.pos.z - P.pos.z).normalize(), side = V(-away.z, 0, away.x).mulScalar(Math.sin(ES.time + en.phase) > 0 ? 1 : -1);
          const v = away.add(side.mulScalar(.6)).normalize(); en.face += angTo(en.face, Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z)) * Math.min(1, dt * 6);
          moveEnemy(en, v.mulScalar(sp * .8 * dt)); en.moving = sp * .8; return;
        }
        const close = target.distance(en.pos) < .35;
        if (!close) walkTo(en, target, sp, dt); else { en.moving = 0; faceTo(en, P.pos, dt); }
        return;
      }
      case 'Guard': { en.guardT -= dt; faceTo(en, P.pos, dt); if (en.guardT <= 0) setState(en, 'Chase'); return; }
    }
  }
  function faceTo(en, p, dt) { const want = Math.atan2(p.x - en.pos.x, p.z - en.pos.z), tr = deg(en.T.turn || G.chase.turn) * dt; en.face += clamp(angTo(en.face, want), -tr, tr); }
  function patrolPoint(en) {
    for (let k = 0; k < 12; k++) { const a = Math.random() * 6.28, d = rnd(.4, 1) * G.patrol.radius * U, p = V(en.home.x + Math.sin(a) * d, 0, en.home.z + Math.cos(a) * d); const [i, j] = cellOf(p); if (walkable(i, j) && lineFree(en.home, p)) return p; }
    return en.home.clone();
  }
  function markAlert(en) {
    const p = () => en.pos.clone().add(V(0, en.top + .6, 0));
    fx('mark', p(), { life: .8, s0: .4, s1: .8, a0: 1, a1: 0, follow: p });
    sfx('spot', en.pos, .5); if (Math.random() < .5) sfx('cry', en.pos, .4);
  }
  // 敵の 回避（プレイヤーの ボタンは 見ない：自分が 攻撃を うけた直後や 近づかれたときに たまに）
  function maybeEvade(en) {
    const id = en.T.evade, def = en.T.defend;
    if (def && (en.cds[def] || 0) <= 0 && en.state === 'Chase' && Math.random() < .35) { beginSkill(en, def); return true; }
    if (!id || (en.cds[id] || 0) > 0 || Math.random() > .3) return false;
    const S = SKD[id]; setState(en, 'Dodge'); en.dodge = { t: 0, S, dir: Math.atan2(en.pos.x - P.pos.x, en.pos.z - P.pos.z) + rnd(-.8, .8) }; startCd(en, id);
    fx('dust', en.pos.clone().add(V(0, .2, 0)), { life: .4, s0: .4, s1: 1, a0: .8 }); sfx('swing', en.pos, .4); return true;
  }

  // =====================================================================
  //  ボス：登場・フェーズ・怒り・休み（技と技の あいだ）・ダウン・撃破
  // =====================================================================
  ES.bossArena = null;
  function bossUpdate(en, dt) {
    if (en.sen) return senseiUpdate(en, dt);
    const B = en.boss, T = en.T;
    B.downImmune = Math.max(0, B.downImmune - dt);
    if (!B.active) return;
    if (en.state === 'Down') { en.downT -= dt; if (en.downT <= 0) { setState(en, 'GetUp'); en.getupT = T.down.getup; } return; }
    if (en.state === 'GetUp') { en.getupT -= dt; if (en.getupT <= 0) { setState(en, 'Chase'); B.downImmune = T.down.immune; } return; }
    if (en.state === 'Roar') { en.roarT -= dt; if (en.roarT <= 0) setState(en, 'Chase'); return; }
    // フェーズ
    const r = en.hp / en.hpMax; let ph = 0; T.phases.forEach((p, i) => { if (r <= p.hp + 1e-6) ph = i; });
    if (ph > B.phase) {
      B.phase = ph; emit('boss', en, 'phase', ph);
      if (T.phases[ph].rage && !B.rage) { B.rage = true; startRage(en); return; }
    }
    if (en.attack) { attackUpdate(en, dt); return; }
    // 休み → 技
    B.rest -= dt;
    const sp = T.speed * U * (curPhase(en).speedMul || 1);
    let list = curPhase(en).skills.slice(); if (B.hornBroken && T.hornBroken) list = list.filter(s => !T.hornBroken.skillsRemove.includes(s));
    if (B.rest <= 0) { const id = chooseSkill(en, list); if (id) { en.lastSkill = id; beginSkill(en, id); return; } }
    // 技に あう 距離を たもつ（ずっと くっつかない）
    const d = en.pos.distance(P.pos), want = Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z), tr = deg(T.turn) * dt;
    en.face += clamp(angTo(en.face, want), -tr, tr);
    if (d > 4.5 * U) { const before = en.pos.clone(); moveEnemy(en, fwdOf(en.face).mulScalar(sp * dt)); en.moving = before.distance(en.pos) / dt; footstep(en, dt); }
    else if (d < 2.2 * U) { const before = en.pos.clone(); moveEnemy(en, fwdOf(en.face).mulScalar(-sp * .5 * dt)); en.moving = before.distance(en.pos) / dt; footstep(en, dt); }
    else en.moving = 0;
    if (ES.bossArena) { const [a, b] = ES.bossArena; en.pos.x = clamp(en.pos.x, a[0] + en.r, b[0] - en.r); en.pos.z = clamp(en.pos.z, a[1] + en.r, b[1] - en.r); }
  }
  function footstep(en, dt) {
    en.stepAcc = (en.stepAcc || 0) + dt * (en.moving / U) * .6;
    if (en.stepAcc > 1) { en.stepAcc = 0; sfx('foot', en.pos, 1); ctx.shake(.06, .12, en.pos); const side = (en.stepSide = -(en.stepSide || 1)); fx('dust', en.pos.clone().add(V(Math.cos(en.face) * side * en.r * .5, .2, -Math.sin(en.face) * side * en.r * .5)), { life: .6, s0: 1, s1: 2.6, a0: .8 }); }
  }
  function startRage(en) {
    cancelAttack(en); setState(en, 'Roar'); en.roarT = 2.2;
    sfx('rage', en.pos, 1); ctx.shake(.35, .6, en.pos); ctx.screenFlash(.25);
    fx('shock', V(en.pos.x, .1, en.pos.z), { life: .7, s0: 1, s1: 14 * U, a0: .8, add: true, mode: 'flat', color: [1, .3, .4] });
    en.M.mats.forEach(m => { if (m.diffuse.r < .5 && m.diffuse.b > .3) { m.emissive = new Color(.35, 0, .05); m.update(); } });   // 赤い いかりの色
    en.M.baseEmi = en.M.mats.map(m => m.emissive.clone());
    en.rageAura = true; ctx.toast(`${en.T.name} が いかった！`); emit('boss', en, 'rage');
  }
  ES.startBoss = (en) => {                 // 登場：カメラを ボスへ → 咆哮・砂ぼこり → 名前 → BGM → HP バー（とばせる）
    const B = en.boss; if (B.active || B.intro > 0) return;
    B.intro = 3.0; setState(en, 'Roar'); en.roarT = 3.0;
    emit('boss', en, 'intro'); ES.setBgm('boss');
    setTimeout(() => { sfx('roar', en.pos, 1); ctx.shake(.3, .5, en.pos); fx('dust', en.pos.clone().add(V(0, .5, 0)), { life: 1.2, s0: 3, s1: 12, a0: .9 }); fx('shock', V(en.pos.x, .1, en.pos.z), { life: .6, s0: 1, s1: 12 * U, a0: .8, add: true, mode: 'flat', color: [1, .6, .4] }); }, 500);
  };
  ES.skipIntro = () => { const en = ES.boss; if (en && en.boss.intro > 0) en.boss.intro = .01; };
  function bossDefeat(en) {
    const B = en.boss; B.dead = true; B.active = false; en.deathT = 0;
    PROJ.length = 0; clearShots(); TELE.forEach(killTele);                              // のこった 予告と 飛翔体を かたづける
    for (const o of enemies) if (o !== en && o.attack) cancelAttack(o);
    if (en.sen) { clearShots(); cancelSensei(en); for (const o of enemies) if (o.T.clone && o.state !== 'Dead') { o.hp = 0; kill(o); } clearStatus(P, 'mirror'); sfx('senseiDefeat', en.pos, 1); }
    else sfx('roar', en.pos, .8);
    ctx.shake(.4, .8, en.pos); emit('boss', en, 'defeat');
    setTimeout(() => { sfx('victory', null, 1); ES.setBgm('victory', 'explore'); }, 2800);
  }

  // =====================================================================
  //  鬼玉（とびちって はねる → 近づくと すいよせられる）・アイテム
  // =====================================================================
  const ORBS = [], ITEMS = [];
  function dropOrbs(en) {
    const [a, b] = en.T.orbs || [0, 0]; if (!b) return;
    const total = Math.round(rnd(a, b)), per = G.orb.valuePerBall, n = Math.max(1, Math.min(en.boss ? 24 : 6, Math.ceil(total / per)));
    let left = total;
    for (let k = 0; k < n; k++) {
      const v = k === n - 1 ? left : Math.round(total / n); left -= v;
      const ang = Math.random() * 6.28, sp = rnd(1.5, 3.5) * U * (en.boss ? 1.6 : 1);
      const o = { v, pos: en.pos.clone().add(V(0, en.top * .5, 0)), vel: V(Math.sin(ang) * sp, rnd(3, 5) * U * .6, Math.cos(ang) * sp), t: 0, ground: false, ph: Math.random() * 6 };
      o.spr = fx('orb', o.pos, { life: 1e9, s0: (.35 + Math.min(.5, v / 60)) * U * .5, s1: (.35 + Math.min(.5, v / 60)) * U * .5, a0: 1, a1: 1, add: true });
      o.core = fx('glow', o.pos, { life: 1e9, s0: .25, s1: .25, a0: 1, a1: 1, add: true, color: [1, .95, .8] });
      ORBS.push(o);
    }
  }
  function dropItems(en) {
    for (const d of en.T.drops || []) {
      if (Math.random() > d.p) continue;
      const I = data.items[d.item]; if (!I) continue;
      if (en.boss) { ES.items[d.item] = (ES.items[d.item] || 0) + 1; emit('item', d.item, I); ctx.popNum(I.name + ' ゲット！', en.pos.clone().add(V(rnd(-2, 2), en.top * .5 + rnd(0, 2), 0)), 'info'); continue; }   // ボスの 素材は その場で
      const it = { key: d.item, I, pos: en.pos.clone().add(V(rnd(-.5, .5), .5, rnd(-.5, .5))), t: 0, e: new Entity() };
      it.e.addComponent('render', { type: I.rare ? 'cone' : 'box', material: mat(I.rare ? '#ffd34a' : '#f4f2ea', { emi: I.rare ? '#806010' : '#404040' }) }); it.e.setLocalScale(.35, .35, .35); app.root.addChild(it.e);
      it.glow = fx('glow', it.pos, { life: 1e9, s0: .9, s1: .9, a0: .7, a1: .7, add: true, color: I.rare ? [1, .85, .3] : [1, 1, 1] });
      ITEMS.push(it);
    }
  }
  function pickupUpdate(dt) {
    const pc = P.pos.clone().add(V(0, .6 * U * .5, 0));
    for (let i = ORBS.length - 1; i >= 0; i--) {
      const o = ORBS[i]; o.t += dt;
      const d = o.pos.distance(pc);
      if (o.t > .6 && d < G.orb.pullStart * U && (G.orb.throughWalls || !ctx.blocked(o.pos, P.pos))) {
        const sp = lerp(G.orb.pullMax, G.orb.pullSpeed, clamp(d / (G.orb.pullStart * U), 0, 1)) * U;
        o.pos.add(pc.clone().sub(o.pos).normalize().mulScalar(Math.min(d, sp * dt))); o.ground = false;
        if (o.pos.distance(pc) < .3) { ORBS.splice(i, 1); o.spr.t = o.spr.life; o.core.t = o.core.life; ES.orbs += o.v; ES.orbTotal += o.v; sfx('orb', null, .5); fx('glow', pc, { life: .2, s0: .4, s1: 1.2, a0: .9, add: true, color: [1, .7, .3] }); emit('orb', o.v); continue; }
      } else if (!o.ground) {
        o.vel.y -= 14 * U * .55 * dt; o.pos.add(o.vel.clone().mulScalar(dt)); ctx.collide(o.pos, .1);
        if (o.pos.y < .25) { o.pos.y = .25; if (Math.abs(o.vel.y) > 1.2) { o.vel.y = -o.vel.y * .45; o.vel.x *= .6; o.vel.z *= .6; } else { o.ground = true; o.base = o.pos.y; } }
      } else o.pos.y = .3 + Math.sin(o.t * 3 + o.ph) * .08;
      o.spr.pos.copy(o.pos); o.core.pos.copy(o.pos);
    }
    for (let i = ITEMS.length - 1; i >= 0; i--) {
      const it = ITEMS[i]; it.t += dt; it.e.setPosition(it.pos.x, .45 + Math.sin(it.t * 2.5) * .1, it.pos.z); it.e.setEulerAngles(0, it.t * 90, 0); it.glow.pos.copy(it.e.getPosition());
      if (it.t > .5 && it.pos.distance(P.pos) < .9 * U) {
        ITEMS.splice(i, 1); it.e.destroy(); it.glow.t = it.glow.life; ES.items[it.key] = (ES.items[it.key] || 0) + 1;
        sfx('item', null, .7); ctx.popNum(it.I.name, P.pos.clone().add(V(0, 2.1, 0)), 'info'); emit('item', it.key, it.I);
      }
    }
  }
  ES.orbList = ORBS; ES.itemList = ITEMS;

  // =====================================================================
  //  見た目の 動き（待機の 呼吸・上下・うで・まばたき・見回し、歩き、構え、攻撃、のけぞり、ダウン、出現、消滅）
  // =====================================================================
  function pose(en, dt) {
    if (en.bag) return bagPose(en, dt);
    if (en.sen) return senseiPose(en, dt);
    const M = en.M, s = M.s, t = ES.time + en.phase, st = en.state;
    let by = (M.float || 0) * s + Math.sin(t * (M.float ? 2 : 3)) * .02 * s, sx = 1, sy = 1, tilt = 0, roll = 0, yaw = 0, aL = 0, aR = 0, aLz = 0, aRz = 0;
    sy += Math.sin(t * 2.4) * .025; sx -= Math.sin(t * 2.4) * .012;                          // 呼吸
    if (en.moving > .1) { const w = Math.sin(t * 11) ; by += Math.abs(w) * .05 * s; aL = w * 35; aR = -w * 35; tilt = 8; }
    else { aL = Math.sin(t * 1.7) * 6; aR = -Math.sin(t * 1.7 + .5) * 6; yaw = en.look || 0; }
    if (st === 'Alert') { by += Math.max(0, Math.sin(en.stT * 18)) * .12 * s; }
    if (st === 'AttackWindup' && en.attack) {
      const S = en.attack.S, k = clamp(en.attack.t / Math.max(.01, S.windup || .3), 0, 1);
      if (S.kind === 'melee' || S.kind === 'combo') { aR = -110 * k; aL = 20 * k; tilt = -10 * k; sy -= .08 * k; sx += .05 * k; if (S.shape && S.shape.type === 'circle') { yaw = -.8 * k; aL = aR = -40 * k; aLz = -50 * k; aRz = 50 * k; } }
      else if (S.kind === 'dash') { tilt = 25 * k; sy -= .12 * k; by -= .05 * s * k; aL = aR = 50 * k; }
      else if (S.kind === 'jump') { sy -= .25 * k; sx += .12 * k; aL = aR = 60 * k; }
      else if (S.kind === 'breath') { tilt = -15 * k; }
      else { aL = aR = -150 * k; aLz = -30 * k; aRz = 30 * k; by += .05 * s * k; if (M.orb && Math.random() < dt * 20) fx('glow', M.orb.getPosition(), { life: .2, s0: .3, s1: .7, a0: .9, add: true }); }
    }
    if (st === 'AttackActive' && en.attack) {
      const S = en.attack.S;
      if (S.kind === 'melee') { if (S.shape.type === 'circle' || S.shape.type === 'donut' || S.shape.type === 'cross') { yaw = en.attack.t2 * 30; aLz = -80; aRz = 80; } else { aR = 80; tilt = 12; } }
      if (S.kind === 'dash') { tilt = 30; aL = aR = 60; }
      if (S.kind === 'breath') { tilt = 10; }
    }
    if (en.swing) { const k = en.swing.k; if (en.swing.arm === 'L') aL = lerp(-100, 80, k); else if (en.swing.arm === 'R') aR = lerp(-100, 80, k); else { aL = aR = lerp(-140, 70, k); tilt = 15 * k; } }
    if (st === 'AttackRecovery') { sy -= .03; }
    if (st === 'Hit' || st === 'Knockback') { tilt = -25; aL = aR = -40; }
    if (st === 'Stun') { roll = Math.sin(t * 6) * 10; }
    if (st === 'Guard') { aL = aR = -80; aLz = 40; aRz = -40; sy -= .05; }
    if (st === 'Dodge') { tilt = -20; }
    if (st === 'Down') { tilt = en.boss ? 30 : -80; by = en.boss ? -.2 * s : 0; }
    if (st === 'GetUp') { tilt = en.boss ? 30 * (en.getupT / en.T.down.getup) : 0; }
    if (st === 'Roar') { tilt = -20; sy += .06 * Math.sin(t * 30); aL = aR = -120; aLz = -40; aRz = 40; }
    if (en.shake > 0) { tilt -= en.shake * 60 * (en.large ? .2 : 1); }
    M.body.setLocalPosition(0, by + (en.jumpY || 0), 0);
    M.body.setLocalEulerAngles(tilt, yaw * 57.3, roll);
    const ss = s * (en.spawnScale ?? 1); M.body.setLocalScale(ss * sx, ss * sy, ss * sx);
    if (M.armL) M.armL.setLocalEulerAngles(aL, 0, aLz); if (M.armR) M.armR.setLocalEulerAngles(aR, 0, aRz);
    // まばたき
    en.blink -= dt; if (M.eye) { const b = en.blink < .12 ? .15 : 1; M.eye.setLocalScale(1, b, 1); if (en.blink < 0) en.blink = rnd(2, 5); }
    if (M.orb) M.orb.setLocalPosition(Math.sin(t * 2) * .1, .65 + Math.sin(t * 3) * .05, .5);
    // 白く光る（被ダメージ）
    if (en.flash > 0) { en.flash -= dt; const on = en.flash > 0; M.mats.forEach((m, i) => { if (on) { m.emissive.set(.9, .9, .9); } else m.emissive.copy(M.baseEmi[i]); m.update(); }); en.flashOn = on; }
    else if (en.flashOn) { M.mats.forEach((m, i) => { m.emissive.copy(M.baseEmi[i]); m.update(); }); en.flashOn = false; }
    if (en.rageAura && Math.random() < dt * 6) fx('glow', en.pos.clone().add(V(rnd(-1, 1) * en.r, rnd(.5, en.top), rnd(-1, 1) * en.r)), { life: .5, s0: 1, s1: 2.2, a0: .5, add: true, vel: V(0, 2, 0), color: [1, .2, .35] });
  }

  // =====================================================================
  //  見回り袋（ザコ）：Blender の モデル（models/mimawari_bukuro.glb）を 部品ごとに 動かす
  //   ・袋の やわらかさ：本体の のびちぢみ・ふくらみ（目・結び目・うでは 表面に くっついて動く＝目が とびださない）
  //   ・持ち手と うでは ばねで おくれて ゆれる、一つ目は プレイヤーを見る（虹彩と 瞳孔は べつ）
  //   ・巡回ルート（3〜6 か所）→ 発見（！）→ 追跡 → 3つの技 → 見失い（？）→ 捜索 → 帰還
  // =====================================================================
  function buildGlb(T) {
    const res = ctx.models && ctx.models[T.glb];
    const root = new Entity('enemy'), body = new Entity('body'); root.addChild(body); app.root.addChild(root);
    const B = { root, body, mats: [], top: T.height + (T.bag ? T.bag.float : 0), float: 0, s: U, glb: true };
    if (!res) { console.warn('モデルがない', T.glb); prim('sphere', mat('#eeeeea'), [0, .6, 0], [.9, 1.1, .7], body); B.parts = null; B.baseEmi = []; return B; }
    const m = res.instantiateRenderEntity({ castShadows: false, receiveShadows: true }); body.addChild(m);
    const k = T.height * U / T.modelHeight; m.setLocalScale(k, k, k); m.setLocalPosition(0, -T.modelBase * k, 0); B.k = k;
    // マテリアルは 1体ずつ（白く光らせる ため）。かげは 大きい部品だけ
    m.findComponents('render').forEach(r => {
      r.castShadows = T.bag ? /^(Bag body|Knot|Bag handle)$/.test(r.entity.name) : !/^(Aura flame|Eye|Iris|Pupil|Eye shine|Collar button|Jacket button|Nostril|Cap emblem)/.test(r.entity.name) && !T.clone;
      r.meshInstances.forEach(mi => { const c = mi.material.clone(); c.name = mi.material.name; c.update(); mi.material = c; B.mats.push(c); });
    });
    if (!T.bag) { const sp = senseiParts(m); B.parts = sp.parts; B.P0 = sp.P0; B.baseEmi = B.mats.map(mm => mm.emissive.clone()); return B; }
    const f = (n) => m.findByName(n), P0 = {};
    B.parts = { bag: f('Bag body'), knot: f('Knot'), handle: f('Handle pivot'), eye: f('Eye'), eyeOpen: f('Eye open'), iris: f('Iris pivot'), pupil: f('Vertical pupil'), armL: f('Arm pivot 1'), armR: f('Arm pivot -1') };
    for (const [n, e] of Object.entries(B.parts)) P0[n] = { p: e.getLocalPosition().clone(), s: e.getLocalScale().clone() };
    B.P0 = P0; B.baseEmi = B.mats.map(mm => mm.emissive.clone());
    return B;
  }
  function bagInit(en) {
    const T = en.T;
    en.bag = { route: null, ri: 0, wait: 1, scanT: Math.random() * .1, see: false, seeT: 0, lostT: 0, decT: 0, arrived: false, searchT: 0,
      spd: 0, ft: Math.random() * 6.28, blinkT: rnd(T.bag.blink[0], T.bag.blink[1]), slapSide: 1, hitK: 0, hitDir: V(0, 0, 1), heavy: false, flinchImm: 0,
      hs: { x: 0, v: 0 }, hr: { x: 0, v: 0 }, ap: { x: 0, v: 0 }, sq: { x: 0, v: 0 }, stars: null, ghostT: 0 };
    en.shadow = fx('glow', V(en.pos.x, .04, en.pos.z), { life: 1e9, s0: 1, s1: 1, a0: 0, a1: 0, mode: 'flat', color: [0, 0, 0] });
    en.top = (T.height + T.bag.float) * U;
  }
  // ばね（持ち手・うでの おくれ、慣性の ゆれ）
  function spring(s, target, k, damp, dt) { s.v += (target - s.x) * k * dt; s.v *= Math.exp(-damp * dt); s.x += s.v * dt; return s.x; }
  // 索敵：前方 7m・120度、まわり 1.2m、壁や建物ごしは 見えない
  function bagSee(en) {
    if (P.state === 'Dead') return false;
    const B = en.T.bag, dx = P.pos.x - en.pos.x, dz = P.pos.z - en.pos.z, d = Math.hypot(dx, dz);
    if (d > B.range * U) return false;
    if (d > B.near * U && Math.abs(angTo(en.face, Math.atan2(dx, dz))) > deg(B.angle) / 2) return false;
    return !ctx.blocked(en.pos, P.pos) && lineFree(en.pos, P.pos);
  }
  // 巡回ルート：家の まわり 5〜10m に 3〜6 か所（通れる マスで、前の地点から 行けるところ）
  function bagRoute(en) {
    const B = en.T.bag, n = Math.round(rnd(B.points[0], B.points[1])), pts = [en.home.clone()];
    for (let tries = 0; pts.length < n && tries < 30; tries++) {
      const a = Math.random() * 6.28, r = rnd(B.radius[0], B.radius[1]) * U, p = V(en.home.x + Math.sin(a) * r, 0, en.home.z + Math.cos(a) * r);
      const [i, j] = cellOf(p); if (!walkable(i, j) || pts.some(q => q.distance(p) < 2 * U)) continue;
      const prev = pts[pts.length - 1]; if (!lineFree(prev, p) && !findPath(prev, p, 700)) continue;
      pts.push(p);
    }
    return pts;
  }
  function bagAlert(en) {
    const b = en.bag; setState(en, 'Alert'); en.seen = true; en.lastSeen = P.pos.clone(); b.lostT = 0; b.seeT = 0;
    const p = () => en.pos.clone().add(V(0, en.top + .55, 0));
    fx('mark', p(), { life: en.T.bag.markTime, s0: .45, s1: .8, a0: 1, a1: .9, follow: p, ease: 'out' });
    sfx('bagSpot', en.pos, .6); b.hs.v += 260; b.ap.v -= 120;          // 持ち手が はねる
  }
  function bagQmark(en) {
    const p = () => en.pos.clone().add(V(0, en.top + .55, 0));
    fx('qmark', p(), { life: 1.4, s0: .5, s1: .7, a0: 1, a1: .8, follow: p });
  }
  // 技えらび：袋ビンタ（1.6m 以内・70）／袋ロケット（2〜5m・見通し・20）／パンパン爆風（2.3m 以内・10）。クールタイム中は のぞく
  function bagChoose(en, dP) {
    if (ES.passive) return null;
    const opts = [];
    for (const id of en.T.skills) {
      const S = SKD[id], a = S.ai || {}; if (!S || (en.cds[id] || 0) > 0) continue;
      if (a.max != null && dP > a.max * U) continue; if (a.min != null && dP < a.min * U) continue;
      if (a.start != null && dP > a.start * U) continue;                      // 近接は 攻撃開始距離（1.4m）まで 近づいてから
      if (a.los && (!lineFree(en.pos, P.pos) || ctx.blocked(en.pos, P.pos))) continue;
      opts.push([id, a.weight || 1]);
    }
    if (!opts.length) return null;
    if (opts.length === 1 && opts[0][0] !== en.T.skills[0] && Math.random() > .3) return null;   // ビンタ以外しか ないときは ときどきだけ
    let x = Math.random() * opts.reduce((s2, o) => s2 + o[1], 0);
    for (const [id, w] of opts) { x -= w; if (x <= 0) return id; }
    return opts[opts.length - 1][0];
  }
  function bagAI(en, dt) {
    const B = en.T.bag, b = en.bag, mul = ES.enemySpeedMul(en);
    b.scanT -= dt; if (b.scanT <= 0) { b.scanT = B.scanEvery; b.see = bagSee(en); }
    const see = b.see, dP = Math.hypot(P.pos.x - en.pos.x, P.pos.z - en.pos.z);
    if (see) en.lastSeen = P.pos.clone();
    switch (en.state) {
      case 'Idle': case 'Patrol': case 'Return': case 'Search': {
        if (see) { b.seeT += dt; if (b.seeT >= B.confirm || dP <= B.near * U) { bagAlert(en); return; } } else b.seeT = 0;
        if (en.state === 'Idle') {
          en.moving = 0; b.wait -= dt; en.look = Math.sin(en.stT * 2.2) * .7;          // 左右を 見回す
          if (b.wait <= 0) { if (!b.route) b.route = bagRoute(en); b.ri = (b.ri + 1) % b.route.length; en.path = null; setState(en, 'Patrol'); }
          return;
        }
        if (en.state === 'Patrol') {
          const to = b.route[b.ri], ok = walkTo(en, to, B.patrolSpeed * U * mul, dt); en.look = 0;
          if (!ok || Math.hypot(to.x - en.pos.x, to.z - en.pos.z) < .5) { setState(en, 'Idle'); b.wait = rnd(B.wait[0], B.wait[1]); }
          if (Math.random() < dt * .3) sfx('bagRustle', en.pos, .3);
          return;
        }
        if (en.state === 'Return') {
          const to = b.route ? b.route[b.ri] : en.home, ok = walkTo(en, to, B.patrolSpeed * U * 1.2 * mul, dt); en.look = 0;
          if (!ok || Math.hypot(to.x - en.pos.x, to.z - en.pos.z) < .6) { setState(en, 'Idle'); b.wait = 1; en.seen = false; }     // HP は もどさない
          return;
        }
        // Search：最後に 見た場所へ → 見回す（？）→ 3 秒で 帰る
        if (!b.arrived) {
          const ok = en.lastSeen && walkTo(en, en.lastSeen, B.patrolSpeed * U * 1.5 * mul, dt); en.look = 0;
          if (!ok || Math.hypot(en.lastSeen.x - en.pos.x, en.lastSeen.z - en.pos.z) < .6) { b.arrived = true; b.searchT = 0; en.moving = 0; bagQmark(en); }
        } else { b.searchT += dt; en.moving = 0; en.look = Math.sin(b.searchT * 2.6) * .9; if (b.searchT >= B.searchTime) { setState(en, 'Return'); en.path = null; } }
        return;
      }
      case 'Alert': {
        const want = Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z); en.face += angTo(en.face, want) * Math.min(1, dt * 14); en.moving = 0;
        if (en.stT >= B.alertTime) { setState(en, 'Chase'); sfx('bagChase', en.pos, .5); b.decT = .1; }
        return;
      }
      case 'Chase': case 'Positioning': {
        if (P.state === 'Dead') { setState(en, 'Return'); return; }
        if (see) b.lostT = 0; else b.lostT += dt;
        if (en.home.distance(en.pos) > B.leash * U) { en.token = false; en.slot = null; setState(en, 'Return'); en.path = null; return; }
        if (b.lostT > B.lose) { en.token = false; en.slot = null; setState(en, 'Search'); b.arrived = false; en.path = null; return; }
        const sp = B.chaseSpeed * U * mul;
        if (see) {
          if (!en.token) { en.tokenWait -= dt; if (en.tokenWait <= 0 && tokens() < G.maxMelee && dP < 6 * U) en.token = true; }
          b.decT -= dt;
          if (en.token && b.decT <= 0) { b.decT = .2; const id = bagChoose(en, dP); if (id) { en.lastSkill = id; en.moving = 0; beginSkill(en, id); return; } }
        }
        if (!see) { walkTo(en, en.lastSeen || en.home, sp, dt); return; }
        if (en.token) { if (dP > B.stopDist * U) walkTo(en, P.pos, sp, dt); else { en.moving = 0; faceTo(en, P.pos, dt); } }
        else { const tg = slotPos(en); if (tg.distance(en.pos) > .35) walkTo(en, tg, sp * .8, dt); else { en.moving = 0; faceTo(en, P.pos, dt); } }
        return;
      }
    }
  }
  // 被ダメージ：通常は 0.15 秒・強いと 0.3 秒＋0.5〜0.8m 吹き飛ぶ。強い のけぞりの あとは 少しのあいだ のけぞらない。怯み値が たまると 気絶 2 秒
  function bagHit(en, o, away, pw) {
    const T = en.T, B = T.bag, b = en.bag, heavy = o.stop === 'strong' || (o.knock || 0) > .3 * U;
    b.hitDir = away.clone(); b.heavy = heavy; b.hitK = 1; b.hs.v += (heavy ? 700 : 380) * (Math.random() < .5 ? 1 : -1); b.hr.v += 300 * (Math.random() - .5); b.ap.v += heavy ? 500 : 260;
    sfx('bagHurt', en.pos, .5);
    if (en.state === 'Stun') { en.shake = .1; return; }
    if (en.poise >= T.poise) { en.poise = 0; cancelAttack(en); setState(en, 'Stun'); en.stunT = B.stunTime; addStatusFx(en, 'stun'); sfx('bagStun', en.pos, .6); return; }
    if (b.flinchImm > 0 && !heavy) { en.shake = .12; return; }
    cancelAttack(en);                                                   // のこっている 判定・予告を とめる（判定の前なら クールタイム 50%）
    setState(en, 'Hit');
    if (heavy) { en.hitT = B.hitHeavy; en.kbV = away.clone().mulScalar(rnd(B.knockHeavy[0], B.knockHeavy[1]) * U / en.hitT); b.flinchImm = B.flinchImmune; }
    else { en.hitT = B.hitLight; en.kbV = away.clone().mulScalar(Math.max(o.knock || 0, .05 * U) / en.hitT); }
  }
  // 撃破：0.15 目をとじる → 0.3 空気が ぬける → 0.6 大きく しぼむ → 0.8 けむり → 0.9 鬼玉 → 1.2 きえる
  function bagDeadUpdate(en, dt) {
    const b = en.bag, k = en.deadT; en.deadT += dt;
    if (k < .8 && en.deadT >= .8) { const c = en.pos.clone().add(V(0, .35 * U, 0)); fx('smokeP', c, { life: .7, s0: .5 * U, s1: 1.5 * U, a0: .95, color: [.75, .55, 1] }); fx('smokeP', c, { life: .6, s0: .4 * U, s1: 1.2 * U, a0: .9 }); }
    if (!en.rewarded && en.deadT >= .9) { en.rewarded = true; dropOrbs(en); dropItems(en); }
    if (en.deadT >= en.T.bag.deathTime) { sfx('bagVanish', en.pos, .6); setState(en, 'Despawn'); }
  }
  function bagStars(en, on) {
    const b = en.bag; if (!b) return;
    if (on && !b.stars) b.stars = [0, 1, 2].map(() => fx('starY', en.pos.clone(), { life: 1e9, s0: .32, s1: .32, a0: 1, a1: 1 }));
    if (!on && b.stars) { b.stars.forEach(f => f.t = f.life); b.stars = null; }
  }
  // 敵の攻撃が プレイヤーに 当たったときの エフェクト・音（ビンタの 星・ロケットの 衝撃波・爆風の ゆれ）
  function hitFxOnPlayer(en, S) {
    const c = P.pos.clone().add(V(0, .5 * U, 0));
    if (S.hitSfx) sfx(S.hitSfx, P.pos, .8);
    if (S.hitFx === 'stars') { const n = 6 + Math.floor(Math.random() * 5); for (let k = 0; k < n; k++) { const a = Math.random() * 6.28, sp = rnd(2, 4); fx('starY', c, { life: .35, s0: .25, s1: .1, a0: 1, vel: V(Math.sin(a) * sp, rnd(1, 3), Math.cos(a) * sp) }); } }
    if (S.hitFx === 'shock') { fx('shock', c, { life: .3, s0: .3, s1: 2.4 * U, a0: 1, add: true, color: [1, 1, 1] }); fx('starO', c, { life: .25, s0: .4, s1: 1.4, a0: 1, spin: 2 }); }
    if (S.hitShake) ctx.shake(S.hitShake, .18, en.pos);
  }
  function bagMeleeFx(en, S) {
    const f = en.face, R = (S.shape.range || 1.6) * U;
    if (S.fx === 'bagSlap') {                                          // 白い 弧＋外がわに うすい黄色の ふち
      const side = en.bag.slapSide, p = en.pos.clone().add(fwdOf(f).mulScalar(R * .45)).add(V(0, .55 * U, 0));
      fx('arc', p, { life: .18, s0: R * .78, s1: R * 1.02, a0: .85, mode: 'yaw', yaw: f + side * .25, tilt: -12, color: [1, .93, .55] });
      fx('arc', p, { life: .16, s0: R * .7, s1: R * .94, a0: 1, mode: 'yaw', yaw: f + side * .25, tilt: -12, color: [1, 1, 1] });
      en.bag.slapSide = -side;
      return;
    }
    // パンパン爆風：白と 水色の 衝撃波・外へ 広がる 風・砂煙
    const g = V(en.pos.x, .08, en.pos.z);
    fx('shock', g.clone().add(V(0, .4, 0)), { life: .35, s0: .5, s1: R * 2.1, a0: 1, add: true, mode: 'flat', color: [.85, .95, 1] });
    fx('ring', g, { life: .4, s0: R * .4, s1: R * 2.05, a0: 1, mode: 'flat', color: [.75, .9, 1] });
    fx('ring', g, { life: .5, s0: R * .2, s1: R * 1.7, a0: .8, mode: 'flat', color: [1, 1, 1] });
    for (let k = 0; k < 10; k++) { const a = k / 10 * 6.28; fx('speed', en.pos.clone().add(V(Math.sin(a) * R * .3, .3 * U, Math.cos(a) * R * .3)), { life: .3, s0: .8, s1: 1.4, a0: .8, mode: 'yaw', yaw: a + Math.PI / 2, vel: V(Math.sin(a) * R * 3, 0, Math.cos(a) * R * 3) }); }
    for (let k = 0; k < 8; k++) { const a = Math.random() * 6.28, d = rnd(.4, 1) * R; fx('dust', V(en.pos.x + Math.sin(a) * d, .3, en.pos.z + Math.cos(a) * d), { life: .7, s0: .5, s1: 1.4, a0: .85, vel: V(0, 1.2, 0) }); }
  }
  // 見た目：位置・かたむき・のびちぢみ・持ち手・うで・目（毎フレーム）
  function bagPose(en, dt) {
    const M = en.M, b = en.bag, B = en.T.bag, st = en.state, Pt = M.parts, P0 = M.P0;
    if (!Pt) return;
    b.flinchImm = Math.max(0, b.flinchImm - dt);
    // 速さ（止まるときは 0.15 秒で へる）
    const moveSt = ['Patrol', 'Chase', 'Return', 'Search', 'Positioning'].includes(st);
    const mv = moveSt ? (en.moving || 0) : 0; b.spd += (mv - b.spd) * Math.min(1, dt / .15);
    const pS = B.patrolSpeed * U, cS = B.chaseSpeed * U;
    const moveK = clamp(b.spd / pS, 0, 1), chaseK = clamp((b.spd - pS) / (cS - pS), 0, 1);
    b.ft += dt * lerp(Math.PI, Math.PI * 1.9, chaseK);                 // 浮遊：2 秒で 1 周（追跡は はやく）
    let fy = B.float * U + Math.sin(b.ft) * B.bob * U, pitch = lerp(0, B.leanPatrol, moveK) + (B.leanChase - B.leanPatrol) * chaseK, roll = Math.sin(b.ft * .5 + 1) * 4, yaw = (en.look || 0) * .35;
    let sx = 1 - Math.sin(b.ft) * .015, sy = 1 + Math.sin(b.ft) * .03;
    sy *= 1 + B.stretchChase * chaseK; sx *= 1 - B.stretchChase * .45 * chaseK;
    if (moveK > 0) roll += Math.sin(b.ft * 1.5) * 4 * moveK;           // 進みながら 左右に ゆれる
    // 持ち手・うで：動くほど うしろへ（止まると 慣性で 前へ）
    let hT = -(moveK * 10 + chaseK * 22) + Math.sin(b.ft + .5) * 8, hrT = Math.sin(b.ft * .5 + .5) * 8;
    let aT = moveK * 12 + chaseK * 28, aSwing = moveK * Math.sin(b.ft * 2.2) * 14, aSide = Math.sin(b.ft + 1) * 10 * (1 - moveK * .6);
    let armL = null, armR = null, eyeS = 1, pupX = 1, pupS = 1, eyeOpen = 1, inflate = 1;
    // 発見：目を 見ひらく・瞳孔を ほそく・うしろに のけぞる
    if (st === 'Alert') { const k = clamp(en.stT / B.alertTime, 0, 1); eyeS = 1 + .15 * Math.sin(Math.min(1, k * 1.6) * Math.PI * .5); pupX = .5; pitch = -14 * Math.sin(k * Math.PI); }
    // 技
    const at = en.attack;
    if (at && (st === 'AttackWindup' || st === 'AttackActive' || st === 'AttackRecovery')) {
      const S = at.S, t = at.t, a = S.anim;
      if (a === 'slap') {                                               // 0.1 うでを 引いて ひねる → 0.25 ふる → 0.37〜0.75 もどす
        const side = b.slapSide, back = sm((t - .1) / .15), swing = st === 'AttackWindup' ? 0 : sm((at.t2 || 0) / S.active), ret = st === 'AttackRecovery' ? sm((t - (at.recEnd - S.recovery)) / S.recovery) : 0;
        const ang = lerp(lerp(0, 70, back), -95, swing) * (1 - ret), tw = lerp(lerp(0, 16, back), -14, swing) * (1 - ret);
        if (side > 0) armR = [ang, -side * 10]; else armL = [ang, side * 10];
        yaw += deg(tw) * side * 57.3 / 57.3; pitch += swing * 6 * (1 - ret);
      } else if (a === 'rocket') {                                      // 0.15 たてに ちぢむ → 0.35 横に ふくらむ → 0.65 のびながら 突進
        if (st === 'AttackWindup') {
          const k1 = sm((t - .15) / .2), k2 = sm((t - .35) / .15);
          sy *= 1 - .22 * k1; sx *= 1 + .05 * k1 + .15 * k2; pitch -= 6 * k1; aT = -20 * k1;
          if (t > .5) roll += Math.sin(t * 60) * 2;
          if (Math.random() < dt * 14) { const a2 = Math.random() * 6.28; fx('swirl', en.pos.clone().add(V(Math.sin(a2) * .6 * U, rnd(.2, .9) * U, Math.cos(a2) * .6 * U)), { life: .35, s0: .5, s1: .9, a0: .6, spin: 8 }); }
        } else if (st === 'AttackActive') {
          sy *= 1.22; sx *= .88; pitch += 24; aT = 70; hT = -45;
          b.ghostT -= dt; if (b.ghostT <= 0) { b.ghostT = .07; fx('smokeP', en.pos.clone().add(V(0, (B.float + .45) * U, 0)), { life: .28, s0: .9 * U, s1: .8 * U, a0: .35, a1: 0, color: [.95, .97, 1] }); }   // 残像（うすい 白）
        } else { const k = sm((t - (at.recEnd - S.recovery)) / S.recovery); pitch -= 10 * Math.sin(k * Math.PI * 2) * (1 - k); }
      } else if (a === 'burst') {                                       // 0.2 すいこむ → 0.5 1.25 倍 → 0.9 1.45 倍 → 1.1 一気に 出す → しぼんで もどる
        if (st === 'AttackWindup') {
          inflate = t < .2 ? 1 : t < .5 ? lerp(1, 1.25, sm((t - .2) / .3)) : lerp(1.25, 1.45, sm((t - .5) / .4));
          if (t > .9) roll += Math.sin(t * 70) * 2.5;
          aSide = 25 * sm(t / .5); aT = -10;
          if (t > .2 && Math.random() < dt * 30) { const a2 = Math.random() * 6.28, R = (S.shape.range || 2.3) * U, p = V(en.pos.x + Math.sin(a2) * R, rnd(.2, .8) * U, en.pos.z + Math.cos(a2) * R); fx('glow', p, { life: .35, s0: .25, s1: .1, a0: .8, add: true, color: [.8, .95, 1], vel: V(-Math.sin(a2) * R / .35, 0, -Math.cos(a2) * R / .35) }); }
        } else if (st === 'AttackActive') { inflate = lerp(1.45, .82, sm((at.t2 || 0) / S.active)); aSide = 45; hT = 40; }
        else { const k = sm((t - (at.recEnd - S.recovery)) / S.recovery); inflate = lerp(.82, 1, k) + Math.sin(k * 9) * .04 * (1 - k); }
      }
    }
    // 被ダメージ：たたかれた 向きと 反対へ かたむく・つぶれる・目を とじる
    if (st === 'Hit') b.hitK = clamp(en.hitT / (b.heavy ? B.hitHeavy : B.hitLight), 0, 1); else b.hitK = Math.max(0, b.hitK - dt * 6);
    if (b.hitK > 0) {
      const f = en.face, lf = b.hitDir.x * Math.sin(f) + b.hitDir.z * Math.cos(f), lr = b.hitDir.x * Math.cos(f) - b.hitDir.z * Math.sin(f), amt = (b.heavy ? 26 : 13) * b.hitK;
      pitch += lf * amt; roll -= lr * amt; sx *= 1 - (b.heavy ? .2 : .08) * b.hitK; sy *= 1 + (b.heavy ? .1 : .04) * b.hitK; if (b.hitK > .4) eyeOpen = .08;
    }
    // 気絶：左右に 15度・低く・瞳孔が ちいさく・星が まわる
    if (st === 'Stun') { roll = Math.sin(en.stT * 7) * 15; fy -= .14 * U; pupS = .55; bagStars(en, true); const c = en.pos.clone().add(V(0, en.top + .25, 0)); b.stars && b.stars.forEach((s2, i) => { const a2 = ES.time * 5 + i * 2.094; s2.pos.set(c.x + Math.cos(a2) * .5, c.y + Math.sin(a2 * 2) * .05, c.z + Math.sin(a2) * .5); }); if (Math.random() < dt * .8) sfx('bagStun', en.pos, .3); }
    else bagStars(en, false);
    // 出現（0.7 秒）：しぼんだ袋 → ふくらむ → 目を ひらく → 浮く
    let vis = 1;
    if (st === 'Spawn') { const t = en.spawnT; vis = t < .15 ? 0 : 1; const k = sm((t - .3) / .2); sy *= lerp(.25, 1, k); sx *= lerp(.7, 1, k); fy *= sm((t - .5) / .2); if (t < .5) eyeOpen = .08; }
    // 撃破（1.2 秒）
    if (st === 'Dead') {
      const t = en.deadT; if (t > .15) eyeOpen = .08;
      const k1 = sm((t - .3) / .3), k2 = sm((t - .6) / .6); sy *= lerp(1, .5, k1) * lerp(1, .3, k2); sx *= lerp(1, 1.12, k1) * lerp(1, .7, k2);
      fy *= 1 - k2 * .8; pitch = 10 * k1; roll = Math.sin(t * 20) * 6 * k1 * (1 - k2); aT = -30 * k1; hT = 30 * k1;
      if (t > .3 && t < .9 && Math.random() < dt * 20) fx('dust', en.pos.clone().add(V(rnd(-.3, .3), (B.float + .9) * U * sy, rnd(-.3, .3))), { life: .4, s0: .2, s1: .6, a0: .6, vel: V(rnd(-1, 1), 2, rnd(-1, 1)) });
    }
    // まばたき（3〜6 秒ごと・0.12 秒）
    b.blinkT -= dt; if (b.blinkT < B.blinkTime) eyeOpen = Math.min(eyeOpen, .08); if (b.blinkT <= 0) b.blinkT = rnd(B.blink[0], B.blink[1]);
    if (en.shake > 0) roll += Math.sin(ES.time * 80) * en.shake * 40;
    sx *= inflate; sy *= inflate;
    // ばね
    const hp2 = spring(b.hs, hT, 140, 7, dt), hr2 = spring(b.hr, hrT, 120, 6, dt), ap2 = spring(b.ap, aT, 110, 7, dt);
    // 当てはめ
    M.body.setLocalPosition(0, fy * vis + (en.jumpY || 0), 0);
    M.body.setLocalEulerAngles(pitch, yaw * 57.3, roll);
    M.body.setLocalScale(vis || .001, vis || .001, vis || .001);
    const sz = sx;
    Pt.bag.setLocalScale(P0.bag.s.x * sx, P0.bag.s.y * sy, P0.bag.s.z * sz);
    Pt.knot.setLocalPosition(0, P0.knot.p.y * sy, 0); Pt.handle.setLocalPosition(0, P0.handle.p.y * sy, 0);
    Pt.handle.setLocalEulerAngles(hp2, 0, hr2);
    Pt.eye.setLocalPosition(0, P0.eye.p.y * sy, P0.eye.p.z * sz); Pt.eye.setLocalScale(eyeS, eyeS, eyeS);
    Pt.eyeOpen.setLocalScale(1, eyeOpen, 1);
    // 視線：プレイヤーの方へ（見回し中は 左右）
    const rel = clamp(angTo(en.face, Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z)), -1, 1) * (st === 'Idle' || st === 'Patrol' ? .3 : 1) + (en.look || 0) * .6;
    Pt.iris.setLocalPosition(P0.iris.p.x + clamp(rel, -1, 1) * .17, P0.iris.p.y - (st === 'Stun' ? .05 : 0), P0.iris.p.z);
    Pt.pupil.setLocalScale(P0.pupil.s.x * pupX * pupS, P0.pupil.s.y * pupS, P0.pupil.s.z * pupS);
    const armPose = (e, p0, side, o) => { e.setLocalPosition(p0.p.x * sx, p0.p.y * sy, 0); if (o) e.setLocalEulerAngles(o[0], 0, o[1]); else e.setLocalEulerAngles(ap2 + aSwing * side, 0, (aSide + 6) * side); };
    armPose(Pt.armL, P0.armL, 1, armL); armPose(Pt.armR, P0.armR, -1, armR);
    // 足もとの やわらかい かげ（高く 浮くほど うすく 小さく）
    if (en.shadow) { const show = en.root.enabled && vis && st !== 'Despawn'; en.shadow.pos.set(en.pos.x, .05, en.pos.z); const r = 1.05 * U * sx * (1 - (fy / U) * .25); en.shadow.s0 = en.shadow.s1 = Math.max(.1, r); en.shadow.a0 = en.shadow.a1 = show ? .5 * (st === 'Dead' ? 1 - sm((en.deadT - .9) / .3) : 1) : 0; }
    // 追跡中：地面に ひかえめな 風
    if (chaseK > .5 && Math.random() < dt * 6) fx('dust', en.pos.clone().add(fwdOf(en.face).mulScalar(-en.r * .6)).add(V(0, .15, 0)), { life: .4, s0: .25, s1: .7, a0: .35 });
    // 白く光る（被ダメージ 0.06 秒）
    if (en.flash > 0) { en.flash -= dt; const on = en.flash > 0; M.mats.forEach((m, i) => { if (on) m.emissive.set(.9, .9, .9); else m.emissive.copy(M.baseEmi[i]); m.update(); }); en.flashOn = on; }
    else if (en.flashOn) { M.mats.forEach((m, i) => { m.emissive.copy(M.baseEmi[i]); m.update(); }); en.flashOn = false; }
  }

  // =====================================================================
  //  大ボス「シンメトリ仙生」（models/shinmetori_sensei.glb を 部品ごとに 動かす）
  //   ・街を 巡回 → 発見（2 秒）→ 第一戦目（市街地）→ HP 60% で 小学校へ 逃走 → 校庭で 第二戦目（5 秒の 登場）→ 撃破（5 秒）
  //   ・技は 8 つ（左右対称拳・六連鬼火授業・仙生プレス・鏡写しの刑・分身授業・説教光線・反転授業・完全シンメトリー）
  //   ・mode：patrol / found / battle / search / escape / wait / intro2 / phase / dead。ミッションの すすみは debug-battle.html
  // =====================================================================
  const SEN = { stage: 1, axisX: 0, arena: null, gates: [], center: null, patrol: [], shots: [], props: [], beam: null };
  ES.sensei = SEN;
  const SKS = (id) => SKD[id];
  function senseiParts(m) {
    const f = (n) => m.findByName(n), P0 = {}, parts = { body: f('Body'), head: f('Head'), glasses: f('Glasses'), cap: f('Cap'), tail: f('Tail'), armL: f('Arm L'), armR: f('Arm R') };
    parts.flames = ['L0', 'R0', 'L1', 'R1', 'L2', 'R2'].map(k => f('Flame ' + k));
    parts.eyes = []; m.forEach(e => { if (/^(Eye|Iris|Pupil|Eye shine)(\.\d+)?$/.test(e.name) && e.render) parts.eyes.push(e); });
    for (const [n, e] of Object.entries(parts)) if (e && e.getLocalPosition) P0[n] = { p: e.getLocalPosition().clone(), s: e.getLocalScale().clone() };
    P0.flames = parts.flames.map(e => ({ p: e.getLocalPosition().clone() })); P0.eyes = parts.eyes.map(e => e.getLocalScale().clone());
    return { parts, P0 };
  }
  function senseiInit(en) {
    const T = en.T, C = T.sensei || {};
    en.sen = { mode: en.T.clone ? 'clone' : 'patrol', t: 0, ft: Math.random() * 6, blinkT: rnd(3, 6), glow: 0, glowT: 0, flameK: 1, flameKT: 1, hidden: [0, 0, 0, 0, 0, 0], regen: 0,
      arm: { L: [{ x: 0, v: 0 }, { x: 0, v: 0 }, { x: 0, v: 0 }], R: [{ x: 0, v: 0 }, { x: 0, v: 0 }, { x: 0, v: 0 }] }, lean: { x: 0, v: 0 }, tailS: { x: 0, v: 0 }, fl: [0, 1, 2, 3, 4, 5].map(() => ({ x: { x: 0, v: 0 }, z: { x: 0, v: 0 } })),
      spd: 0, lastVel: V(), lastSkills: [], rest: 1, phase: 0, wait: rnd(1, 3), ri: 0, path: null, pathT: 0, seeT: 0, lostT: 0, look: 0, life: T.life || 0, jy: 0, aura: 0, shake: 0 };
    if (!T.clone) { en.boss.active = false; en.state = 'Idle'; en.spawnT = 9; en.hpFloor = 0; }
    en.top = (T.height + (C.float || .3)) * U;
    if (T.clone) { en.M.mats.forEach(m => { m.diffuse.lerp(m.diffuse, new Color(.55, .25, .9), .65); m.emissive = new Color(.32, .08, .5); m.opacity = .55; m.blendType = BLEND_NORMAL; m.depthWrite = true; m.update(); }); en.M.baseEmi = en.M.mats.map(m => m.emissive.clone()); }
  }
  const senPhase = (en) => en.T.sensei.phases[en.sen.phase];
  // ---- 移動：浮いたまま なめらかに（すりぬけない・急に むきを かえない）----
  function senseiWalk(en, target, speed, dt, fine = false) {
    const s = en.sen, r = en.r * .9;
    s.pathT -= dt;
    if (fine ? lineFree(en.pos, target) : lineFreeWide(en.pos, target, r)) s.path = [target.clone()];
    else if (!s.path || s.pathT <= 0 || (s.goal && s.goal.distance(target) > 3)) { s.path = (!fine && findPathWide(en.pos, target, r)) || findPath(en.pos, target, 9000); s.goal = target.clone(); s.pathT = 1.0; }
    if (!s.path || !s.path.length) { en.moving = 0; return false; }
    let wp = s.path[0]; while (s.path.length > 1 && Math.hypot(wp.x - en.pos.x, wp.z - en.pos.z) < 1.2) { s.path.shift(); wp = s.path[0]; }
    const dx = wp.x - en.pos.x, dz = wp.z - en.pos.z, d = Math.hypot(dx, dz); if (d < .15) { en.moving = 0; return false; }
    const want = Math.atan2(dx, dz), tr = deg(en.T.turn) * dt; en.face += clamp(angTo(en.face, want), -tr, tr);
    const k = Math.max(0, Math.cos(angTo(en.face, want))), step = Math.min(d, speed * dt) * (.25 + .75 * k);
    const before = en.pos.clone(); moveEnemy(en, fwdOf(en.face).mulScalar(step)); en.moving = before.distance(en.pos) / Math.max(dt, 1e-4);
    return true;
  }
  function senseiSee(en) {
    if (P.state === 'Dead') return false;
    const C = en.T.sensei.detect, dx = P.pos.x - en.pos.x, dz = P.pos.z - en.pos.z, d = Math.hypot(dx, dz);
    if (d > C.range * U) return false;
    if (d > C.near * U && Math.abs(angTo(en.face, Math.atan2(dx, dz))) > deg(C.angle) / 2) return false;
    return !ctx.blocked(en.pos, P.pos);
  }
  // ---- 街の 巡回ルート（8〜15 か所。毎回 ちがう 順番）----
  ES.senseiSetPatrol = (pts) => { SEN.patrol = pts; };
  function senseiNextPatrol(en) {
    const s = en.sen, L = SEN.patrol; if (!L.length) return en.home;
    if (!s.route) { const C = en.T.sensei, n = Math.round(rnd(C.points[0], C.points[1])); s.route = L.slice().sort(() => Math.random() - .5).slice(0, Math.min(n, L.length)); s.ri = 0; }
    s.ri = (s.ri + 1) % s.route.length; return s.route[s.ri];
  }
  // ---- 発見（2 秒）：止まる → ふりむく → 眼鏡 → 鬼火 → ！ → 名前と HP → 戦闘 ----
  function senseiFound(en) {
    const s = en.sen; if (s.mode !== 'patrol' && s.mode !== 'search') return;
    s.mode = 'found'; s.t = 0; s.marked = false; s.barShown = false; en.boss.intro = 2.0; en.moving = 0; s.path = null; en.lastSeen = P.pos.clone();
    emit('sensei', en, 'found');
  }
  ES.senseiFound = senseiFound;
  // ---- 逃走（HP 60%）：攻撃を やめる → 無敵 → 小学校へ ----
  function senseiEscape(en) {
    const s = en.sen; if (s.escaped) return; s.escaped = true;
    cancelSensei(en); clearShots(); en.invuln = true; en.boss.active = false; en.boss.intro = 0;
    s.mode = 'escape'; s.t = 0; s.path = null; setState(en, 'Chase');
    const plen = (g) => { const p = findPathWide(en.pos, g, en.r * .9); if (!p) return 1e9 + g.distance(en.pos); let L = 0, q = en.pos; for (const w of p) { L += q.distance(w); q = w; } return L; };   // いちばん 近く 行ける 門
    const gs = SEN.gates.map(g => [g, plen(g)]).sort((a, b) => a[1] - b[1]).map(x => x[0]); s.gateList = gs; s.gate = gs[0];
    emit('sensei', en, 'escape');
  }
  function cancelSensei(en) {
    const at = en.attack; if (!at) return;
    (at.teles || []).forEach(killTele); if (at.tele) killTele(at.tele); (at.props || []).forEach(e => e.destroy && e.destroy());
    if (SEN.beam) SEN.beam.enabled = false; en.attack = null; en.skill = null; en.jumpY = 0;
  }
  ES.cancelSensei = cancelSensei;
  // ---- 第二戦目の 準備（校庭の 中央で まつ。見えない）----
  ES.senseiPrepareSchool = (en) => { const s = en.sen; s.mode = 'wait'; if (s.r0) en.r = s.r0; en.root.enabled = false; en.invuln = true; s.hiddenWait = true; };
  ES.senseiIntro2 = (en) => {
    const s = en.sen; s.mode = 'intro2'; s.t = 0; SEN.stage = 2; s.phase = 1; en.hpFloor = 0; en.invuln = true; en.boss.intro = 5;
    en.pos.set(SEN.center.x, 0, SEN.center.z); en.face = Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z); s.hiddenWait = false; en.root.enabled = true;
    s.flameK = 0; s.flameKT = 0; s.rise = 0; emit('sensei', en, 'intro2');
  };
  // ---- 技の えらび：きょり（近・中・遠）と 形態。クールタイム中・3 回つづけては のぞく ----
  function senseiChoose(en) {
    if (ES.passive) return null;
    const s = en.sen, ph = senPhase(en), d = en.pos.distance(P.pos) - en.r, C = en.T.sensei.range, band = d < C.near * U ? 'near' : d < C.far * U ? 'mid' : 'far';
    const opts = [];
    for (const id of ph.skills) {
      const S = SKS(id); if (!S || (en.cds[id] || 0) > 0) continue;
      const bands = [].concat(S.dist || 'any'); if (!bands.includes('any') && !bands.includes(band)) continue;
      if (s.lastSkills.length >= 2 && s.lastSkills[0] === id && s.lastSkills[1] === id) continue;
      if (S.kind === 's_clone' && enemies.some(e => e.T.clone && e.state !== 'Dead')) continue;
      if (S.kind === 's_mirror' && !SEN.arena) continue;
      if (S.kind === 's_ult' && !SEN.arena) continue;
      opts.push([id, S.weight || 1]);
    }
    if (!opts.length) return null;
    let x = Math.random() * opts.reduce((a, o) => a + o[1], 0);
    for (const [id, w] of opts) { x -= w; if (x <= 0) return id; }
    return opts[opts.length - 1][0];
  }
  function senseiUpdate(en, dt) {
    const s = en.sen, T = en.T, C = T.sensei, B = en.boss;
    s.t += dt; B.downImmune = Math.max(0, B.downImmune - dt);
    const ph = senPhase(en), spd = ES.enemySpeedMul(en);
    if (en.state === 'Down') { en.downT -= dt; cancelSensei(en); if (en.downT <= 0) { setState(en, 'GetUp'); en.getupT = T.down.getup; sfx('senseiFloat', en.pos, .7); } return; }
    if (en.state === 'GetUp') { en.getupT -= dt; if (en.getupT <= 0) { setState(en, 'Chase'); B.downImmune = T.down.immune; } return; }
    switch (s.mode) {
      case 'patrol': case 'search': {
        // 近くに いるときの 気配（むらさきの 妖気・低い 浮遊音・鬼火の つぶ）
        if (Math.random() < dt * 3) fx('glow', en.pos.clone().add(V(rnd(-1, 1) * en.r, rnd(.3, 2) * U, rnd(-1, 1) * en.r)), { life: 1.4, s0: .5, s1: .1, a0: .7, add: true, color: [.7, .3, 1], vel: V(0, .4, 0) });
        s.humT = (s.humT || 0) - dt; if (s.humT <= 0) { s.humT = 1.6; sfx('senseiFloat', en.pos, 1); }
        if (senseiSee(en)) { s.seeT += dt; if (s.seeT >= .2) { senseiFound(en); return; } } else s.seeT = 0;
        if (s.mode === 'search') {
          if (!s.arrived) { const ok = en.lastSeen && senseiWalk(en, en.lastSeen, C.patrolSpeed * U * 1.3, dt); if (!ok || en.pos.distance(en.lastSeen) < 1.5) { s.arrived = true; s.t = 0; fx('qmark', en.pos.clone().add(V(0, en.top + 1, 0)), { life: 1.6, s0: 1.2, s1: 1.5, a0: 1, a1: .8 }); } }
          else { en.moving = 0; s.look = Math.sin(s.t * 1.8) * .8; if (s.t > 4) { s.mode = 'patrol'; s.wait = .5; emit('sensei', en, 'lost'); } }
          return;
        }
        if (s.wait > 0) { s.wait -= dt; en.moving = 0; s.look = Math.sin(s.t * 1.3) * .7; if (s.wait <= 0) { s.target = senseiNextPatrol(en); s.path = null; } return; }
        s.look = 0;
        const ok = s.target && senseiWalk(en, s.target, C.patrolSpeed * U * spd, dt);
        if (!ok || en.pos.distance(s.target) < 2) { s.wait = rnd(C.wait[0], C.wait[1]); en.moving = 0; }
        return;
      }
      case 'found': {
        en.moving = 0; const want = Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z);
        if (s.t > .2) en.face += angTo(en.face, want) * Math.min(1, dt * 5);
        if (s.t > .5) s.glowT = 1; if (s.t > .8) s.flameKT = 1.25;
        if (s.t > 1.2 && !s.marked) { s.marked = true; const p = () => en.pos.clone().add(V(0, en.top + 1.2, 0)); fx('mark', p(), { life: .8, s0: 1.2, s1: 1.8, a0: 1, a1: .9, follow: p }); sfx('spot', en.pos, 1); }
        if (s.t > 1.5 && !s.barShown) { s.barShown = true; emit('sensei', en, 'bar'); }
        if (s.t >= 2) { s.mode = 'battle'; B.active = true; B.intro = 0; s.flameKT = 1; s.glowT = 0; s.rest = .6; s.fightHome = en.pos.clone(); s.lostT = 0; emit('sensei', en, 'battle'); ES.setBgm('boss'); }
        return;
      }
      case 'escape': {
        en.invuln = true; const tgt = s.inSchool ? SEN.center : s.gate;
        if (Math.random() < dt * 10) fx('smokeP', en.pos.clone().add(V(rnd(-1, 1) * en.r, rnd(.3, 1.5) * U, rnd(-1, 1) * en.r)), { life: .8, s0: .6 * U, s1: 1.4 * U, a0: .6, color: [.7, .45, 1] });
        if (s.t < 1.6) { en.moving = 0; if (s.t > .4) s.glowT = 1; return; }                    // 腕組みを とく・眼鏡が 光る・セリフ
        let ok;
        if (s.inSchool) {                                       // 門から 先は 妖気に なって 校庭の 中央へ（まっすぐ・ゆっくり）
          const v = SEN.center.clone().sub(en.pos); v.y = 0; const d = v.length(), st2 = Math.min(d, C.patrolSpeed * U * 2 * dt);
          if (d > .01) { en.pos.add(v.mulScalar(st2 / d)); en.face += angTo(en.face, Math.atan2(v.x, v.z)) * Math.min(1, dt * 3); } en.moving = st2 / Math.max(dt, 1e-4); ok = true;
          if (Math.random() < dt * 14) fx('smokeP', en.pos.clone().add(V(rnd(-1, 1) * 2, rnd(.2, 2) * U, rnd(-1, 1) * 2)), { life: 2.5, s0: 1.2, s1: 3, a0: .7, color: [.65, .35, 1] });
        } else ok = senseiWalk(en, tgt, C.flee * U, dt);
        if (!ok && s.inSchool) { s.failIn = (s.failIn || 0) + dt; if (s.failIn > 1.5 && s.gateList.length > 1) { s.inSchool = false; if (s.r0) en.r = s.r0; s.gateList.push(s.gateList.shift()); s.gate = s.gateList[0]; s.path = null; s.failIn = 0; } }
        if (!ok && !s.inSchool) { s.failN = (s.failN || 0) + 1; if (s.failN > 30 && s.gateList.length > 1) { s.gateList.push(s.gateList.shift()); s.gate = s.gateList[0]; s.path = null; s.failN = 0; } }   // べつの 入口へ
        if (!s.inSchool && en.pos.distance(s.gate) < 6) { s.inSchool = true; s.path = null; s.r0 = en.r; en.r = .5; /* 門は せまいので 妖気に なって すりぬける */ for (let k = 0; k < 6; k++) fx('smokeP', en.pos.clone().add(V(rnd(-2, 2), rnd(.5, 3), rnd(-2, 2))), { life: 3, s0: 1.5, s1: 4, a0: .8, color: [.65, .35, 1] }); emit('sensei', en, 'school'); }
        if (s.inSchool && en.pos.distance(SEN.center) < 3) { fx('smokeP', en.pos.clone().add(V(0, 2, 0)), { life: 2, s0: 3, s1: 8, a0: .9, color: [.65, .35, 1] }); ES.senseiPrepareSchool(en); emit('sensei', en, 'hidden'); }
        return;
      }
      case 'wait': en.moving = 0; return;
      case 'intro2': {
        const t = s.t; en.moving = 0; en.face += angTo(en.face, Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z)) * Math.min(1, dt * 3);
        if (t > 1 && Math.random() < dt * 25) fx('smokeP', V(en.pos.x + rnd(-2, 2), rnd(0, 1), en.pos.z + rnd(-2, 2)), { life: 1.2, s0: 1, s1: 3, a0: .8, color: [.65, .3, 1], vel: V(0, 3, 0) });
        s.rise = clamp((t - 2) / .9, 0, 1); if (t > 2.5) s.flameKT = senPhase(en).flame * 1.3; if (t > 3) s.glowT = 1.6;
        if (t >= 5) { s.mode = 'battle'; en.invuln = false; B.active = true; B.intro = 0; s.flameKT = senPhase(en).flame; s.glowT = .5; s.rest = .8; emit('sensei', en, 'battle2'); }
        return;
      }
      case 'phase': { en.moving = 0; if (s.t > 1.8) { s.mode = 'battle'; en.invuln = false; s.rest = .5; } return; }
      case 'battle': break;
      default: return;
    }
    // ---- 戦闘 ----
    // 形態（第二戦目だけ：60〜30% 怒りの補習、30% 以下 完全対称。1 回だけ）
    if (SEN.stage === 2 && !en.attack) {
      const want = en.hp / en.hpMax <= C.phases[2].hp ? 2 : 1;
      if (want > s.phase) { s.phase = want; s.mode = 'phase'; s.t = 0; en.invuln = true; s.flameKT = senPhase(en).flame; sfx('senseiPhase', en.pos, 1); ctx.shake(.3, .5, en.pos); emit('sensei', en, 'phase', want); return; }
    }
    if (en.attack) { senseiAttack(en, dt * (senPhase(en).atkSpeed || 1)); return; }
    // 見失い（第一戦目：街）
    if (SEN.stage === 1) {
      if (senseiSee(en) || en.pos.distance(P.pos) < 8 * U) { s.lostT = 0; en.lastSeen = P.pos.clone(); } else s.lostT += dt;
      if (s.lostT > C.lose || (s.fightHome && P.pos.distance(s.fightHome) > C.leash * U)) { B.active = false; s.mode = 'search'; s.arrived = false; s.path = null; s.t = 0; emit('sensei', en, 'search'); return; }
    }
    s.rest -= dt;
    if (s.rest <= 0) { const id = senseiChoose(en); if (id) { senseiBegin(en, id); return; } }
    // 距離を ととのえる（近すぎず 遠すぎず）
    const d = en.pos.distance(P.pos), sp = (d > 9 * U ? T.chaseSpeed : T.speed) * U * spd;
    if (d > 4.2 * U) senseiWalk(en, P.pos, sp, dt);
    else { en.moving = 0; const want = Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z), tr = deg(T.turn) * dt; en.face += clamp(angTo(en.face, want), -tr, tr); }
    if (SEN.stage === 2 && SEN.arena) { const [a, b] = SEN.arena; en.pos.x = clamp(en.pos.x, a[0] + en.r, b[0] - en.r); en.pos.z = clamp(en.pos.z, a[1] + en.r, b[1] - en.r); }
  }
  ES.senseiUpdate = senseiUpdate;
  // ---- 技 ----
  const purple = [.75, .35, 1];
  function propMirror(pos, face, w = 2.2, h = 3.6) {            // むらさきの 鏡（たて長の 板）
    const m = new StandardMaterial(); m.useLighting = false; m.diffuse = new Color(0, 0, 0); m.emissive = new Color(.75, .55, 1); m.opacity = .42; m.blendType = BLEND_ADDITIVEALPHA; m.depthWrite = false; m.cull = CULLFACE_NONE; m.update();
    const e = new Entity(); e.addComponent('render', { type: 'box', material: m, castShadows: false }); e.setPosition(pos.x, h * U / 2 + .3, pos.z); e.setEulerAngles(0, face * 57.3, 0); e.setLocalScale(.01, .01, .01); app.root.addChild(e);
    e.__s = [w * U, h * U, .08]; e.__m = m; return e;
  }
  function getBeam() {
    if (SEN.beam) return SEN.beam;
    const m = new StandardMaterial(); m.useLighting = false; m.diffuse = new Color(0, 0, 0); m.emissive = new Color(.95, .8, 1); m.opacity = .85; m.blendType = BLEND_ADDITIVEALPHA; m.depthWrite = false; m.update();
    const root = new Entity('beam'), c = new Entity(); c.addComponent('render', { type: 'cylinder', material: m, castShadows: false }); c.setLocalEulerAngles(90, 0, 0); root.addChild(c);
    const m2 = m.clone(); m2.emissive = new Color(.6, .2, 1); m2.opacity = .45; m2.update(); const c2 = new Entity(); c2.addComponent('render', { type: 'cylinder', material: m2, castShadows: false }); c2.setLocalEulerAngles(90, 0, 0); root.addChild(c2);
    root.__c = c; root.__c2 = c2; app.root.addChild(root); root.enabled = false; SEN.beam = root; return root;
  }
  ES.senseiBeam = getBeam;
  function worldOf(e) { return e.getPosition().clone(); }
  function senseiBegin(en, id) {
    const S = SKS(id), s = en.sen, pp = P.pos.clone(), f = Math.atan2(pp.x - en.pos.x, pp.z - en.pos.z);
    const at = { id, S, t: 0, set: new Set(), teles: [], props: [], face0: f, stage: 'windup' };
    en.attack = at; en.skill = id; setState(en, 'AttackWindup');
    startCd(en, id);                                   // クールタイムは 技の はじめから
    s.lastSkills.unshift(id); s.lastSkills.length = Math.min(s.lastSkills.length, 3);
    const tel = (sh, time, o = {}) => { const t = showTele(sh, time, { owner: en, ...o }); at.teles.push(t); return t; };
    switch (S.kind) {
      case 's_fist': at.tele = tel(mkShape({ type: 'sector', range: S.range, angle: S.angle }, en.pos, f), S.windup); sfx('warn', en.pos, .8); break;
      case 's_volley': sfx('cast', en.pos, .8); break;
      case 's_press': at.target = pp.clone(); at.from = en.pos.clone(); at.tele = tel(mkShape({ type: 'circle', radius: S.radius }, pp, 0), S.windup + S.fall); sfx('warn', en.pos, .8); break;
      case 's_mirror': {
        const mx = 2 * SEN.axisX - pp.x; at.points = [pp.clone(), V(mx, 0, pp.z)];
        at.tele = tel(mkShape({ type: 'multi', radius: S.radius, points: at.points }, pp, 0), S.windup);
        const [a, b] = SEN.arena; at.axis = tel(mkShape({ type: 'rect', width: .18, range: (b[1] - a[1]) / U }, V(SEN.axisX, 0, a[1]), 0), S.windup + S.active, { color: [.75, .3, 1], inner: [.6, .2, 1] });
        sfx('senseiMirror', en.pos, 1); break;
      }
      case 's_clone': sfx('senseiMirror', en.pos, 1); break;
      case 's_beam': at.tele = tel(mkShape({ type: 'rect', width: S.width, range: S.range }, en.pos, f), S.windup); sfx('beamCharge', en.pos, 1); break;
      case 's_reverse': at.tele = tel(mkShape({ type: 'circle', radius: S.radius }, en.pos, 0), S.windup); sfx('senseiMirror', en.pos, 1); break;
      case 's_ult': at.pre = true; emit('sensei', en, 'ult'); sfx('ultimate', en.pos, 1); break;
    }
    return true;
  }
  ES.senseiBegin = senseiBegin;
  function endSensei(en) {
    const at = en.attack; (at.teles || []).forEach(killTele); (at.props || []).forEach(e => e.destroy()); if (SEN.beam) SEN.beam.enabled = false;
    en.attack = null; en.skill = null; en.jumpY = 0; setState(en, 'Chase'); en.sen.rest = rnd(en.T.sensei.rest[0], en.T.sensei.rest[1]);
    if (at.S.kind === 's_volley') en.sen.regen = .01;     // 鬼火を つくりなおす
  }
  function hitP(en, S, shape, set, extra = {}) { return enemyHitPlayer(en, S, null, { shape, set, ...extra }); }
  function senseiAttack(en, dt) {
    const at = en.attack, S = at.S, s = en.sen, rec = (S.recovery || 0) * (senPhase(en).recMul || 1); at.t += dt;
    const t = at.t, face = () => Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z), turn = (k = 3) => { en.face += angTo(en.face, face()) * Math.min(1, dt * k); };
    const stage = (w, a) => { const st = t < w ? 'AttackWindup' : t < w + a ? 'AttackActive' : 'AttackRecovery'; if (en.state !== st) setState(en, st); return st; };
    switch (S.kind) {
      case 's_fist': {
        const st = stage(S.windup, S.active);
        if (t < S.lockAt) { turn(4); at.tele.sh.face = en.face; at.tele.sh.o.copy(en.pos); at.tele.items.forEach(it => { it.e.setEulerAngles(0, en.face * 57.3, 0); it.e.setPosition(en.pos.x, it.e.getPosition().y, en.pos.z); }); }
        if (t >= S.lockAt - .15 && !at.sw) { at.sw = 1; sfx('senseiSwing', en.pos, 1); }
        if (st === 'AttackActive') {
          const sh = mkShape({ type: 'sector', range: S.range, angle: S.angle, yMin: 0, yMax: 4 }, en.pos, en.face); at.lastShape = sh; hitP(en, S, sh, at.set);
          if (!at.fx) { at.fx = 1; sfx('senseiFist', en.pos, 1); ctx.shake(.3, .25, en.pos);
            for (const sd of [-1, 1]) { const a = en.face + sd * .45, p = V(en.pos.x + Math.sin(a) * S.range * U * .6, .1, en.pos.z + Math.cos(a) * S.range * U * .6);
              fx('shock', p.clone().add(V(0, .1, 0)), { life: .45, s0: .5, s1: 3.2 * U, a0: 1, add: true, mode: 'flat', color: purple }); fx('dust', p.clone().add(V(0, .4, 0)), { life: .7, s0: 1.2, s1: 3.6, a0: .9 });
              fx('arc', en.pos.clone().add(V(Math.sin(a) * 2, 2.6 * U, Math.cos(a) * 2)), { life: .25, s0: 3, s1: 5, a0: .95, mode: 'yaw', yaw: en.face + sd * .6, tilt: 70, color: purple }); } }
        }
        if (t >= S.windup + S.active + rec) endSensei(en);
        return;
      }
      case 's_volley': {
        const st = stage(S.windup, S.interval * (S.pairs - 1) + .05);
        if (st === 'AttackWindup') turn(3);
        for (let k = 0; k < S.pairs; k++) if (!at['p' + k] && t >= S.windup + k * S.interval) { at['p' + k] = 1; firePair(en, S, k); }
        if (t >= S.windup + S.interval * (S.pairs - 1) + rec) endSensei(en);
        return;
      }
      case 's_press': {
        const st = stage(S.windup + S.fall, S.active);
        if (t < S.lockAt) { at.target.copy(P.pos); at.tele.sh.o.copy(P.pos); at.tele.items.forEach(it => it.e.setPosition(P.pos.x, it.e.getPosition().y, P.pos.z)); turn(3); }   // 0.7 秒で 着地点を 固定
        // 0.3〜0.7 上昇、0.7〜1.5 着地点へ 移動、1.2〜1.5 落下
        const up = sm((t - .3) / .4) * (1 - sm((t - S.windup) / S.fall)), hk = sm((t - S.lockAt) / (S.windup + S.fall - S.lockAt));
        en.jumpY = up * S.rise * U;
        if (t > S.lockAt && t < S.windup + S.fall) { const want = V(lerp(at.from.x, at.target.x, hk), 0, lerp(at.from.z, at.target.z, hk)); moveEnemy(en, want.sub(en.pos).mulScalar(1), true); if (SEN.arena && SEN.stage === 2) {   /* 校庭に おさめるのは 第二戦目だけ（街中で 学校へ とばない） */ const [a, b] = SEN.arena; en.pos.x = clamp(en.pos.x, a[0] + en.r, b[0] - en.r); en.pos.z = clamp(en.pos.z, a[1] + en.r, b[1] - en.r); } }
        if (st === 'AttackActive') {
          const sh = mkShape({ type: 'circle', radius: S.radius, yMin: 0, yMax: 3 }, at.target, 0); sh.y0 = -1; sh.y1 = 4; at.lastShape = sh; hitP(en, S, sh, at.set);
          if (!at.fx) { at.fx = 1; sfx('senseiPress', en.pos, 1); ctx.shake(S.shake || .45, .4, en.pos);
            fx('shock', V(at.target.x, .12, at.target.z), { life: .5, s0: 1, s1: S.radius * U * 2.3, a0: 1, add: true, mode: 'flat', color: purple });
            fx('dust', at.target.clone().add(V(0, .5, 0)), { life: 1, s0: S.radius * U * .6, s1: S.radius * U * 2, a0: 1 }); fx('crack', V(at.target.x, .05, at.target.z), { life: 2.5, s0: S.radius * U * 1.6, s1: S.radius * U * 1.7, a0: .9, mode: 'flat' }); }
        }
        if (t >= S.windup + S.fall + S.active + rec) endSensei(en);
        return;
      }
      case 's_mirror': {
        const st = stage(S.windup, S.active); if (st === 'AttackWindup') turn(2);
        if (st === 'AttackActive') {
          const sh = mkShape({ type: 'multi', radius: S.radius, points: at.points }, at.points[0], 0); sh.y0 = -1; sh.y1 = 4; at.lastShape = sh; hitP(en, S, sh, at.set);   // 重なっても 1 回
          if (!at.fx) { at.fx = 1; sfx('senseiBoom', en.pos, 1); ctx.shake(.25, .3, en.pos); for (const p of at.points) { fx('shock', V(p.x, .15, p.z), { life: .4, s0: .5, s1: S.radius * U * 2.4, a0: 1, add: true, mode: 'flat', color: purple }); fx('starO', p.clone().add(V(0, 1.2, 0)), { life: .35, s0: 1, s1: S.radius * U * 1.6, a0: 1, spin: 2, color: [.9, .6, 1] }); fx('smokeP', p.clone().add(V(0, .8, 0)), { life: .8, s0: 1.5, s1: 4, a0: .85, color: [.7, .45, 1] }); } }
        }
        if (t >= S.windup + S.active + rec) endSensei(en);
        return;
      }
      case 's_clone': {
        const st = stage(S.windup, .05); turn(2);
        if (t > .2 && !at.mir) { at.mir = 1; for (const sd of [-1, 1]) { const a = en.face + sd * Math.PI / 2, p = V(en.pos.x + Math.sin(a) * 4.2 * U * .6, 0, en.pos.z + Math.cos(a) * 4.2 * U * .6); at.props.push(propMirror(p, en.face)); } sfx('senseiSummon', en.pos, 1); }
        at.props.forEach(e => { const k = sm((t - .2) / .3) * (1 - sm((t - S.windup - .4) / .4)); e.setLocalScale(e.__s[0] * Math.max(.01, k), e.__s[1] * Math.max(.01, k), e.__s[2]); });
        if (t >= .8 && !at.spawned) { at.spawned = 1; summonClones(en, S, at.props.map(e => e.getPosition())); }
        if (t >= S.windup + rec) endSensei(en);
        return;
      }
      case 's_beam': {
        const st = stage(S.windup, S.active);
        if (t < S.lockAt) { turn(3); at.tele.sh.face = en.face; at.tele.sh.o.copy(en.pos); at.tele.items.forEach(it => { it.e.setEulerAngles(0, en.face * 57.3, 0); it.e.setPosition(en.pos.x, it.e.getPosition().y, en.pos.z); }); }
        if (t > .3) s.glowT = 2;
        const gp = worldOf(en.M.parts.glasses);
        if (t > .6 && st === 'AttackWindup' && Math.random() < dt * 40) { const f = en.M.parts.flames[Math.floor(Math.random() * 6)], p = worldOf(f); fx('glow', p, { life: .3, s0: .6, s1: .15, a0: 1, add: true, color: purple, vel: gp.clone().sub(p).mulScalar(1 / .3) }); }
        if (st === 'AttackActive') {
          const sh = mkShape({ type: 'rect', width: S.width, range: S.range, yMin: 0, yMax: 4 }, en.pos, en.face); sh.y0 = -1; sh.y1 = 5; at.lastShape = sh; hitP(en, S, sh, at.set);
          const b = getBeam(); b.enabled = true; const end = en.pos.clone().add(fwdOf(en.face).mulScalar(S.range * U)); end.y = 1.0 * U;
          const len = gp.distance(end), w = S.width * U * (1 + Math.sin(t * 50) * .06);
          b.setPosition(gp); b.lookAt(end); b.__c.setLocalPosition(0, 0, -len / 2); b.__c.setLocalScale(w * .55, len, w * .55); b.__c2.setLocalPosition(0, 0, -len / 2); b.__c2.setLocalScale(w, len, w);
          if (!at.fx) { at.fx = 1; sfx('beamFire', en.pos, 1); ctx.shake(.2, .8, en.pos); fx('shock', gp, { life: .35, s0: 1, s1: 5, a0: 1, add: true, color: purple }); }
          if (Math.random() < dt * 30) { const k = Math.random(), p = gp.clone().lerp(gp, end, k); fx('swirl', p, { life: .3, s0: w * .8, s1: w * 1.3, a0: .7, spin: 14, color: purple }); }
        } else if (SEN.beam) SEN.beam.enabled = false;
        if (t >= S.windup + S.active + rec) endSensei(en);
        return;
      }
      case 's_reverse': {
        const st = stage(S.windup, S.active); turn(2);
        if (t > .1 && !at.mir) { at.mir = 1; for (let k = 0; k < 4; k++) { const a = en.face + k * Math.PI / 2 + Math.PI / 4; at.props.push(propMirror(V(en.pos.x + Math.sin(a) * 3.5 * U * .8, 0, en.pos.z + Math.cos(a) * 3.5 * U * .8), a + Math.PI / 2, 2, 3)); } }
        at.props.forEach(e => { const k = sm((t - .1) / .4); e.setLocalScale(e.__s[0] * Math.max(.01, k), e.__s[1] * Math.max(.01, k), e.__s[2]); });
        if (st === 'AttackActive' && !at.fx) {
          at.fx = 1; sfx('senseiMirror', en.pos, 1); fx('ring', V(en.pos.x, .1, en.pos.z), { life: .45, s0: 1, s1: S.radius * U * 2.1, a0: 1, mode: 'flat', color: purple }); fx('shock', V(en.pos.x, .3, en.pos.z), { life: .4, s0: 1, s1: S.radius * U * 2, a0: .9, add: true, mode: 'flat', color: purple });
          const sh = mkShape({ type: 'circle', radius: S.radius, yMin: 0, yMax: 3 }, en.pos, 0); sh.y0 = -1; sh.y1 = 4; at.lastShape = sh;
          if (!P.inv && hitsPlayerCheck(sh)) { addStatus(P, 'mirror', S.time, {}); ctx.popNum('左右反転！', P.pos.clone().add(V(0, 2.4, 0)), 'info'); }   // ダメージは なし
        }
        if (t >= S.windup + S.active + rec) endSensei(en);
        return;
      }
      case 's_ult': {
        if (at.pre) {                                                  // まず 校庭の 中央へ（瞬間移動は しない）
          const ok = senseiWalk(en, SEN.center, en.T.chaseSpeed * U * 1.4, dt); at.t = 0;
          if (!ok || en.pos.distance(SEN.center) < 1.5) { at.pre = false; en.moving = 0; emit('sensei', en, 'ultStart'); }
          return;
        }
        const st = stage(S.windup, S.active);
        if (t > .5) s.flameKT = senPhase(en).flame * 2;
        if (t >= 1.0 && !at.zones) ultZones(en, at, S);
        if (t > 2 && st === 'AttackWindup' && Math.random() < dt * 50) { const a = Math.random() * 6.28, R = 12 * U * .6; fx('glow', en.pos.clone().add(V(Math.sin(a) * R, rnd(.5, 3), Math.cos(a) * R)), { life: .5, s0: .8, s1: .2, a0: 1, add: true, color: purple, vel: V(-Math.sin(a) * R / .5, 2, -Math.cos(a) * R / .5) }); }
        if (st === 'AttackActive') {
          at.lastShape = at.zones; hitP(en, S, at.zones, at.set);
          if (!at.fx) { at.fx = 1; sfx('senseiBoom', en.pos, 1); sfx('senseiPress', en.pos, 1); ctx.shake(.5, .6, en.pos); ctx.screenFlash(.35);
            for (const c of at.cells) fx('shock', V(c.x, .15, c.z), { life: .5, s0: .5, s1: Math.max(c.w, c.h) * 1.3, a0: 1, add: true, mode: 'flat', color: purple });
            fx('starO', en.pos.clone().add(V(0, 3 * U, 0)), { life: .6, s0: 3, s1: 16, a0: 1, spin: 2, color: [.9, .6, 1] }); }
        }
        if (st === 'AttackRecovery' && s.flameKT > senPhase(en).flame) s.flameKT = senPhase(en).flame;
        if (t >= S.windup + S.active + rec) endSensei(en);
        return;
      }
    }
  }
  // 完全シンメトリー：校庭を 8×5 マスに わけ、左右対称な 2 マスだけ 安全（プレイヤーに 近い がわ・中央の 列と 建物の 中は のぞく）
  function ultZones(en, at, S) {
    const [a, b] = SEN.arena, cw = (b[0] - a[0]) / S.cols, ch = (b[1] - a[1]) / S.rows, cells = [];
    let best = null, bd = 1e9;
    for (let c = 0; c < S.cols / 2 - 1; c++) for (let r = 0; r < S.rows; r++) {
      const p1 = V(a[0] + (c + .5) * cw, 0, a[1] + (r + .5) * ch), p2 = V(a[0] + (S.cols - c - .5) * cw, 0, p1.z);
      const ok = [p1, p2].every(p => { const [i, j] = cellOf(p); return walkable(i, j) && p.distance(SEN.center) > en.r + 2; });
      if (!ok) continue; const d = Math.min(p1.distance(P.pos), p2.distance(P.pos)); if (d < bd) { bd = d; best = [c, r]; }
    }
    if (!best) best = [0, Math.floor(S.rows / 2)];
    const safe = [best[0], S.cols - 1 - best[0]].map(c => ({ x: a[0] + (c + .5) * cw, z: a[1] + (best[1] + .5) * ch, w: cw, h: ch }));
    for (let c = 0; c < S.cols; c++) for (let r = 0; r < S.rows; r++) {
      const x = a[0] + (c + .5) * cw, z = a[1] + (r + .5) * ch, isSafe = r === best[1] && (c === best[0] || c === S.cols - 1 - best[0]);
      if (!isSafe) cells.push({ x, z, w: cw, h: ch });
      const t = showTele(mkShape({ type: 'rect', width: cw * .9 / U, range: ch * .9 / U }, V(x, 0, z - ch * .45), 0), S.windup - 1.0, isSafe ? { owner: en, color: [.3, 1, .55], inner: [.2, .9, .5], still: true } : { owner: en });
      at.teles.push(t);
    }
    at.cells = cells; at.zones = { type: 'ult', o: V(SEN.center.x, 0, SEN.center.z), a, b, safe, y0: -1, y1: 6 };
    emit('sensei', en, 'ultZones', safe);
  }
  // ---- 六連鬼火：左右の 1 組ずつ、左右対称の 曲線で（発射の 直前に 向きを きめる・追尾しない）----
  function firePair(en, S, k) {
    const fls = en.M.parts.flames, aim = P.pos.clone();          // 向きは 発射の 直前に きめる（このあと 追尾しない）
    for (const sd of [-1, 1]) {
      const idx = k * 2 + (sd > 0 ? 0 : 1), fe = fls[idx]; en.sen.hidden[idx] = 1;
      const start = worldOf(fe); start.y = Math.max(1.0 * U, Math.min(start.y, 2.4 * U));
      const dir = aim.clone().sub(start); dir.y = 0; const ld = clamp(dir.length(), 3 * U, S.range * U); dir.normalize();   // 左右の 鬼火から それぞれ ねらう → 曲線が プレイヤーの 位置で まじわる
      const spr = fx('flame', start, { life: 99, s0: S.radius * U * 2.4, s1: S.radius * U * 2.4, a0: 1, a1: 1, color: [.55, .3, 1] });
      const glow = fx('glow', start, { life: 99, s0: S.radius * U * 2.6, s1: S.radius * U * 2.6, a0: .8, a1: .8, add: true, color: purple });
      SEN.shots.push({ en, S, base: start.clone(), dir: dir.clone(), side: sd, s: 0, pos: start.clone(), spr, glow, set: new Set(), y: start.y, ld });
    }
    sfx('senseiShot', en.pos, .9);
  }
  function shotsUpdate(dt) {
    for (let i = SEN.shots.length - 1; i >= 0; i--) {
      const p = SEN.shots[i], S = p.S, prev = p.pos.clone(); p.s += S.speed * U * dt;
      const perp = V(-p.dir.z, 0, p.dir.x), lat = p.side * (S.curve || 0) * U * Math.sin(Math.PI * clamp(p.s / (p.ld || (S.curveLen || 10) * U), 0, 1));
      p.pos = p.base.clone().add(p.dir.clone().mulScalar(p.s)).add(perp.mulScalar(lat)); p.pos.y = lerp(p.y, 1.0 * U, clamp(p.s / (4 * U), 0, 1));
      p.spr.pos.copy(p.pos); p.glow.pos.copy(p.pos);
      if (Math.random() < dt * 25) fx('glow', p.pos, { life: .3, s0: S.radius * U * 1.4, s1: .05, a0: .6, add: true, color: purple });
      const sh = { type: 'capsule', a: prev, b: p.pos, R: S.radius * U, y0: p.pos.y - 1.5, y1: p.pos.y + 1.5, o: prev };
      const hit = hitsPlayerCheck(sh); if (hit) enemyHitPlayer(p.en, S, null, { shape: sh, set: p.set });
      const wall = ctx.blocked(prev, p.pos);
      if (hit || wall || p.s >= S.range * U) { SEN.shots.splice(i, 1); p.spr.t = p.spr.life; p.glow.t = p.glow.life; fx('shock', p.pos, { life: .3, s0: .3, s1: 2.5, a0: 1, add: true, color: purple }); fx('smokeP', p.pos, { life: .5, s0: .8, s1: 2, a0: .8, color: [.7, .45, 1] }); sfx('senseiShotBoom', p.pos, .7); }
    }
  }
  function clearShots() { SEN.shots.forEach(p => { p.spr.t = p.spr.life; p.glow.t = p.glow.life; }); SEN.shots.length = 0; }
  ES.clearSenseiShots = clearShots;
  // ---- 分身：鏡から 出てきて 左右対称の 位置へ → 予備動作つきの 鬼火。15 秒で きえる ----
  function summonClones(en, S, at) {
    at.forEach((p, i) => {
      const c = spawn('sensei_clone', p.x, p.z, { silent: true, face: en.face }); if (!c) return;
      c.sen.side = i ? 1 : -1; c.sen.life = S.life; c.sen.owner = en; c.state = 'Chase'; c.spawnScale = 1; c.seen = true;
      fx('smokeP', c.pos.clone().add(V(0, 2, 0)), { life: .8, s0: 2, s1: 4, a0: .8, color: [.7, .4, 1] });
    });
  }
  function cloneAI(en, dt) {
    const s = en.sen; s.life -= dt; s.t += dt;
    if (s.life <= 0) { en.noReward = true; en.hp = 0; kill(en); return; }
    if (en.attack) { // 予備動作 0.8 秒 → 1 発
      const at = en.attack; at.t += dt;
      en.face += angTo(en.face, Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z)) * Math.min(1, dt * 4);
      if (en.state === 'AttackWindup' && at.t >= at.S.windup) { setState(en, 'AttackActive'); const dir = P.pos.clone().sub(en.pos); dir.y = 0; dir.normalize(); const st = en.pos.clone().add(V(0, 1.2 * U, 0));
        const spr = fx('flame', st, { life: 99, s0: at.S.radius * U * 2.4, s1: at.S.radius * U * 2.4, a0: 1, a1: 1, color: [.55, .3, 1] }), glow = fx('glow', st, { life: 99, s0: at.S.radius * U * 2.4, s1: at.S.radius * U * 2.4, a0: .7, a1: .7, add: true, color: purple });
        SEN.shots.push({ en, S: at.S, base: st.clone(), dir, side: 0, s: 0, pos: st.clone(), spr, glow, set: new Set(), y: st.y }); sfx('senseiShot', en.pos, .6); }
      if (at.t >= at.S.windup + at.S.recovery) { en.attack = null; setState(en, 'Chase'); }
      return;
    }
    // 本体を はさんで 左右対称の 位置（対称軸から 同じ きょり）
    const ax = SEN.arena ? SEN.axisX : (s.owner ? s.owner.pos.x : en.pos.x), cz = SEN.center ? SEN.center.z : en.pos.z;
    const post = V(ax + s.side * 7 * U * .9, 0, lerp(cz, P.pos.z, .4));
    if (en.pos.distance(post) > 1) walkTo(en, post, en.T.speed * U, dt); else { en.moving = 0; en.face += angTo(en.face, Math.atan2(P.pos.x - en.pos.x, P.pos.z - en.pos.z)) * Math.min(1, dt * 4); }
    if ((en.cds.c_shot || 0) <= 0 && s.t > 1) { const S = SKD.c_shot; en.attack = { id: 'c_shot', S, t: 0 }; setState(en, 'AttackWindup'); startCd(en, 'c_shot'); sfx('cast', en.pos, .5); }
  }
  // ---- 見た目（毎フレーム）：浮遊・呼吸・かたむき・腕（腕組み ⇔ 広げる・ふりあげる）・霊体・鬼火・眼鏡の 光・まばたき ----
  const ARM = { cross: [0, 0, 0], spread: [0, 70, 40], up: [-120, -40, 0], slam: [25, 45, 0], low: [30, 60, 20], glasses: [-95, -10, 0], clap: [-45, 15, 0], fwd: [-35, 55, 0] };
  function senseiPose(en, dt) {
    const M = en.M, Pt = M.parts, P0 = M.P0, s = en.sen, C = en.T.sensei || { float: .3, bob: .1, period: 2.4 }, st = en.state, at = en.attack;
    if (!Pt) return;
    s.ft += dt * Math.PI * 2 / (C.period || 2.8);
    const mv = en.moving || 0; s.spd += (mv - s.spd) * Math.min(1, dt / .2);
    const moveK = clamp(s.spd / (1.5 * U), 0, 1);
    let fy = (C.float || .6) * U + Math.sin(s.ft) * (C.bob || .12) * U, pitch = 8 * moveK, roll = Math.sin(s.ft * .5) * 2, yaw = (s.look || 0) * .4, breath = 1 + Math.sin(s.ft) * .02;
    let aL = ARM.cross, aR = ARM.cross, tailRoll = Math.sin(s.ft * .7) * 6, tailPitch = -12 * moveK, flameMul = 1, glow = 0, headPitch = 0, eyeClose = false, vis = 1, sink = 0;
    const mirror = (a) => [a[0], -a[1], -a[2]];
    // 技の ポーズ
    if (at && !at.pre) {
      const S = at.S, t = at.t;
      if (S.kind === 's_fist') { const k1 = sm(t / .2), k2 = sm((t - .2) / .2), k3 = sm((t - .55) / .1), kb = sm((t - S.windup - S.active - .2) / .7);
        let a = ARM.cross.map((v, i) => lerp(v, ARM.spread[i], k1)); a = a.map((v, i) => lerp(v, ARM.up[i], k2)); a = a.map((v, i) => lerp(v, ARM.slam[i], k3)); a = a.map((v, i) => lerp(v, ARM.cross[i], kb)); aL = a; aR = mirror(a); pitch += k3 * 14 * (1 - kb) - k2 * 6 * (1 - k3); }
      if (S.kind === 's_volley') { const k = sm(t / .4) * (1 - sm((t - S.windup - S.interval * 2 - .2) / .5)); aL = ARM.fwd.map(v => v * k); aR = mirror(aL); flameMul = 1 + .25 * sm(t / S.windup); }
      if (S.kind === 's_press') { const k = sm(t / .3); breath *= 1 - .08 * k * (1 - sm((t - .3) / .3)); aL = ARM.cross; pitch += t > S.windup ? 20 : -6 * k; if (t > S.windup + S.fall) { const kk = sm((t - S.windup - S.fall) / .4); breath *= 1 - .06 * (1 - kk); } }
      if (S.kind === 's_mirror' || S.kind === 's_clone') { const k = sm(t / .4) * (1 - sm((t - S.windup) / .6)); aL = ARM.spread.map(v => v * k); aR = mirror(aL); }
      if (S.kind === 's_beam') { const k = sm(t / .3) * (1 - sm((t - S.windup - S.active) / .8)); aR = mirror(ARM.glasses.map(v => v * k)); aL = ARM.cross; glow = t > .3 ? 1.6 : 0; headPitch = -6 * k; }
      if (S.kind === 's_reverse') { const k = sm(t / .5); aL = ARM.spread.map(v => v * k); aR = mirror(aL); glow = 1; }
      if (S.kind === 's_ult') { const k1 = sm(t / .5), k2 = sm((t - 2.7) / .3), kb = sm((t - S.windup - S.active - .5) / 1.5);
        let a = ARM.cross.map((v, i) => lerp(v, ARM.spread[i], k1)); a = a.map((v, i) => lerp(v, ARM.clap[i], k2)); a = a.map((v, i) => lerp(v, ARM.cross[i], kb)); aL = a; aR = mirror(a); glow = 2; fy += sm(t / 2) * .8 * U * (1 - kb); }
    }
    if (s.mode === 'escape' || (s.mode === 'found' && s.t > .4)) { aL = s.mode === 'escape' ? ARM.low : ARM.cross; aR = mirror(aL); glow = 1.2; }
    if (s.mode === 'intro2') { const t = s.t; fy = lerp(-3 * U, fy, s.rise); vis = t > 1.9 ? 1 : 0; if (t > 3.5) { aL = ARM.spread; aR = mirror(ARM.spread); } glow = t > 3 ? 1.8 : 0; }
    if (s.mode === 'phase') { aL = ARM.spread; aR = mirror(aL); glow = 2; roll += Math.sin(s.t * 40) * 2 * (1 - sm(s.t / 1.5)); }
    if (s.mode === 'wait') vis = 0;
    // 形態の 見た目
    const ph = en.T.sensei ? senPhase(en) : { flame: 1 };
    if (s.phase >= 1 && !en.T.clone) glow = Math.max(glow, .6);
    if (s.phase >= 2 && !en.T.clone) { glow = Math.max(glow, 1.2); if (Math.random() < dt * 14) fx('glow', en.pos.clone().add(V(rnd(-1, 1) * en.r * 1.1, rnd(.2, 1) * en.top, rnd(-1, 1) * en.r * 1.1)), { life: .7, s0: 1.6, s1: 3, a0: .45, add: true, vel: V(0, 2.5, 0), color: [.7, .25, 1] }); }
    // ダウン：低く・腕組みを とく・前へ たおれる・鬼火 小さく・眼鏡の 光 なし
    if (st === 'Down' || st === 'GetUp') { const k = st === 'Down' ? sm(en.stT / .4) : 1 - sm(en.stT / en.T.down.getup); fy = lerp(fy, .05 * U, k); pitch = lerp(pitch, 52, k); aL = ARM.low; aR = mirror(aL); flameMul = lerp(1, .55, k); glow = 0; headPitch = 18 * k; }
    // 被ダメージの ゆれ
    if (en.shake > 0) roll += Math.sin(ES.time * 70) * en.shake * 25;
    // 撃破（5 秒）
    if (st === 'Dead') {
      const t = en.deadT; glow = t < .5 ? 1 : 0; eyeClose = t > .5;
      if (t > 1.5) { aL = ARM.low; aR = mirror(aL); } pitch = 30 * sm((t - 2) / .8); fy = lerp(fy, .3 * U, sm((t - 2) / 1));
      vis = 1 - sm((t - 3.3) / .4); s.purple = sm((t - 2.8) / .5);
    }
    // 移動の 反対へ 霊体が なびく・急停止で ゆれる
    const vel = en.pos.clone().sub(s.lastPos || en.pos).mulScalar(1 / Math.max(dt, 1e-4)); s.lastPos = en.pos.clone();
    const lean = spring(s.lean, pitch, 60, 7, dt), tailS = spring(s.tailS, tailPitch, 50, 5, dt);
    // 当てはめ
    M.body.setLocalPosition(0, (fy + (en.jumpY || 0)) * (vis > 0 ? 1 : 1) - sink, 0);
    M.body.setLocalEulerAngles(lean, yaw * 57.3, roll);
    M.body.setLocalScale(Math.max(.001, vis * (en.spawnScale ?? 1)), Math.max(.001, vis * (en.spawnScale ?? 1)), Math.max(.001, vis * (en.spawnScale ?? 1)));
    Pt.body.setLocalScale(P0.body.s.x * (2 - breath), P0.body.s.y * breath, P0.body.s.z * (2 - breath));
    Pt.head.setLocalEulerAngles(headPitch, 0, 0);
    Pt.tail.setLocalEulerAngles(tailS, 0, tailRoll); if (st === 'Dead') { const k = 1 - .7 * sm((en.deadT - 2.5) / 1); Pt.tail.setLocalScale(k, k, k); }
    const armSet = (e, cur, tgt) => { const v = [0, 1, 2].map(i => spring(cur[i], tgt[i], 120, 11, dt)); e.setLocalEulerAngles(v[0], v[1], v[2]); };
    armSet(Pt.armL, s.arm.L, aL); armSet(Pt.armR, s.arm.R, aR);
    // 鬼火（左右対称の 位置。本体に おくれて ついてくる・発射したら きえて あとで つくりなおす）
    s.flameK += ((s.flameKT || ph.flame || 1) - s.flameK) * Math.min(1, dt * 4);
    if (s.regen > 0) { s.regen += dt; const k = sm(s.regen / .6); s.hidden = s.hidden.map(h => h ? Math.max(0, 1 - k) : 0); if (Math.random() < dt * 30) { const f = Pt.flames[Math.floor(Math.random() * 6)], p = worldOf(f); fx('glow', p.clone().add(V(rnd(-1, 1) * 2, rnd(-1, 1) * 2, rnd(-1, 1) * 2)), { life: .3, s0: .4, s1: .1, a0: .9, add: true, color: purple, vel: V(rnd(-1, 1), rnd(-1, 1), rnd(-1, 1)).mulScalar(-5) }); } if (k >= 1) { s.regen = 0; s.hidden = [0, 0, 0, 0, 0, 0]; } }
    Pt.flames.forEach((f, i) => {
      const p0 = P0.flames[i].p, ph2 = i * 1.7 + (i % 2) * .3, L = s.fl[i];
      const lx = spring(L.x, -vel.x * .05, 30, 6, dt), lz = spring(L.z, -vel.z * .05, 30, 6, dt);
      let k = s.flameK * flameMul * (1 - s.hidden[i]);
      if (st === 'Dead') k *= 1 - sm((en.deadT - 1 - Math.floor(i / 2) * .15 - (i % 2) * .07) / .25);
      const c = Math.cos(-en.face), sn = Math.sin(-en.face);
      f.setLocalPosition(p0.x + (lx * c - lz * sn) * .5, p0.y + Math.sin(s.ft * 1.4 + ph2) * .09 + (en.jumpY || 0) / M.k * 0, p0.z + (lx * sn + lz * c) * .5);
      f.setLocalScale(Math.max(.001, k), Math.max(.001, k * (1 + Math.sin(s.ft * 3 + ph2) * .06)), Math.max(.001, k));
    });
    // まばたき（3〜6 秒）・目を とじる
    s.blinkT -= dt; const blink = s.blinkT < .12 || eyeClose; if (s.blinkT <= 0) s.blinkT = rnd(3, 6);
    Pt.eyes.forEach((e, i) => { const b = P0.eyes[i]; e.setLocalScale(b.x, b.y, b.z * (blink ? .12 : 1)); });
    // 眼鏡・目の 光
    s.glowT = Math.max(0, (s.glowT || 0) - dt * .7); s.glow += (Math.max(glow, s.glowT) - s.glow) * Math.min(1, dt * 6);
    if (Math.abs(s.glow - (s.glowLast || 0)) > .02 || en.flash > 0 || en.flashOn || s.purple) {
      s.glowLast = s.glow; const g = clamp(s.glow, 0, 2);
      M.mats.forEach((m, i) => {
        if (en.flash > 0) m.emissive.set(.9, .9, .9);
        else if (m.name === 'Glasses' || (m.name === 'Eye glow' && s.phase >= 2)) m.emissive.set(.7 * g, .25 * g, 1 * g);
        else if (s.purple) m.emissive.set(.6 * s.purple, .2 * s.purple, .9 * s.purple);
        else m.emissive.copy(M.baseEmi[i]);
        m.update();
      });
      en.flashOn = en.flash > 0;
    }
    if (en.flash > 0) en.flash -= dt;
    // 消えるとき：左右対称の 粒子
    if (st === 'Dead' && en.deadT > 3.3 && en.deadT < 3.8 && Math.random() < dt * 60) { const y = rnd(.3, 1) * en.top, x = rnd(.2, 1.2) * en.r; for (const sd of [-1, 1]) fx('glow', en.pos.clone().add(V(sd * x, y, 0)), { life: .9, s0: .8, s1: .1, a0: 1, add: true, color: purple, vel: V(sd * 4, 3, 0) }); }
    // 頭の 当たり判定は 頭の 位置へ（ダウンで 低くなると 地上の 攻撃が とどく）
    if (en.headHB) { const hp = worldOf(Pt.head).add(V(0, 1.0 * M.k, 0)), dx = hp.x - en.pos.x, dz = hp.z - en.pos.z, c = Math.cos(en.face), sn = Math.sin(en.face); en.headHB.p0 = [dx * c - dz * sn, hp.y - (en.jumpY || 0), dx * sn + dz * c]; }
  }
  // 撃破（5 秒）：0.5 眼鏡が きえる → 1.0 鬼火が じゅんに きえる → 1.5 腕組みを とく → 2.0 前へ → 2.5 霊体が くずれる → 3.0 むらさきの 光 → 3.5 粒子 → 4.0 報酬 → 5.0 勝利
  function senseiDeadUpdate(en, dt) {
    en.deadT += dt;
    if (!en.rewarded && en.deadT >= 4) { en.rewarded = true; dropOrbs(en); dropItems(en); emit('bossDead', en); }
    if (en.deadT >= 5.2) { en.root.enabled = false; en.hpEl.style.opacity = 0; }
  }
  // =====================================================================
  //  毎フレーム
  // =====================================================================
  ES.enemySpeedMul = (en) => (en.statuses.slow ? .55 : 1) * (en.statuses.bind ? 0 : 1);
  ES.update = (dt) => {
    ES.time += dt;
    bgmTick();
    teleUpdate(dt); projUpdate(dt); pickupUpdate(dt); shotsUpdate(dt);
    separate(dt);
    const D2 = (G.drawDist || 24) * U * ((G.drawDist || 24) * U);
    for (let i = enemies.length - 1; i >= 0; i--) {
      const en = enemies[i];
      // 遠くの敵は 描かない（ボスと 予告中の敵は いつも描く）
      const d2 = (en.pos.x - P.pos.x) ** 2 + (en.pos.z - P.pos.z) ** 2;
      const vis = en.sen && en.sen.mode === 'wait' ? false : en.boss ? (en.boss.active || en.sen == null || d2 < D2 * 4 || en.sen.mode === 'escape' || en.sen.mode === 'intro2') : (d2 < D2 || !!en.attack);
      if (en.root.enabled !== vis) en.root.enabled = vis;
      // ヒットストップ：当たった 敵だけ とまる
      if (en.stop > 0) { en.stop -= dt; pose(en, 0); placeUI(en); continue; }
      const far = en.pos.distance(P.pos) > G.farAI.dist * U && !en.boss;
      en.aiT -= dt; if (far && en.aiT > 0 && ['Idle', 'Patrol', 'Return'].includes(en.state)) { placeUI(en); continue; }
      const edt = far ? Math.max(dt, G.farAI.interval) : dt; if (far) en.aiT = G.farAI.interval;
      en.stT += edt; en.shake = Math.max(0, en.shake - edt); en.swing = null;
      for (const k in en.cds) if (en.cds[k] > 0) en.cds[k] = Math.max(0, en.cds[k] - edt);      // クールタイムは ステートと べつ
      en.poise = Math.max(0, en.poise - G.poiseRecover * edt * (en.boss ? 2 : 1));
      statusUpdate(en, edt, false);
      if (en.boss && en.boss.intro > 0) { en.boss.intro -= edt; if (en.boss.intro <= 0) { en.boss.active = true; setState(en, 'Chase'); en.boss.rest = 1; emit('boss', en, 'start'); } }
      switch (en.state) {
        case 'Spawn': if (en.bag) { en.spawnT += edt; if (en.spawnT >= en.T.bag.spawnTime) { setState(en, 'Idle'); en.bag.wait = rnd(.3, 1.2); } break; }
          en.spawnT += edt; en.spawnScale = sm(en.spawnT / G.spawnTime); if (en.spawnT >= G.spawnTime) { en.spawnScale = 1; setState(en, 'Idle'); } break;
        case 'Dead': {
          if (en.bag) { bagDeadUpdate(en, edt); break; }
          if (en.sen && !en.T.clone) { senseiDeadUpdate(en, edt); break; }
          en.deadT += edt;
          if (en.boss) { const k = en.deadT / 4; en.spawnScale = 1 - sm((k - .5) * 2) * .95; if (Math.random() < edt * 12) { fx('smokeP', en.pos.clone().add(V(rnd(-2, 2), rnd(0, en.top), rnd(-2, 2))), { life: .8, s0: 2, s1: 5, a0: .9 }); fx('glow', en.pos.clone().add(V(rnd(-2, 2), rnd(0, en.top), rnd(-2, 2))), { life: .4, s0: 1, s1: 4, a0: 1, add: true }); }
            if (en.deadT >= 4 && !en.rewarded) { en.rewarded = true; dropOrbs(en); dropItems(en); fx('starO', en.pos.clone().add(V(0, 3, 0)), { life: .8, s0: 2, s1: 12, a0: 1, spin: 2 }); burst(en.pos.clone().add(V(0, 3, 0)), 60, 12, { s: .5 }); emit('bossDead', en); setState(en, 'Despawn'); }
          } else {
            en.spawnScale = 1 - sm((en.deadT - .3) / .6); M_spin(en, edt);
            if (!en.rewarded && en.deadT >= .45) { en.rewarded = true; fx('smokeP', en.pos.clone().add(V(0, en.top * .4, 0)), { life: .7, s0: .6 * U * en.M.s / U, s1: 1.6 * U * en.M.s / U, a0: .95 }); for (let k = 0; k < 6; k++) fx('glow', en.pos.clone().add(V(rnd(-.5, .5), rnd(.2, 1.2), rnd(-.5, .5))), { life: .5, s0: .2, s1: .5, vel: V(0, 1.5, 0), a0: 1, add: true }); dropOrbs(en); dropItems(en); sfx('poof', en.pos, .6); }
            if (en.deadT >= G.deathTime) setState(en, 'Despawn');
          }
          break;
        }
        case 'Despawn': if (en.shadow) en.shadow.t = en.shadow.life; if (en.bag) bagStars(en, false); en.root.destroy(); en.hpEl.remove(); enemies.splice(i, 1); continue;
        case 'Hit': { en.hitT -= edt; moveEnemy(en, en.kbV.clone().mulScalar(edt)); if (en.hitT <= 0) { setState(en, 'Chase'); en.token = false; maybeEvade(en); } break; }
        case 'Knockback': { en.kbLeft -= edt; moveEnemy(en, en.kbV.clone().mulScalar(edt)); if (en.kbLeft <= 0) { setState(en, 'Down'); en.downT = .7; fx('dust', en.pos.clone().add(V(0, .2, 0)), { life: .5, s0: .5, s1: 1.4, a0: .8 }); } break; }
        case 'Down': if (!en.boss) { en.downT -= edt; if (en.downT <= 0) { setState(en, 'GetUp'); en.getupT = .45; } } else bossUpdate(en, edt); break;
        case 'GetUp': if (!en.boss) { en.getupT -= edt; if (en.getupT <= 0) { setState(en, 'Chase'); maybeEvade(en); } } else bossUpdate(en, edt); break;
        case 'Stun': en.stunT -= edt; if (en.stunT <= 0) { delete en.statuses.stun; en.immune = G.statusImmune; setState(en, 'Chase'); } break;
        case 'Dodge': { const d = en.dodge, S = d.S; d.t += edt; if (d.t < S.time - S.after) moveEnemy(en, fwdOf(d.dir).mulScalar(S.dist * U / (S.time - S.after) * edt)); if (Math.random() < .5) fx('dust', en.pos.clone().add(V(0, .2, 0)), { life: .3, s0: .3, s1: .7, a0: .7 }); if (d.t >= S.time) setState(en, 'Chase'); break; }
        default:
          if (en.statuses.stun || en.statuses.paralyze) break;
          if (en.boss) bossUpdate(en, edt);
          else if (en.T.ai === 'senseiClone') cloneAI(en, edt);
          else if (en.attack) attackUpdate(en, edt);
          else if (en.bag) bagAI(en, edt);
          else aiUpdate(en, edt);
      }
      en.root.setPosition(en.pos.x, 0, en.pos.z); en.root.setEulerAngles(0, en.face * 57.2958, 0);
      pose(en, edt); placeUI(en, edt);
    }
    // 状態異常（プレイヤー）
    P.statuses ||= {}; statusUpdate(P, dt, true);
    // BGM：まわりに 戦っている敵が いれば 戦闘の曲
    if (ES.bgmState !== 'boss' && ES.bgmState !== 'victory' && ES.autoBgm) {
      const fight = enemies.some(e => ['Chase', 'Positioning', 'AttackWindup', 'AttackActive', 'AttackRecovery', 'Alert'].includes(e.state) && e.pos.distance(P.pos) < 18 * U);
      if (fight) ES.calmT = 0; else ES.calmT = (ES.calmT || 0) + dt;
      ES.setBgm(fight ? 'battle' : (ES.calmT > 2.5 ? 'explore' : ES.bgmState === 'none' ? 'explore' : ES.bgmState));
    }
  };
  function M_spin(en, dt) { en.face += dt * 10; }
  function placeUI(en, dt = 0) {
    en.hpShowT = Math.max(0, en.hpShowT - dt);
    const show = en.hp > 0 && en.state !== 'Dead' && !en.boss && (en.seen && ['Chase', 'Positioning', 'AttackWindup', 'AttackActive', 'AttackRecovery', 'Hit', 'Knockback', 'Down', 'GetUp', 'Stun', 'Guard', 'Dodge', 'Alert', 'Search'].includes(en.state) || en.hpShowT > 0 || ES.debug);
    const p = en.pos.clone().add(V(0, en.top + .25 + (en.jumpY || 0), 0)), s = ctx.toScreen(p), cp = camE.getPosition(), dist = cp.distance(p);
    const vis = show && s.z > 0;
    en.hpEl.style.opacity = vis ? 1 : 0;
    if (!vis) return;
    const sc = clamp(14 / dist, .55, 1.1);
    en.hpEl.style.transform = `translate(-50%, -100%) scale(${sc})`;
    en.hpEl.style.left = s.x + 'px'; en.hpEl.style.top = s.y + 'px';
    const r = en.hp / en.hpMax; en.hpGhost = Math.max(r, en.hpGhost - dt * .5);
    en.hpEl.firstChild.style.width = (r * 100) + '%'; en.hpEl.children[1].style.width = (en.hpGhost * 100) + '%';
    const lbl = en.hpEl.lastChild; const txt = ES.debug ? `${en.T.name} [${en.state}] 怯${Math.round(en.poise)}/${en.T.poise}` : en.T.name; if (lbl.textContent !== txt) lbl.textContent = txt;
  }

  // =====================================================================
  //  出現（ミッションの グループ）・再出現
  // =====================================================================
  ES.spawnGroup = (g, at, o = {}) => {
    const n = g.list.length, out = [];
    g.list.forEach((k, i) => {
      const a = i / n * Math.PI * 2 + Math.random() * .5, r = n === 1 ? 0 : (1.2 + Math.random() * .8) * U;
      let p = V(at.x + Math.sin(a) * r, 0, at.z + Math.cos(a) * r); ctx.collide(p, .5);
      const [ci, cj] = cellOf(p); if (!walkable(ci, cj)) p = at.clone();
      setTimeout(() => { const en = spawn(k, p.x, p.z, { group: g, placed: g.placed, silent: o.silent }); if (en) out.push(en); }, (o.stagger ?? 120) * i);
    });
    return out;
  };

  // =====================================================================
  //  デバッグ表示（ふだんは出さない）：索敵・追跡・経路・予告・ステート・クールタイム・怯み・フェーズ
  // =====================================================================
  ES.drawDebug = (Ld, col) => {
    for (const en of enemies) {
      if (en.state === 'Dead') continue;
      const c = en.pos;
      const circ = (r, y, cc, n = 28) => { for (let k = 0; k < n; k++) { const a0 = k / n * 6.283, a1 = (k + 1) / n * 6.283; Ld(V(c.x + Math.sin(a0) * r, y, c.z + Math.cos(a0) * r), V(c.x + Math.sin(a1) * r, y, c.z + Math.cos(a1) * r), cc); } };
      circ(G.detect.range * U, .08, col.purple); circ(G.detect.near * U, .08, col.purple, 16);
      for (const s of [-1, 1]) { const a = en.face + s * deg(G.detect.angle) / 2; Ld(V(c.x, .1, c.z), V(c.x + Math.sin(a) * G.detect.range * U, .1, c.z + Math.cos(a) * G.detect.range * U), col.purple); }
      const h = en.home, n2 = 32; for (let k = 0; k < n2; k++) { const a0 = k / n2 * 6.283, a1 = (k + 1) / n2 * 6.283, R = G.chase.leash * U; Ld(V(h.x + Math.sin(a0) * R, .05, h.z + Math.cos(a0) * R), V(h.x + Math.sin(a1) * R, .05, h.z + Math.cos(a1) * R), col.blue); }
      if (en.path) { let p0 = en.pos; for (const p of en.path) { Ld(V(p0.x, .2, p0.z), V(p.x, .2, p.z), col.yellow); p0 = p; } }
      if (en.attack && en.attack.lastShape) drawShape(Ld, en.attack.lastShape, col.red);
    }
    for (const t of TELE) if (!t.done) drawShape(Ld, t.sh, col.yellow);
  };
  function drawShape(Ld, sh, cc) {
    const o = sh.o || sh.a, y = .12, n = 32;
    const arc = (c, R, a0, a1) => { for (let k = 0; k < n; k++) { const b0 = a0 + (a1 - a0) * k / n, b1 = a0 + (a1 - a0) * (k + 1) / n; Ld(V(c.x + Math.sin(b0) * R, y, c.z + Math.cos(b0) * R), V(c.x + Math.sin(b1) * R, y, c.z + Math.cos(b1) * R), cc); } };
    if (sh.type === 'circle') arc(o, sh.R, 0, 6.283);
    else if (sh.type === 'donut' || sh.type === 'wave') { arc(o, sh.R, 0, 6.283); arc(o, sh.type === 'wave' ? Math.max(0, sh.R - sh.W) : sh.inner, 0, 6.283); }
    else if (sh.type === 'sector') { const A2 = deg(sh.angle) / 2; arc(o, sh.R, sh.face - A2, sh.face + A2); for (const a of [sh.face - A2, sh.face + A2]) Ld(V(o.x, y, o.z), V(o.x + Math.sin(a) * sh.R, y, o.z + Math.cos(a) * sh.R), cc); }
    else if (sh.type === 'multi') sh.points.forEach(p => arc(p, sh.R, 0, 6.283));
    else if (sh.type === 'rect' || sh.type === 'line' || sh.type === 'cross') {
      const fs = sh.type === 'cross' ? [sh.face, sh.face + Math.PI / 2] : [sh.face];
      for (const f of fs) { const F = V(Math.sin(f), 0, Math.cos(f)), Rr = V(Math.cos(f), 0, -Math.sin(f)), L0 = sh.type === 'cross' ? -sh.R : 0, L1 = sh.type === 'cross' ? sh.R : sh.L;
        const c = [[-1, L0], [1, L0], [1, L1], [-1, L1]].map(([s, l]) => V(o.x + Rr.x * s * sh.W / 2 + F.x * l, y, o.z + Rr.z * s * sh.W / 2 + F.z * l)); for (let i = 0; i < 4; i++) Ld(c[i], c[(i + 1) % 4], cc); }
    } else if (sh.type === 'capsule') { Ld(V(sh.a.x, y, sh.a.z), V(sh.b.x, y, sh.b.z), cc); arc(sh.a, sh.R, 0, 6.283); arc(sh.b, sh.R, 0, 6.283); }
  }
  ES.clearAll = () => { while (enemies.length) { const en = enemies.pop(); if (en.shadow) en.shadow.t = en.shadow.life; if (en.bag) bagStars(en, false); en.root.destroy(); en.hpEl.remove(); } PROJ.length = 0; clearShots(); TELE.forEach(killTele); ORBS.forEach(o => { o.spr.t = o.spr.life; o.core.t = o.core.life; }); ORBS.length = 0; ITEMS.forEach(i => { i.e.destroy(); i.glow.t = i.glow.life; }); ITEMS.length = 0; ES.boss = null; };
  ES.projList = PROJ;
  // テスト用
  ES.clearNav = () => NAV.grid.clear(); ES.beginSkill = beginSkill; ES.bossDown = bossDown; ES.dropOrbs = dropOrbs; ES.setState = setState; ES.bagChoose = bagChoose;
  return ES;
}
