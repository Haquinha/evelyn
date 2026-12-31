// Masmorra com a Evelyn (roguelike por turnos, estilo Shattered Pixel)
(function () {
'use strict';
const GW = 32, GH = 32, VW = 9, D4 = [[1, 0], [-1, 0], [0, 1], [0, -1]];
const MOB = [{e: '🐀', hp: 6, d: [1, 3], xp: 3, n: 1}, {e: '🦇', hp: 5, d: [1, 4], xp: 4, n: 1}, {e: '🕷️', hp: 11, d: [2, 4], xp: 6, n: 2},
  {e: '💀', hp: 16, d: [3, 6], xp: 9, n: 3}, {e: '👹', hp: 30, d: [5, 9], xp: 16, n: 4}];
const ICO = {pot: '🧪', map: '📜', bomb: '💣', wep: '🗡️', arm: '🛡️'};
const SORTE = ['pot', 'pot', 'pot', 'map', 'bomb', 'bomb', 'wep', 'arm'];
let m, seen, vis, mobs, itens, P, E, prof, fim, modo, inv, cd, turnos, avisoHp, msgs = [], ultFala = 0, ligado = false, viagem = null, tmr = null, cv, ctx;
const rnd = (a, b) => a + Math.floor(Math.random() * (b - a + 1));
const dentro = (x, y) => x >= 0 && y >= 0 && x < GW && y < GH;
const cam = (x, y) => dentro(x, y) && m[y][x] > 0;
const ocupado = (x, y) => mobs.some(o => o.x === x && o.y === y) || (P.x === x && P.y === y) || (E.x === x && E.y === y);
const dm = (a, b) => Math.abs(a.x - b.x) + Math.abs(a.y - b.y);

function say(t) { msgs.push(t); if (msgs.length > 3) msgs.shift(); $('dgmsg').innerHTML = msgs.join('<br>'); }
function fala(t, forca) {
  const agora = Date.now(); if (!forca && agora - ultFala < 9000) return;
  ultFala = agora; evelynDiz('[evento] masmorra: ' + t);
}

function gerar() {
  m = Array.from({length: GH}, () => Array(GW).fill(0)); seen = m.map(r => r.map(() => 0)); mobs = []; itens = [];
  const S = [];
  for (let i = 0; i < 80 && S.length < 9; i++) {
    const w = rnd(4, 8), h = rnd(4, 7), x = rnd(1, GW - w - 2), y = rnd(1, GH - h - 2);
    if (S.some(s => x < s.x + s.w + 2 && x + w + 2 > s.x && y < s.y + s.h + 2 && y + h + 2 > s.y)) continue;
    S.push({x, y, w, h}); for (let j = y; j < y + h; j++) for (let k = x; k < x + w; k++) m[j][k] = 1;
  }
  if (S.length < 4) return gerar();
  const C = s => [s.x + (s.w >> 1), s.y + (s.h >> 1)];
  for (let i = 1; i < S.length; i++) {
    const a = C(S[i - 1]), b = C(S[i]);
    for (let k = Math.min(a[0], b[0]); k <= Math.max(a[0], b[0]); k++) m[a[1]][k] = 1;
    for (let j = Math.min(a[1], b[1]); j <= Math.max(a[1], b[1]); j++) m[j][b[0]] = 1;
  }
  const ini = C(S[0]), fimS = C(S[S.length - 1]);
  P.x = ini[0]; P.y = ini[1];
  const viz = D4.map(d => [P.x + d[0], P.y + d[1]]).find(c => cam(c[0], c[1])); E.x = viz[0]; E.y = viz[1];
  if (prof < 5) m[fimS[1]][fimS[0]] = 2;
  const livre = s => {
    for (let i = 0; i < 30; i++) {
      const x = s.x + rnd(0, s.w - 1), y = s.y + rnd(0, s.h - 1);
      if (m[y][x] === 1 && !ocupado(x, y) && !itens.some(t => t.x === x && t.y === y)) return [x, y];
    }
    return null;
  };
  for (let i = 1; i < S.length; i++) if (Math.random() < .65) { const p = livre(S[i]); if (p) itens.push({x: p[0], y: p[1], t: SORTE[rnd(0, SORTE.length - 1)]}); }
  const pool = MOB.filter(o => o.n <= prof && o.n >= prof - 2);
  for (let i = 0, n = 3 + Math.floor(prof * 1.5); i < n; i++) {
    const p = livre(S[rnd(1, S.length - 1)]), o = pool[rnd(0, pool.length - 1)];
    if (p && Math.abs(p[0] - P.x) + Math.abs(p[1] - P.y) > 6) mobs.push({x: p[0], y: p[1], hp: o.hp, mx: o.hp, d: o.d, e: o.e, xp: o.xp, wake: false});
  }
  if (prof === 5) { const p = livre(S[S.length - 1]); if (p) mobs.push({x: p[0], y: p[1], hp: 70, mx: 70, d: [6, 11], e: '🐉', xp: 60, boss: 1, wake: false}); }
}

function ve() {
  vis = m.map(r => r.map(() => 0));
  for (let dy = -7; dy <= 7; dy++) for (let dx = -7; dx <= 7; dx++) {
    if (dx * dx + dy * dy > 50) continue;
    const tx = P.x + dx, ty = P.y + dy; if (!dentro(tx, ty)) continue;
    const n = Math.max(Math.abs(dx), Math.abs(dy)); let ok = 1;
    for (let i = 1; i < n; i++) { if (m[P.y + Math.round(dy * i / n)][P.x + Math.round(dx * i / n)] === 0) { ok = 0; break; } }
    if (ok) { vis[ty][tx] = 1; seen[ty][tx] = 1; }
  }
}
function bfs(sx, sy) {
  const d = Array(GW * GH).fill(-1), q = [sy * GW + sx]; d[q[0]] = 0;
  for (let i = 0; i < q.length; i++) {
    const c = q[i], x = c % GW, y = (c / GW) | 0;
    for (const [dx, dy] of D4) { const nx = x + dx, ny = y + dy; if (!cam(nx, ny) || d[ny * GW + nx] >= 0) continue; d[ny * GW + nx] = d[c] + 1; q.push(ny * GW + nx); }
  }
  return d;
}
function passo(d, x, y, ign) {
  let b = null, bd = d[y * GW + x];
  for (const [dx, dy] of D4) {
    const nx = x + dx, ny = y + dy; if (!cam(nx, ny)) continue;
    if (mobs.some(o => o.x === nx && o.y === ny) || (!ign && ((P.x === nx && P.y === ny) || (E.x === nx && E.y === ny)))) continue;
    const v = d[ny * GW + nx]; if (v >= 0 && v < bd) { bd = v; b = [nx, ny]; }
  }
  return b;
}
function ataque(a, b) {
  if (Math.random() < .1) return 0;
  const d = Math.max(1, rnd(a.d[0], a.d[1]) + (a.bonus || 0) - (b.def || 0)); b.hp -= d; return d;
}
function pegar(x, y, q) {
  const i = itens.findIndex(t => t.x === x && t.y === y); if (i < 0) return;
  const t = itens.splice(i, 1)[0].t;
  if (t === 'wep') P.bonus++; else if (t === 'arm') P.def++; else inv[t]++;
  say((q === E ? 'Evelyn pegou ' : 'Voce pegou ') + ICO[t]);
}
function matar(o, porEv) {
  mobs.splice(mobs.indexOf(o), 1); P.xp += o.xp; say((porEv ? 'Evelyn derrotou ' : 'Voce derrotou ') + o.e);
  if (Math.random() < .18) itens.push({x: o.x, y: o.y, t: SORTE[rnd(0, SORTE.length - 1)]});
  while (P.xp >= P.lv * 12) { P.xp -= P.lv * 12; P.lv++; P.mx += 4; P.hp = Math.min(P.mx, P.hp + 6); P.bonus++; say('Nivel ' + P.lv + '!'); fala('o Luigi subiu para o nivel ' + P.lv); }
  if (o.boss) { fim = 'win'; fala('derrotamos o dragao e vencemos a masmorra', 1); } else if (o.n >= 4 || o.hp > 25) fala('derrotamos um monstro grande');
}
function apagou(q) {
  if (q === P) { fim = 'morte'; fala('o Luigi morreu na masmorra no andar ' + prof, 1); }
  else { E.hp = 0; E.caida = 30; say('Evelyn caiu!'); fala('eu caí no combate e preciso me recuperar'); }
}
function moveEv(st) { E.x = st[0]; E.y = st[1]; pegar(E.x, E.y, E); }

function iaEv() {
  if (E.caida) { if (--E.caida <= 0) { E.hp = Math.ceil(E.mx / 2); say('Evelyn se levantou!'); fala('levantei depois de cair'); } return; }
  const dP = bfs(P.x, P.y), dE = bfs(E.x, E.y), pd = dE[P.y * GW + P.x];
  if (E.hp < E.mx * .35 && inv.pot > 0) { inv.pot--; E.hp = Math.min(E.mx, E.hp + 10); say('Evelyn bebeu uma pocao'); return; }
  if (cd <= 0 && P.hp <= P.mx * .5 && pd >= 0 && pd <= 4) { P.hp = Math.min(P.mx, P.hp + 8); cd = 14; say('Evelyn te curou ✨'); fala('curei o Luigi porque ele estava ferido'); return; }
  const adj = mobs.filter(o => dm(o, E) === 1).sort((a, b) => a.hp - b.hp)[0];
  if (adj) { const r = ataque(E, adj); if (r) say('Evelyn acertou ' + adj.e + ' (-' + r + ')'); if (adj.hp <= 0) matar(adj, true); return; }
  if (modo === 'ficar') return;
  const raio = modo === 'ataca' ? 10 : 5, df = o => dE[o.y * GW + o.x];
  const alvo = mobs.filter(o => df(o) >= 0 && df(o) <= raio && (o.wake || vis[o.y][o.x])).sort((a, b) => df(a) - df(b))[0];
  if (alvo && (E.hp > E.mx * .4 || modo === 'ataca')) { const st = passo(bfs(alvo.x, alvo.y), E.x, E.y); if (st) moveEv(st); return; }
  if (modo === 'livre') {
    const it = itens.filter(t => seen[t.y][t.x] && dE[t.y * GW + t.x] >= 0 && dE[t.y * GW + t.x] <= 12).sort((a, b) => dE[a.y * GW + a.x] - dE[b.y * GW + b.x])[0];
    if (it) { const st = passo(bfs(it.x, it.y), E.x, E.y); if (st) { moveEv(st); return; } }
  }
  if (dP[E.y * GW + E.x] > (modo === 'livre' ? 6 : 2)) { const st = passo(dP, E.x, E.y); if (st) moveEv(st); }
}
function iaMobs() {
  const dP = bfs(P.x, P.y), dE = E.caida ? null : bfs(E.x, E.y);
  for (const o of mobs.slice()) {
    const a = dP[o.y * GW + o.x], b = dE ? dE[o.y * GW + o.x] : -1;
    if (!o.wake && ((a >= 0 && a <= 6) || (b >= 0 && b <= 4))) { o.wake = true; if (o.boss) fala('o dragao acordou', 1); }
    if (!o.wake) continue;
    const alvoE = dE && b >= 0 && (a < 0 || b < a), T = alvoE ? E : P, d = alvoE ? dE : dP, dist = alvoE ? b : a;
    if (dist === 1) {
      const r = ataque(o, T); if (r) say(o.e + (T === E ? ' atingiu a Evelyn (-' : ' te atingiu (-') + r + ')');
      if (T.hp <= 0) apagou(T);
    } else if (dist > 1) { const st = passo(d, o.x, o.y); if (st) { o.x = st[0]; o.y = st[1]; } }
  }
}
function turno() {
  turnos++; cd--;
  iaEv(); if (!fim) iaMobs();
  if (turnos % 8 === 0) { if (P.hp < P.mx && !fim) P.hp++; if (E.hp < E.mx && !E.caida) E.hp++; }
  if (P.hp <= P.mx * .3 && !avisoHp && !fim) { avisoHp = 1; fala('o Luigi esta com a vida muito baixa'); } else if (P.hp > P.mx * .6) avisoHp = 0;
  ve(); desenhar();
}
function descer() {
  prof++; P.hp = Math.min(P.mx, P.hp + 4); E.caida = 0; E.hp = Math.max(E.hp, Math.ceil(E.mx * .6));
  say('Voces desceram para o andar ' + prof); gerar(); ve(); desenhar(); fala('descemos para o andar ' + prof + (prof === 5 ? ', onde mora o chefao' : ''), 1);
}
function mover(dx, dy) {
  if (fim) return;
  const nx = P.x + dx, ny = P.y + dy; if (!cam(nx, ny)) return;
  const o = mobs.find(o => o.x === nx && o.y === ny);
  if (o) { const r = ataque(P, o); say(r ? 'Voce acertou ' + o.e + ' (-' + r + ')' : 'Voce errou'); o.wake = true; if (o.hp <= 0) matar(o); }
  else if (E.x === nx && E.y === ny) { E.x = P.x; E.y = P.y; P.x = nx; P.y = ny; }
  else { P.x = nx; P.y = ny; pegar(nx, ny, P); if (m[ny][nx] === 2) return descer(); }
  turno();
}
function usar(t) {
  if (fim || !inv[t]) return;
  if (t === 'pot') { if (P.hp >= P.mx) return say('Sua vida ja esta cheia'); P.hp = Math.min(P.mx, P.hp + 12); }
  else if (t === 'map') { for (let y = 0; y < GH; y++) for (let x = 0; x < GW; x++) if (m[y][x]) seen[y][x] = 1; say('O mapa foi revelado'); }
  else { let n = 0; for (const o of mobs.slice()) if (vis[o.y][o.x] && dm(o, P) <= 5) { o.hp -= 12; o.wake = true; n++; if (o.hp <= 0) matar(o); } say('Bomba! ' + n + ' inimigo(s) atingido(s)'); }
  inv[t]--; turno();
}

function barra() {
  $('dgbar').textContent = '❤️ ' + P.hp + '/' + P.mx + ' · Nv ' + P.lv + ' · Andar ' + prof + '/5 · 🧚 ' + (E.caida ? 'caída' : E.hp + '/' + E.mx);
  for (const t of ['pot', 'map', 'bomb']) $('dg' + t).lastChild.textContent = inv[t];
}
function desenhar() {
  const t = cv.width / VW, h = VW >> 1;
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, cv.width, cv.height);
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.font = (t * .68) + 'px serif';
  for (let vy = 0; vy < VW; vy++) for (let vx = 0; vx < VW; vx++) {
    const x = P.x - h + vx, y = P.y - h + vy; if (!dentro(x, y) || !seen[y][x]) continue;
    const v = vis[y][x], px = vx * t, py = vy * t;
    ctx.fillStyle = m[y][x] === 0 ? (v ? '#4a3d73' : '#2a2342') : (v ? '#2f2750' : '#1a1530'); ctx.fillRect(px, py, t - 1, t - 1);
    const em = ch => { ctx.globalAlpha = v ? 1 : .45; ctx.fillText(ch, px + t / 2, py + t / 2 + 2); ctx.globalAlpha = 1; };
    if (m[y][x] === 2) em('⬇️');
    const it = itens.find(i => i.x === x && i.y === y); if (it) em(ICO[it.t]);
    if (v) { const o = mobs.find(o => o.x === x && o.y === y); if (o) { em(o.e); ctx.fillStyle = '#f43f5e'; ctx.fillRect(px + 3, py + 2, (t - 6) * Math.max(0, o.hp) / o.mx, 3); } }
    if (E.x === x && E.y === y) em(E.caida ? '💤' : '🧚');
    if (P.x === x && P.y === y) em('🧙');
  }
  if (fim) { ctx.fillStyle = '#000b'; ctx.fillRect(0, cv.height / 2 - 30, cv.width, 60); ctx.fillStyle = '#fff'; ctx.font = 'bold 26px sans-serif'; ctx.fillText(fim === 'win' ? 'VITÓRIA! 🎉' : 'FIM DE JOGO 💀', cv.width / 2, cv.height / 2); }
  barra();
}

function viajar() {
  if (!viagem || fim || mobs.some(o => vis[o.y][o.x]) || (P.x === viagem.x && P.y === viagem.y)) { viagem = null; clearInterval(tmr); return; }
  const st = passo(bfs(viagem.x, viagem.y), P.x, P.y, true);
  if (!st) { viagem = null; clearInterval(tmr); return; }
  mover(st[0] - P.x, st[1] - P.y);
}
function ligar() {
  ligado = true; cv = $('dgc'); ctx = cv.getContext('2d');
  cv.addEventListener('click', ev => {
    if (fim) return;
    const r = cv.getBoundingClientRect(), t = r.width / VW;
    const x = P.x - (VW >> 1) + Math.floor((ev.clientX - r.left) / t), y = P.y - (VW >> 1) + Math.floor((ev.clientY - r.top) / t);
    if (!cam(x, y) || !seen[y][x]) return;
    if (Math.abs(x - P.x) + Math.abs(y - P.y) === 1) return mover(x - P.x, y - P.y);
    viagem = {x, y}; clearInterval(tmr); tmr = setInterval(viajar, 130);
  });
  for (const t of ['pot', 'map', 'bomb']) $('dg' + t).onclick = () => usar(t);
  $('dgwait').onclick = () => { if (!fim) turno(); };
  document.querySelectorAll('#dgcmd button').forEach(b => b.onclick = () => { const t = b.dataset.c; msg(t, 'eu'); window.dgComando(t); evelynDiz(t); });
  document.addEventListener('keydown', e => {
    if (jogo !== 'dungeon' || /INPUT|TEXTAREA/.test(e.target.tagName)) return;
    const k = {ArrowUp: [0, -1], w: [0, -1], ArrowDown: [0, 1], s: [0, 1], ArrowLeft: [-1, 0], a: [-1, 0], ArrowRight: [1, 0], d: [1, 0]}[e.key];
    if (k) { e.preventDefault(); viagem = null; mover(k[0], k[1]); } else if (e.key === ' ') { e.preventDefault(); if (!fim) turno(); }
  });
}
window.dgNovo = function () {
  P = {x: 0, y: 0, hp: 20, mx: 20, d: [2, 4], bonus: 0, def: 0, lv: 1, xp: 0};
  E = {x: 0, y: 0, hp: 24, mx: 24, d: [3, 5], def: 1, caida: 0};
  prof = 1; fim = null; modo = 'seguir'; inv = {pot: 1, map: 0, bomb: 0}; cd = 0; turnos = 0; avisoHp = 0; msgs = []; viagem = null;
  clearInterval(tmr); if (!ligado) ligar();
  $('dgmsg').innerHTML = ''; gerar(); ve(); desenhar();
  fala('comecamos uma masmorra nova, andar 1 de 5', 1);
};
window.dgContexto = function () {
  const vm = mobs.filter(o => vis[o.y][o.x]).map(o => o.e).join('');
  return 'Masmorra roguelike, andar ' + prof + ' de 5. Luigi: vida ' + P.hp + '/' + P.mx + ', nivel ' + P.lv + '. Voce (Evelyn): vida ' + E.hp + '/' + E.mx +
    (E.caida ? ' (caida)' : '') + ', modo ' + modo + '. Inimigos a vista: ' + (vm || 'nenhum') + '. Itens: ' + inv.pot + ' pocoes, ' + inv.map + ' mapas, ' + inv.bomb + ' bombas. Voce sabe curar o Luigi.';
};
window.dgComando = function (t) {
  t = t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  if (/fica|espera|aguarda/.test(t)) modo = 'ficar';
  else if (/ataca|luta|mata/.test(t)) modo = 'ataca';
  else if (/livre|explora|vontade|sozinha/.test(t)) modo = 'livre';
  else if (/segue|vem|perto|junto/.test(t)) modo = 'seguir';
  else if (/cura|ajuda|heal/.test(t)) {
    if (cd <= 0 && P.hp < P.mx && !E.caida) { P.hp = Math.min(P.mx, P.hp + 8); cd = 14; say('Evelyn te curou ✨'); } else say('Evelyn ainda nao consegue curar');
  }
  if (cv) barra();
};
})();
