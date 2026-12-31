// Sabá das Sombras v3 - movimento livre, vidas separadas, falas pela IA, chat e sprites da imagem
(function () {
const W = 160, H = 240, S = 2, CW = 44, CH = 60, g = id => document.getElementById(id);
const NOMES = {evelyn:'Evelyn', morgana:'Morgana', luigi:'Luigi'};
const COR = {evelyn:'#c084fc', morgana:'#ef4444', luigi:'#4ade80'};
const LUZ = {evelyn:'#f3e8ff', morgana:'#fecaca', luigi:'#dcfce7'};
const IDX = {evelyn:0, morgana:1, luigi:2};
const pick = a => a[Math.random() * a.length | 0];
let box, wrap, cv, ctx, hud, cn, log, inp, raf = 0, st = 'off', ult = 0, chatAntes = '';
let pl = [], inim = [], tiros = [], etiros = [], part = [], boss = null, alvo = null;
let pts = 0, onda = 1, vmax = 4, dir = 1, acc = 0, fr = 0, tEn = 1, tot = 1, T = 0, tFim = 0, abates = 0, avisoBoss = 0;
let cenaL = [], cenaI = 0, cenaDepois = null, cenaT = 0;
const keys = {}, bol = {}, fila = {evelyn:{busy:0, ult:-99}, morgana:{busy:0, ult:-99}};

// ---------- sprites ----------
const sheet = new Image(); let sheetOk = false;
sheet.onload = () => { sheetOk = true; }; sheet.src = '/bruxas.png';
function spr(rows, pal) {
  const c = document.createElement('canvas'); c.width = rows[0].length; c.height = rows.length;
  const x = c.getContext('2d');
  rows.forEach((r, y) => [...r].forEach((ch, i) => { if (pal[ch]) { x.fillStyle = pal[ch]; x.fillRect(i, y, 1, 1); } }));
  return c;
}
// plano B (só aparece se o bruxas.png não estiver na pasta)
const LONG = ["......TT....",".....TTT....","....TTTT....","....BBBB....","..TTTTTTTT..","...HHHHHH...","..HHSSSSHH..","..HHSESEHH..","..HHSSSSHH..","..HHDDDDHH..","..hHDDDDHh..","..HHDDDDHH..","..hH.DD.Hh..","..HH....HH.."];
const SHORT = ["......TT....",".....TTT....","....TTTT....","....BBBB....","..TTTTTTTT..","..HHHHHHHH..",".HHHSSSSHHH.",".HHHSESEHHH.",".HHHSSSSHHH.",".HHhDDDDhHH.",".HhDDDDDDhH.",".HHDDDDDDHH.","..hDDDDDDh..","..DDDDDDDD.."];
const PAL = {
  evelyn:{T:'#4a2a85',B:'#c084fc',H:'#9b4de0',h:'#6d2bb5',S:'#ead2c0',E:'#f3e8ff',D:'#34205e'},
  morgana:{T:'#5a1c2e',B:'#ef4444',H:'#2e2e3b',h:'#17171f',S:'#e6cdbd',E:'#fecaca',D:'#431526'},
  luigi:{T:'#1d4d33',B:'#4ade80',H:'#d6293a',h:'#9e1a2a',S:'#ead2c0',E:'#dcfce7',D:'#14402a'}};
const FALL = {evelyn:spr(LONG, PAL.evelyn), morgana:spr(LONG, PAL.morgana), luigi:spr(SHORT, PAL.luigi)};

const BAT = [["#...#.#...#","##.#####.##","##e#####e##",".#.#####.#.","...#.#.#..."],["...#...#...","..#######..",".#e#####e#.","##.#####.##","#...#.#...#"]];
const SKULL = [["..#######..",".#########.",".##e###e##.",".#########.","..###.###..","...#.#.#...","...#.#.#..."],["..#######..",".#########.",".##e###e##.",".#########.","..###.###..","...#.#.#...","..#.#.#.#.."]];
const WRAITH = [["...#####...","..#######..",".#########.",".#e#####e#.",".#########.",".#########.",".#########.",".#.#####.#."],["...#####...","..#######..",".#########.",".#e#####e#.",".#########.",".#########.",".#########.","..#.###.#.."]];
const TIPOS = {
  bat:{f:BAT, c:'#8f7bb5', e:'#fbbf24', p:10},
  skull:{f:SKULL, c:'#e8dfd0', e:'#0b0813', p:20},
  wraith:{f:WRAITH, c:'#7dd3fc', e:'#0b0813', p:30}};
for (const k in TIPOS) { const t = TIPOS[k]; t.img = t.f.map(f => spr(f, {'#':t.c, e:t.e})); }
const LINHAS = ['wraith','bat','skull','skull'];
const DIG = {'0':"111101101101111", '1':"010110010010111"};
const MEIA = ["...h.........c.c","..hh.........c.c",".hhh.....ccccccc",".hh.....########","hhh....#########","hh.....#########","hh....##########","h.....###kkkkkk#","h.....###kekkkk#","......###kkkkkk#",".....###########",".....######kk###","......##########"];
const MAND = [["......#w#w#w#w#w",".......w.w.w.w.w",".......w.w.w.w.w","................"],["......#w#w#w#w#w",".......w.w.w.w.w","........w.w.w.w.","........w.w.w.w."]];
const espelha = m => m.map(r => r + [...r].reverse().join(''));
const BOSSIMG = MAND.map(j => spr(espelha(MEIA.concat(j)), {'#':'#cfc6d8',h:'#5b3b99',c:'#fbbf24',k:'#0b0813',e:'#ff3b3b',w:'#f5efe6'}));

// ---------- história (cenas fixas) ----------
const INTRO = [['ato','ATO I','A noite apaga'],
  ['evelyn','A lua apagou de novo… e dessa vez foi a torre que acendeu.'],
  ['morgana','Os monstros vêm de lá. Alguém quebrou o selo do Devorador de Luas.'],
  ['luigi','Então eu mantenho o código do feitiço rodando e vocês abrem caminho.'],
  ['evelyn','Combinado! Nós três contra a noite inteira. 💜'],
  ['morgana','Que venham. Eu estou com fome de briga.']];
const MEIO = [['ato','ATO II','O chão treme'],
  ['morgana','Eles estão recuando. Isso não é medo… é espaço pra algo maior.'],
  ['evelyn','O chão tá tremendo! Ele tá acordando!'],
  ['luigi','Mais uma onda e a gente chega até ele. Segurem a linha.']];
const CHEFE = [['ato','ATO III','O Devorador de Luas'],
  ['morgana','É ele. O selo está rachando bem na testa dele.'],
  ['evelyn','Ele é enorme! Tá, respira. Todo mundo atirando junto!'],
  ['luigi','Eu cubro o código. Mirem na coroa.']];
const FINAL = [['evelyn','Ele caiu! Olha, a lua tá voltando!'],
  ['morgana','Hm. Nada mal pra uma noite de trabalho.'],
  ['luigi','Selo restaurado. Compilou de primeira.'],
  ['evelyn','Mesmo coven, mesma noite. Até a próxima! 💜'],
  ['fim','FIM','As três bruxas selaram o Devorador de Luas e a noite voltou a ser só noite.']];

// ---------- falas geradas pela IA (com plano B se a IA estiver fora do ar) ----------
const FB = {
  evelyn:{kill:["Toma essa! 💜","Mais um pro caldeirão!"], hit:["Ai! Isso doeu!","Ei! Quem foi?!"], low:["Gente, tô quase caindo!"], ko:["Eu caí... me levantem!"],
    wave:["Onda derrubada! Bora!"], chefe:["Ele é enorme!"], vitoria:["A gente conseguiu! 💜"], derrota:["A gente volta mais forte..."], chat:["Hehe, tô te ouvindo! 💜","Fala depois, tô ocupada!"]},
  morgana:{kill:["Patético.","Caiam. Todos."], hit:["Hm. Vão pagar por isso."], low:["Não vou cair aqui."], ko:["Isso... não era pra acontecer."],
    wave:["Fácil. Próxima."], chefe:["Finalmente algo interessante."], vitoria:["Hm. Nada mal."], derrota:["Isso não termina aqui."], chat:["Hm. Estou ouvindo.","Depois. Agora eu luto."]}};
const ctxto = () => 'Sabá das Sombras. ' + (boss ? 'Luta final contra o chefe, o Devorador de Luas' : 'Onda ' + Math.min(onda, 3) + ' de 3') + '. Pontos: ' + pts + '. Vidas: ' + pl.map(p => NOMES[p.id] + ' ' + (p.ko ? 'caída' : p.v)).join(', ') + '.';

function voz(id, txt, forcar) {
  if (typeof vozLigada === 'undefined' || !vozLigada || !('speechSynthesis' in window)) return;
  if (forcar) speechSynthesis.cancel(); else if (speechSynthesis.speaking) return;
  const u = new SpeechSynthesisUtterance(txt.replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu, ''));
  u.lang = 'pt-BR'; u.rate = 1.05; u.pitch = id === 'morgana' ? .85 : 1.15; speechSynthesis.speak(u);
}
function logAdd(id, txt) {
  const d = document.createElement('div'), b = document.createElement('b');
  b.style.color = COR[id]; b.textContent = NOMES[id] + ': '; d.append(b, document.createTextNode(txt));
  log.appendChild(d); log.scrollTop = log.scrollHeight;
}
function mostra(id, txt) {
  const b = bol[id]; b.el.textContent = txt; b.ate = T + 3 + txt.length * .05; logAdd(id, txt); voz(id, txt);
}
async function fala(id, msg, kind) {
  const f = fila[id], forte = ['start','chefe','vitoria','derrota','ko','chat'].includes(kind);
  if (st === 'off' || (!forte && (f.busy || T - f.ult < 6))) return;
  f.busy++; f.ult = T; let txt = null;
  try {
    const r = await fetch('/api/saba', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({quem:id, mensagem:msg, contexto:ctxto()})});
    txt = (await r.json()).resposta;
  } catch (e) {}
  f.busy--;
  if (st === 'off') return;
  mostra(id, txt || pick(FB[id][kind] || FB[id].chat));
}
function evento(kind, suj) {
  const al = ['evelyn','morgana'].filter(i => !pl.find(p => p.id === i).ko);
  const base = {kill:'Vocês estão derrubando muitos monstros.', wave:'A onda ' + onda + ' foi derrotada.', chefe:'O chefe final, o Devorador de Luas, apareceu.',
    vitoria:'Vocês derrotaram o chefe e salvaram a lua!', derrota:'Todas as bruxas caíram. Fim de jogo.', start:'A missão começou: vocês três vão defender a lua dos monstros. Abra a batalha com uma frase.'};
  let quem = (kind === 'kill' || kind === 'wave') ? (al.length ? [pick(al)] : []) : al, txt = base[kind];
  if (kind === 'hit' || kind === 'low' || kind === 'ko') {
    if (suj === 'luigi' || kind !== 'low' && suj !== 'evelyn' && suj !== 'morgana') {
      quem = al.length ? [pick(al)] : []; txt = 'Luigi ' + (kind === 'ko' ? 'caiu, sem vidas.' : 'foi atingida e perdeu uma vida.');
    } else { quem = [suj]; txt = {hit:'Você foi atingida e perdeu uma vida.', low:'Você está com só 1 vida!', ko:'Você caiu: ficou sem vidas.'}[kind]; }
  }
  quem.forEach((q, i) => setTimeout(() => fala(q, 'Evento: ' + txt + ' Reaja em uma frase curta, no seu jeito.', kind), i * 900));
}

// ---------- cenas ----------
function cena(lista, depois) { st = 'cena'; cenaL = lista; cenaI = 0; cenaDepois = depois; mostraCena(); }
function mostraCena() {
  const e = cenaL[cenaI]; cenaT = Date.now(); cn.style.display = 'flex';
  if (e[0] === 'ato' || e[0] === 'fim') {
    const f = e[0] === 'fim'; cn.className = 'sb-c sb-mid';
    cn.innerHTML = '<div class="sb-t1">' + e[1] + '</div><div class="sb-t2">' + e[2] + (f ? ' Pontos: ' + pts + '.' : '') + '</div><div class="sb-d">' + (f ? 'Toque para jogar de novo' : 'Toque para continuar') + '</div>';
  } else {
    const c = COR[e[0]]; cn.className = 'sb-c';
    cn.innerHTML = '<div class="sb-x" style="border-color:' + c + '"><b style="color:' + c + '">' + NOMES[e[0]] + '</b><br>' + e[1] + '<div class="sb-d">toque para continuar</div></div>';
    if (e[0] !== 'luigi') voz(e[0], e[1], true);
  }
}
function avancaCena() {
  if (st !== 'cena' || Date.now() - cenaT < 350) return;
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  if (++cenaI >= cenaL.length) { cn.style.display = 'none'; const f = cenaDepois; cenaDepois = null; if (f) f(); } else mostraCena();
}

// ---------- cenário ----------
const estrelas = Array.from({length:42}, () => ({x:Math.random()*W|0, y:Math.random()*150|0, f:Math.random()*6}));
const torres = [[4,14,26],[22,10,18],[40,16,32],[62,8,14],[96,10,20],[112,18,34],[136,12,22],[150,8,16]];
function fundo(t) {
  ctx.fillStyle = '#0b0813'; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = '#1c1530'; ctx.beginPath(); ctx.arc(118, 46, 17, 0, 7); ctx.fill();
  ctx.fillStyle = '#2a2044'; ctx.beginPath(); ctx.arc(114, 43, 12, 0, 7); ctx.fill();
  estrelas.forEach(s => { ctx.fillStyle = (Math.sin(t*2 + s.f) > .3) ? '#e8dfd0' : '#4a3f66'; ctx.fillRect(s.x, s.y, 1, 1); });
  ctx.fillStyle = '#05030a';
  torres.forEach(([x, w, h]) => {
    ctx.fillRect(x, H-h, w, h); ctx.fillRect(x + (w>>1) - 1, H-h-7, 2, 7);
    ctx.fillStyle = '#5b3b99'; ctx.fillRect(x+3, H-h+5, 1, 2); if (w > 12) ctx.fillRect(x+w-5, H-h+11, 1, 2); ctx.fillStyle = '#05030a';
  });
  ctx.fillRect(0, H-8, W, 8);
}

// ---------- fluxo ----------
function hudUp() {
  if (!hud) return;
  const hs = pl.map(p => '<span style="color:' + COR[p.id] + '">' + NOMES[p.id] + '</span> ' + (p.ko ? '✖' : '♥'.repeat(p.v))).join(' · ');
  hud.innerHTML = 'Pontos <b>' + pts + '</b> · ' + (boss ? '<b>Chefe</b>' : 'Onda <b>' + Math.min(onda, 3) + '/3</b>') + '<br><span style="font-size:12px">' + hs + '</span>';
}
function novaOnda() {
  inim = []; dir = 1; acc = 0; const lin = onda < 2 ? 3 : 4;
  for (let r = 0; r < lin; r++) for (let c = 0; c < 6; c++) { const t = LINHAS[r]; inim.push({x:32 + c*17, y:24 + r*14, c, t, p:TIPOS[t].p}); }
  tot = inim.length; etiros = [];
}
function comecarOnda(n) { onda = n; boss = null; novaOnda(); st = 'jogo'; hudUp(); }
function comecarChefe() { boss = {x:64, y:22, hp:90, max:90, d:1, cd:1.5, w:32, h:17}; inim = []; etiros = []; tiros = []; st = 'jogo'; hudUp(); evento('chefe'); }
function iniciar(intro) {
  const dif = +(g('dif') || {value:2}).value;
  vmax = {1:5, 2:4, 3:3}[dif] || 4; pts = 0; onda = 1; tiros = []; etiros = []; part = []; inim = []; boss = null; abates = 0; avisoBoss = 0; alvo = null;
  pl = [['evelyn',34,H-70],['luigi',80,H-40],['morgana',126,H-70]].map(([id, x, y]) => ({id, x, y, cd:Math.random()*.4, inv:0, v:vmax, ko:false, h:id === 'luigi', ai:{t:0, tx:x, ty:y}}));
  hudUp(); log.innerHTML = '';
  const s = g('status'); if (s) s.textContent = 'Arraste o dedo para mover e fale com elas no chat.';
  evento('start');
  if (intro) cena(INTRO, () => comecarOnda(1)); else comecarOnda(1);
}
function boom(x, y, c, n) { for (let i = 0; i < (n || 9); i++) part.push({x, y, vx:(Math.random()-.5)*80, vy:(Math.random()-.5)*80, t:.5, c}); }
function fim() { st = 'fim'; tFim = T; const s = g('status'); if (s) s.textContent = 'As luzes se apagaram. Toque no jogo para tentar de novo.'; evento('derrota'); }
function vitoria() { pts += 500; boom(boss.x+16, boss.y+8, '#fbbf24', 40); boss = null; etiros = []; tiros = []; hudUp(); evento('vitoria'); cena(FINAL, () => iniciar(true)); }
function fimOnda() {
  pts += 50*onda; etiros = []; tiros = [];
  pl.forEach(p => { if (p.ko) { p.ko = false; p.v = 2; p.inv = 1.5; } else if (p.v < vmax) p.v++; });
  hudUp(); evento('wave');
  if (onda === 1) comecarOnda(2); else if (onda === 2) cena(MEIO, () => comecarOnda(3)); else cena(CHEFE, comecarChefe);
}
function machuca(b) {
  if (b.ko || b.inv > 0) return;
  b.v--; b.inv = 1.4; boom(b.x, b.y, COR[b.id]); hudUp();
  if (b.v <= 0) { b.ko = true; evento('ko', b.id); } else { evento('hit', b.id); if (b.v === 1 && !b.h) evento('low', b.id); }
}

// ---------- movimento e tiro ----------
const cxe = e => e.x + (e.w || 11) / 2;
const bate = (t, e) => t.x >= e.x-1 && t.x <= e.x+(e.w||11)+1 && t.y < e.y+(e.h||8) && t.y+6 > e.y;
function atira(b) { tiros.push({x:b.x, y:b.y-12, id:b.id}); b.cd = b.h ? .34 : .5; }
function humana(b, dt) {
  let mx = 0, my = 0;
  if (keys.ArrowLeft || keys.a) mx--; if (keys.ArrowRight || keys.d) mx++; if (keys.ArrowUp || keys.w) my--; if (keys.ArrowDown || keys.s) my++;
  if (mx || my) alvo = null;
  else if (alvo) { const dx = alvo.x-b.x, dy = alvo.y-b.y, d = Math.hypot(dx, dy); if (d > 1.5) { const k = Math.min(1, d/6); mx = dx/d*k; my = dy/d*k; } }
  b.x += mx*100*dt; b.y += my*100*dt;
  if (b.cd <= 0 && (inim.length || boss)) atira(b);
}
function ia(b, dt) {
  const a = b.ai; a.t -= dt;
  if (a.t <= 0) {
    a.t = 1.5 + Math.random()*2; const alvos = boss ? [boss] : inim, e = alvos.length ? pick(alvos) : null;
    a.tx = e ? cxe(e) + (Math.random()-.5)*10 : 20 + Math.random()*120; a.ty = H*.4 + Math.random()*(H*.55-20);
  }
  const dx = a.tx-b.x, dy = a.ty-b.y, d = Math.hypot(dx, dy) || 1;
  let vx = dx/d*Math.min(1, d/8), vy = dy/d*Math.min(1, d/8);
  for (const t of etiros) { const ex = t.x-b.x, ey = t.y-b.y; if (ey > -40 && ey < 8 && Math.abs(ex) < 12) vx += (ex < 0 ? 1 : -1)*2.2; }
  for (const o of pl) { if (o === b || o.ko) continue; const ox = b.x-o.x, oy = b.y-o.y, od = Math.hypot(ox, oy) || 1; if (od < 28) { vx += ox/od*(28-od)/10; vy += oy/od*(28-od)/10; } }
  const m = Math.hypot(vx, vy) || 1, k = Math.min(1, m); b.x += vx/m*k*80*dt; b.y += vy/m*k*80*dt;
  if (b.cd <= 0) for (const e of (boss ? [boss] : inim)) if (e.y < b.y && Math.abs(cxe(e)-b.x) < 9) { atira(b); break; }
}
function atualiza(dt) {
  T += dt;
  pl.forEach(b => { b.cd -= dt; b.inv -= dt; if (!b.ko) (b.h ? humana : ia)(b, dt); });
  for (let i = 0; i < pl.length; i++) for (let j = i+1; j < pl.length; j++) {   // elas não colidem: se encostam, se afastam
    const p = pl[i], q = pl[j]; if (p.ko || q.ko) continue;
    const dx = q.x-p.x, dy = q.y-p.y, d = Math.hypot(dx, dy) || .01;
    if (d < 18) { const k = (18-d)/2/d; p.x -= dx*k; p.y -= dy*k; q.x += dx*k; q.y += dy*k; }
  }
  pl.forEach(b => { b.x = Math.max(8, Math.min(W-8, b.x)); b.y = Math.max(40, Math.min(H-14, b.y)); });
  if (boss) {
    const f2 = boss.hp < boss.max/2;
    boss.x += boss.d * (f2 ? 42 : 28) * dt;
    if (boss.x < 4) { boss.x = 4; boss.d = 1; } if (boss.x > W-36) { boss.x = W-36; boss.d = -1; }
    boss.cd -= dt;
    if (boss.cd <= 0) {
      boss.cd = f2 ? .9 : 1.4; const n = f2 ? 5 : 3;
      for (let i = 0; i < n; i++) { const a = (i-(n-1)/2)*.38; etiros.push({x:boss.x+16, y:boss.y+16, vx:Math.sin(a)*60, vy:Math.cos(a)*58, c:'#ff5a5a'}); }
    }
  } else if (inim.length) {
    acc += dt; const iv = Math.max(.05, (.55 - onda*.03) * (.2 + .8*inim.length/tot));
    if (acc >= iv) {
      acc = 0; fr ^= 1; let mn = 1e9, mx = -1e9; inim.forEach(e => { mn = Math.min(mn, e.x); mx = Math.max(mx, e.x); });
      if ((dir > 0 && mx+3 > W-14) || (dir < 0 && mn-3 < 3)) { inim.forEach(e => e.y += 6); dir = -dir; } else inim.forEach(e => e.x += 3*dir);
    }
    tEn -= dt;
    if (tEn <= 0) {
      tEn = Math.max(.3, 1.1 - onda*.08) * (.5 + Math.random());
      const base = {}; inim.forEach(e => { if (!base[e.c] || e.y > base[e.c].y) base[e.c] = e; });
      const e = pick(Object.values(base)); etiros.push({x:e.x+5, y:e.y+8});
    }
  }
  etiros.forEach(t => { t.y += (t.vy || (55 + onda*4)) * dt; t.x += (t.vx || 0) * dt; });
  tiros.forEach(t => t.y -= 140*dt);
  for (const t of tiros) {
    for (const e of inim) if (!t.morto && bate(t, e)) { t.morto = 1; e.morto = 1; pts += e.p; boom(e.x+5, e.y+4, COR[t.id]); if (++abates % 10 === 0) evento('kill'); }
    if (boss && !t.morto && bate(t, boss)) { t.morto = 1; boss.hp--; pts += 2; boom(t.x, t.y, COR[t.id], 2); }
  }
  inim = inim.filter(e => !e.morto); tiros = tiros.filter(t => !t.morto && t.y > -8);
  for (const b of pl) {
    if (b.ko) continue;
    for (const t of etiros) if (!t.morto && t.x >= b.x-5 && t.x <= b.x+5 && t.y+5 > b.y-7 && t.y < b.y+8) { t.morto = 1; machuca(b); }
    for (const e of (boss ? inim.concat([boss]) : inim)) if (b.x+5 > e.x && b.x-5 < e.x+(e.w||11) && b.y+7 > e.y && b.y-7 < e.y+(e.h||8)) machuca(b);
  }
  etiros = etiros.filter(t => !t.morto && t.y < H && t.x > -4 && t.x < W+4);
  part.forEach(p => { p.x += p.vx*dt; p.y += p.vy*dt; p.t -= dt; }); part = part.filter(p => p.t > 0);
  if (boss && !avisoBoss && boss.hp <= boss.max/2) { avisoBoss = 1; evento('chefe'); }
  hudUp();
  if (pl.every(p => p.ko) || (!boss && inim.some(e => e.y+8 >= H-36))) { fim(); return; }
  if (boss && boss.hp <= 0) { vitoria(); return; }
  if (!boss && !inim.length) fimOnda();
}

// ---------- desenho ----------
function glifo(ch, x, y, cor) { const d = DIG[ch]; ctx.fillStyle = cor; for (let i = 0; i < 15; i++) if (d[i] === '1') ctx.fillRect(x + i%3, y + (i/3|0), 1, 1); }
function desenha() {
  ctx.setTransform(S, 0, 0, S, 0, 0); ctx.imageSmoothingEnabled = false;
  fundo(T);
  inim.forEach(e => ctx.drawImage(TIPOS[e.t].img[fr], e.x|0, e.y|0));
  if (boss) {
    ctx.drawImage(BOSSIMG[(T*3|0) % 2], boss.x|0, boss.y|0);
    ctx.fillStyle = '#3a2f5c'; ctx.fillRect(2, 2, W-4, 4); ctx.fillStyle = '#ef4444'; ctx.fillRect(3, 3, (W-6) * Math.max(boss.hp, 0) / boss.max, 2);
  }
  tiros.forEach(t => {
    const x = t.x|0, y = t.y|0;
    if (t.id === 'evelyn') { ctx.fillStyle = COR.evelyn; ctx.fillRect(x-1, y, 2, 6); ctx.fillStyle = LUZ.evelyn; ctx.fillRect(x-1, y+1, 1, 3); }
    else if (t.id === 'morgana') { ctx.fillStyle = COR.morgana; ctx.fillRect(x, y, 1, 5); ctx.fillRect(x-1, y+1, 3, 3); ctx.fillStyle = LUZ.morgana; ctx.fillRect(x, y+2, 1, 1); }
    else glifo((y/6|0) % 2 ? '1' : '0', x-1, y, COR.luigi);
  });
  etiros.forEach(t => { const x = t.x|0, y = t.y|0; ctx.fillStyle = t.c || '#e8dfd0'; ctx.fillRect(x, y, 1, 6); ctx.fillRect(x-1, y+1, 3, 1); });
  pl.forEach(b => {
    if (b.inv > 0 && !b.ko && ((T*14|0) % 2)) return;
    ctx.globalAlpha = b.ko ? .3 : 1;
    if (sheetOk) ctx.drawImage(sheet, IDX[b.id]*CW, 0, CW, CH, (b.x-11)|0, (b.y-15)|0, 22, 30);
    else ctx.drawImage(FALL[b.id], (b.x-6)|0, (b.y-7)|0);
    ctx.globalAlpha = 1;
    if (b.h && !b.ko) { ctx.fillStyle = COR.luigi; ctx.fillRect((b.x-3)|0, (b.y-19)|0, 6, 1); }
  });
  part.forEach(p => { ctx.fillStyle = p.c; ctx.fillRect(p.x|0, p.y|0, 1, 1); });
  if (st === 'fim') {
    ctx.fillStyle = 'rgba(11,8,19,.8)'; ctx.fillRect(0, 85, W, 62);
    ctx.fillStyle = '#e8dfd0'; ctx.textAlign = 'center'; ctx.font = 'bold 11px Georgia, serif'; ctx.fillText('As luzes se apagaram', W/2, 108);
    ctx.font = '8px Georgia, serif'; ctx.fillStyle = '#9a8fb0';
    ctx.fillText((boss ? 'Chefe final' : 'Onda ' + Math.min(onda, 3) + '/3') + ' · ' + pts + ' pontos', W/2, 123); ctx.fillText('Toque para tentar de novo', W/2, 137);
  }
  const cw = cv.clientWidth, s = cw / W;
  ['evelyn','morgana'].forEach(id => {
    const b = bol[id], w = pl.find(p => p.id === id), vis = w && (st === 'jogo' || st === 'fim') && T < b.ate;
    b.el.style.opacity = vis ? 1 : 0;
    if (vis) { b.el.style.left = Math.max(65, Math.min(cw-65, w.x*s)) + 'px'; b.el.style.top = Math.max(30, (w.y-17)*s) + 'px'; }
  });
}
function loop(ts) {
  if (st === 'off') return;
  const dt = Math.min(.05, (ts - ult)/1000 || 0); ult = ts;
  if (st === 'jogo') atualiza(dt); else T += dt;
  desenha(); raf = requestAnimationFrame(loop);
}

// ---------- controles e chat ----------
function setAlvo(e) { const r = cv.getBoundingClientRect(); alvo = {x:(e.clientX - r.left)/r.width*W, y:(e.clientY - r.top)/r.height*H - 22}; }
function aoApertar(e) { if (st === 'fim' && T - tFim > .8) { iniciar(false); return; } setAlvo(e); }
function aoMover(e) { if (e.buttons || e.pointerType === 'touch') setAlvo(e); }
function digitando() { const a = document.activeElement; return a && (a.tagName === 'INPUT' || a.tagName === 'SELECT'); }
function kd(e) {
  if (digitando()) return;
  if (st === 'cena' && (e.key === ' ' || e.key === 'Enter')) { avancaCena(); return; }
  keys[e.key] = 1; if (e.key.startsWith('Arrow')) e.preventDefault();
}
function ku(e) { delete keys[e.key]; }
function enviaChat(e) {
  e.preventDefault(); const t = inp.value.trim(); if (!t) return; inp.value = ''; logAdd('luigi', t);
  const l = t.toLowerCase(); let q = [];
  if (l.includes('evelyn')) q.push('evelyn'); if (l.includes('morgana')) q.push('morgana'); if (!q.length) q = ['evelyn','morgana'];
  q.forEach((id, i) => setTimeout(() => fala(id, 'Luigi diz: ' + t, 'chat'), i*800));
}

function montar() {
  const css = document.createElement('style');
  css.textContent = ".sb-w{position:relative;display:inline-block}.sb-b{position:absolute;transform:translate(-50%,-100%);max-width:130px;padding:3px 7px;border-radius:9px;background:rgba(20,16,31,.93);border:1px solid;font:11px/1.25 Georgia,serif;color:#f1ecff;text-align:center;opacity:0;transition:opacity .2s;pointer-events:none}"
    + ".sb-c{position:absolute;inset:0;display:none;flex-direction:column;justify-content:flex-end;background:linear-gradient(transparent 35%,rgba(11,8,19,.92));border-radius:6px;cursor:pointer}"
    + ".sb-c.sb-mid{justify-content:center;align-items:center;text-align:center;background:rgba(11,8,19,.9);gap:8px;padding:16px}"
    + ".sb-x{margin:10px;padding:8px 10px;border:1px solid;border-radius:8px;background:rgba(20,16,31,.95);font:13px/1.35 Georgia,serif;color:#f1ecff;text-align:left}"
    + ".sb-t1{font:38px 'Pirata One',Georgia,serif;color:#e8dfd0}.sb-t2{font:13px/1.4 Georgia,serif;color:#b8aed0}"
    + ".sb-d{margin-top:6px;font:10px Georgia,serif;color:#8f86ad;text-align:right}.sb-mid .sb-d{text-align:center}";
  document.head.appendChild(css);
  const lk = document.createElement('link'); lk.rel = 'stylesheet'; lk.href = 'https://fonts.googleapis.com/css2?family=Pirata+One&display=swap'; document.head.appendChild(lk);
  box = document.createElement('div'); box.style.cssText = 'text-align:center';
  hud = document.createElement('div'); hud.style.cssText = 'margin-bottom:6px;font-size:15px;line-height:1.35';
  wrap = document.createElement('div'); wrap.className = 'sb-w';
  cv = document.createElement('canvas'); cv.width = W*S; cv.height = H*S;
  cv.style.cssText = 'display:block;width:min(94vw,340px);height:auto;image-rendering:pixelated;border:1px solid #3a2f5c;border-radius:6px;touch-action:none;background:#0b0813';
  ctx = cv.getContext('2d');
  cv.addEventListener('pointerdown', aoApertar); cv.addEventListener('pointermove', aoMover);
  cn = document.createElement('div'); cn.className = 'sb-c'; cn.addEventListener('pointerdown', avancaCena);
  wrap.appendChild(cv);
  ['evelyn','morgana'].forEach(id => { const el = document.createElement('div'); el.className = 'sb-b'; el.style.borderColor = COR[id]; wrap.appendChild(el); bol[id] = {el, ate:0}; });
  wrap.appendChild(cn);
  const ch = document.createElement('div'); ch.style.cssText = 'width:min(94vw,340px);margin:8px auto 0;text-align:left';
  log = document.createElement('div'); log.style.cssText = 'height:92px;overflow-y:auto;font:12px/1.35 system-ui,sans-serif;background:#201a33;border-radius:10px;padding:6px 8px;color:#f1ecff';
  const f = document.createElement('form'); f.style.cssText = 'display:flex;gap:6px;margin-top:6px'; f.onsubmit = enviaChat;
  inp = document.createElement('input'); inp.placeholder = 'Fale com a Evelyn e a Morgana...'; inp.autocomplete = 'off';
  inp.style.cssText = 'flex:1;min-width:0;font:inherit;border-radius:10px;border:1px solid #3a2f5c;background:#201a33;color:#f1ecff;padding:9px 11px';
  const bt = document.createElement('button'); bt.textContent = 'Enviar'; bt.style.cssText = 'font:inherit;border-radius:10px;border:0;background:#a78bfa;color:#14101f;font-weight:600;padding:9px 12px';
  f.append(inp, bt); ch.append(log, f); box.append(hud, wrap, ch); g('saba').appendChild(box);
}
window.sabaAtivar = function () {
  if (!box) montar();
  const c = g('chat'); if (c) { chatAntes = c.style.display; c.style.display = 'none'; }   // o chat do jogo substitui o chat de cima
  addEventListener('keydown', kd); addEventListener('keyup', ku);
  cancelAnimationFrame(raf); cn.style.display = 'none'; ['evelyn','morgana'].forEach(id => bol[id].ate = 0);
  ult = performance.now(); st = 'jogo'; iniciar(true); raf = requestAnimationFrame(loop);
};
window.sabaDesativar = function () {
  if (st === 'off') return;
  st = 'off'; cancelAnimationFrame(raf); removeEventListener('keydown', kd); removeEventListener('keyup', ku);
  const c = g('chat'); if (c) c.style.display = chatAntes;
};
window.sabaContexto = function () { return ctxto(); };
})();
