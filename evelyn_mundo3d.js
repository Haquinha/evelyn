// Mundo de Blocos 3D (estilo Minecraft) - three.js + Evelyn autonoma
(function () {
'use strict';
const W = 64, D = 64, H = 32, CH = 16, NC = W / CH;
const COR = {1:[.36,.64,.26],2:[.48,.33,.2],3:[.52,.52,.54],4:[.42,.29,.16],5:[.2,.52,.2],6:[.74,.58,.34],7:[.4,.4,.43],9:[.15,.15,.17]};
// 1 grama 2 terra 3 pedra 4 tronco 5 folha 6 tabua 7 pedregulho 9 base
const F = [[1,0,0,.8,[1,0,0,1,1,0,1,1,1,1,0,1]],[-1,0,0,.8,[0,0,1,0,1,1,0,1,0,0,0,0]],
  [0,1,0,1,[0,1,0,0,1,1,1,1,1,1,1,0]],[0,-1,0,.5,[0,0,1,0,0,0,1,0,0,1,0,1]],
  [0,0,1,.7,[1,0,1,1,1,1,0,1,1,0,0,1]],[0,0,-1,.7,[0,0,0,0,1,0,1,1,0,1,0,0]]];
const DROP = {1:[2,1],2:[2,1],3:[1,1],4:[0,3],6:[0,1],7:[1,1],10:[2,1]};
const COLOC = [6,7,2], NOME = ['madeira','pedra','terra'], TIPOS = [[4],[3,7],[1,2,10]];

let mundo, cena, cam, rend, sel, evG, ev3, ativo = false, raf = 0, ult = 0, seed = 1, gerado = false, ligado = false;
let edits = {}, sujo = new Set(), chunks = {}, tSalva = 0, tHud = 0, Ufala = 0, carga = 0;
const P = {x:32.5,y:20,z:32.5,vx:0,vy:0,vz:0,yaw:0,pitch:0,chao:false,inv:[0,0,0],mat:0,jx:0,jz:0,pulo:false};
const E = {x:34.5,y:20,z:32.5,vx:0,vy:0,vz:0,yaw:0,chao:false,inv:[0,0,0],casas:0,modo:'livre',tarefa:null,pilha:null,
  cam:null,rep:0,falhas:0,espera:4,pausa:0,dest:null,dtt:0,st:0,ux:0,uz:0,pres:0,an:0,bat:0};
const K = {};

function rnd(a, b) { let h = (a * 374761393 + b * 668265263 + seed * 1442695041) | 0; h = (h ^ (h >>> 13)) * 1274126177 | 0; return ((h ^ (h >>> 16)) >>> 0) / 4294967295; }
function ruido(x, z) {
  const xi = Math.floor(x), zi = Math.floor(z), fx = x - xi, fz = z - zi, sm = t => t * t * (3 - 2 * t);
  const a = rnd(xi, zi), b = rnd(xi + 1, zi), c = rnd(xi, zi + 1), d = rnd(xi + 1, zi + 1), u = sm(fx), v = sm(fz);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}
function g(x, y, z) { if (y < 0 || x < 0 || z < 0 || x >= W || z >= D) return 9; if (y >= H) return 0; return mundo[x + z * W + y * W * D]; }
function s(x, y, z, t) {
  if (x < 0 || z < 0 || x >= W || z >= D || y <= 0 || y >= H) return;
  const i = x + z * W + y * W * D; mundo[i] = t; if (gerado) edits[i] = t;
  const a = x >> 4, b = z >> 4; sujo.add(a + b * NC);
  if (x % CH === 0 && a > 0) sujo.add(a - 1 + b * NC); if (x % CH === CH - 1 && a < NC - 1) sujo.add(a + 1 + b * NC);
  if (z % CH === 0 && b > 0) sujo.add(a + (b - 1) * NC); if (z % CH === CH - 1 && b < NC - 1) sujo.add(a + (b + 1) * NC);
}
function altura(x, z) { for (let y = H - 1; y > 0; y--) { const q = g(x, y, z); if (q > 0 && q !== 5) return y + 1; } return 1; }
function gerar() {
  gerado = false; mundo = new Uint8Array(W * H * D); const alt = [];
  for (let z = 0; z < D; z++) for (let x = 0; x < W; x++) {
    let h = Math.floor(5 + ruido(x / 22, z / 22) * 12 + ruido(x / 8, z / 8) * 3);
    const dc = Math.hypot(x - 32, z - 32); if (dc < 7) { const w = 1 - dc / 7; h = Math.round(h * (1 - w) + 11 * w); }
    alt[x + z * W] = h; const topo = h <= 8 ? 10 : h >= 15 ? 3 : 1;
    for (let y = 0; y <= h; y++) mundo[x + z * W + y * W * D] = y === 0 ? 9 : y === h ? topo : y >= h - 3 ? 2 : 3;
  }
  for (let z = 3; z < D - 3; z++) for (let x = 3; x < W - 3; x++) {
    const h = alt[x + z * W];
    if (h > 9 && h < 15 && rnd(x * 7 + 1, z * 13 + 5) < .014 && !(Math.abs(x - 32) < 5 && Math.abs(z - 32) < 5)) {
      const th = 4 + Math.floor(rnd(x, z) * 2);
      for (let y = h + 1; y <= h + th; y++) mundo[x + z * W + y * W * D] = 4;
      for (let dx = -2; dx <= 2; dx++) for (let dz = -2; dz <= 2; dz++) for (let dy = th - 1; dy <= th + 1; dy++) {
        if (Math.abs(dx) + Math.abs(dz) + Math.max(0, dy - th + 1) > 3) continue;
        const i = (x + dx) + (z + dz) * W + (h + dy) * W * D; if (!mundo[i]) mundo[i] = 5;
      }
    }
  }
}

const NT = 16; let matC = null;
const TILE = {1:[0,1,2],2:[2,2,2],3:[3,3,3],4:[5,4,5],5:[6,6,6],6:[7,7,7],7:[8,8,8],9:[9,9,9],10:[10,10,10]};  // [topo, lado, baixo]
function textura() {
  const cv = document.createElement('canvas'); cv.width = NT * 16; cv.height = 16; const c = cv.getContext('2d');
  const base = [[96,164,66],[122,84,52],[122,84,52],[130,130,134],[104,74,42],[150,118,70],[52,134,52],[190,148,88],[104,104,110],[38,38,44],[222,210,150]];
  for (let t = 0; t < 11; t++) for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
    let [r, gg, b] = base[t], k = .85 + .3 * rnd(t * 97 + x, y * 31 + 7), a = 1;
    if (t === 1 && y < 4) [r, gg, b] = base[0];
    if (t === 4 && x % 4 === 0) k *= .8;
    if (t === 5) k *= (Math.max(Math.abs(x - 7.5), Math.abs(y - 7.5)) | 0) % 3 ? 1 : .8;
    if (t === 6 && rnd(x * 5 + t, y * 9) < .22) a = 0;
    if (t === 7 && y % 4 === 3) k *= .75;
    if (t === 8 && ((x + (y >> 2) * 3) % 8 === 0 || y % 4 === 3)) k *= .7;
    c.fillStyle = 'rgba(' + ((r * k) | 0) + ',' + ((gg * k) | 0) + ',' + ((b * k) | 0) + ',' + a + ')'; c.fillRect(t * 16 + x, y, 1, 1);
  }
  const tx = new THREE.CanvasTexture(cv); tx.magFilter = tx.minFilter = THREE.NearestFilter; tx.generateMipmaps = false;
  matC = new THREE.MeshBasicMaterial({map: tx, vertexColors: true, side: THREE.DoubleSide, alphaTest: .5});
}
function malha(cx, cz) {
  if (!matC) textura();
  const pos = [], col = [], uv = [];
  for (let x = cx * CH; x < cx * CH + CH; x++) for (let z = cz * CH; z < cz * CH + CH; z++) for (let y = 0; y < H; y++) {
    const t = mundo[x + z * W + y * W * D]; if (!t) continue;
    for (let fi = 0; fi < 6; fi++) {
      const f = F[fi], nb = g(x + f[0], y + f[1], z + f[2]);
      if (nb > 0 && (nb !== 5 || t === 5)) continue;
      const tl = TILE[t][fi === 2 ? 0 : fi === 3 ? 2 : 1], k = f[3] * (.9 + .2 * rnd(x + y * 64, z + (fi + 1) * 1000)), q = f[4];
      for (const i of [0, 1, 2, 0, 2, 3]) {
        const vx = q[i * 3], vy = q[i * 3 + 1], vz = q[i * 3 + 2];
        pos.push(x + vx, y + vy, z + vz); col.push(k, k, k);
        const u = f[1] ? vx : (f[0] ? vz : vx), v = f[1] ? vz : vy;
        uv.push((tl + .02 + u * .96) / NT, .02 + v * .96);
      }
    }
  }
  const key = cx + cz * NC;
  if (chunks[key]) { cena.remove(chunks[key]); chunks[key].geometry.dispose(); delete chunks[key]; }
  if (!pos.length) return;
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geo.computeBoundingSphere();
  const m = new THREE.Mesh(geo, matC); chunks[key] = m; cena.add(m);
}

function reconstruir() { for (const k of sujo) malha(k % NC, Math.floor(k / NC)); sujo.clear(); }

function colide(x, y, z) {
  for (let i = Math.floor(x - .3); i <= Math.floor(x + .3); i++) for (let k = Math.floor(z - .3); k <= Math.floor(z + .3); k++)
    for (let j = Math.floor(y); j <= Math.floor(y + 1.79); j++) if (g(i, j, k) > 0) return true;
  return false;
}
function fisica(e, dt) {
  e.vy = Math.max(-30, e.vy - 25 * dt);
  let n = e.x + e.vx * dt; if (!colide(n, e.y, e.z)) e.x = n;
  n = e.z + e.vz * dt; if (!colide(e.x, e.y, n)) e.z = n;
  n = e.y + e.vy * dt; e.chao = false;
  if (colide(e.x, n, e.z)) { if (e.vy < 0) { e.chao = true; e.y = Math.floor(n) + 1; } e.vy = 0; } else e.y = n;
}
function ov(e, c) { return e.x + .3 > c[0] && e.x - .3 < c[0] + 1 && e.z + .3 > c[2] && e.z - .3 < c[2] + 1 && e.y + 1.8 > c[1] && e.y < c[1] + 1; }
function ganhar(inv, t) { const d = DROP[t]; if (d) inv[d[0]] += d[1]; }

function jogador(dt) {
  const f = -P.jz + (K.KeyW ? 1 : 0) - (K.KeyS ? 1 : 0), r = P.jx + (K.KeyD ? 1 : 0) - (K.KeyA ? 1 : 0), l = Math.hypot(f, r);
  if (l > .05) { const k = Math.min(1, l) / l * 4.3, sn = Math.sin(P.yaw), cs = Math.cos(P.yaw); P.vx = (-sn * f + cs * r) * k; P.vz = (-cs * f - sn * r) * k; }
  else P.vx = P.vz = 0;
  if ((P.pulo || K.Space) && P.chao) P.vy = 8.3;
  fisica(P, dt);
  if (P.y < -10) { P.x = 32.5; P.z = 32.5; P.y = altura(32, 32); P.vy = 0; }
  cam.position.set(P.x, P.y + 1.62, P.z); cam.rotation.set(P.pitch, P.yaw, 0, 'YXZ');
}
function raio() {
  const o = [P.x, P.y + 1.62, P.z], cp = Math.cos(P.pitch), d = [-Math.sin(P.yaw) * cp, Math.sin(P.pitch), -Math.cos(P.yaw) * cp];
  let prev = null;
  for (let t = 0; t < 5; t += .05) {
    const x = Math.floor(o[0] + d[0] * t), y = Math.floor(o[1] + d[1] * t), z = Math.floor(o[2] + d[2] * t);
    if (g(x, y, z) > 0) return {x, y, z, p: prev};
    if (!prev || prev[0] !== x || prev[1] !== y || prev[2] !== z) prev = [x, y, z];
  }
  return null;
}
function quebrar() { const r = raio(); if (!r) return; const t = g(r.x, r.y, r.z); if (t === 9) return; ganhar(P.inv, t); s(r.x, r.y, r.z, 0); hud(); }
function colocar() {
  const r = raio(); if (!r || !r.p) return; const c = r.p;
  if (P.inv[P.mat] < 1 || g(c[0], c[1], c[2]) || ov(P, c) || ov(E, c)) return;
  P.inv[P.mat]--; s(c[0], c[1], c[2], COLOC[P.mat]); hud();
}

function livre(x, y, z) { return g(x, y, z) === 0 && g(x, y + 1, z) === 0; }
function pe(x, y, z) { return livre(x, y, z) && g(x, y - 1, z) > 0; }
function caminho(s0, meta, h) {
  const Kc = (x, y, z) => x + z * W + y * W * D, de = new Map(), co = new Map();
  const ab = [{x: s0[0], y: s0[1], z: s0[2], g: 0, f: h(s0[0], s0[1], s0[2])}]; co.set(Kc(s0[0], s0[1], s0[2]), 0);
  let n = 0;
  while (ab.length && n++ < 1500) {
    let b = 0; for (let i = 1; i < ab.length; i++) if (ab[i].f < ab[b].f) b = i;
    const c = ab.splice(b, 1)[0];
    if (meta(c.x, c.y, c.z)) { const r = []; let p = [c.x, c.y, c.z]; while (p) { r.push(p); p = de.get(Kc(p[0], p[1], p[2])); } return r.reverse().slice(1); }
    for (const [dx, dz] of [[1,0],[-1,0],[0,1],[0,-1]]) for (const dy of [1, 0, -1, -2, -3]) {
      const x = c.x + dx, y = c.y + dy, z = c.z + dz;
      if (!pe(x, y, z)) continue;
      if (dy > 0 && g(c.x, c.y + 2, c.z)) continue;
      if (dy < 0) { let o = 0; for (let j = y + 2; j <= c.y + 1; j++) if (g(x, j, z)) o = 1; if (o) continue; }
      const ng = c.g + 1 + (dy ? .4 : 0), k = Kc(x, y, z);
      if (co.has(k) && co.get(k) <= ng) continue;
      co.set(k, ng); de.set(k, [c.x, c.y, c.z]); ab.push({x, y, z, g: ng, f: ng + h(x, y, z)});
    }
  }
  return null;
}
function celula() { return [Math.floor(E.x), Math.floor(E.y + .01), Math.floor(E.z)]; }
function irPara(meta, h) {
  if (E.rep > 0) return;
  const c = celula(); if (!E.chao || !pe(c[0], c[1], c[2])) { E.rep = .3; return; }
  E.cam = caminho(c, meta, h); E.rep = E.cam ? 2 : 1; if (E.cam) E.falhas = 0; else E.falhas++;
}
function andar(dt) {
  if (E.cam && E.cam.length) {
    const w = E.cam[0], dx = w[0] + .5 - E.x, dz = w[2] + .5 - E.z, d = Math.hypot(dx, dz);
    if (d < .3 && Math.abs(E.y - w[1]) < 1.2) E.cam.shift();
    else {
      E.vx = dx / d * 3.4; E.vz = dz / d * 3.4; E.yaw = Math.atan2(dx, dz);
      if (E.chao && w[1] > Math.floor(E.y + .01) && d < 1.6) E.vy = 8.3;
    }
  }
  E.st += dt;
  if (E.st > 1.2) {
    const m = Math.hypot(E.x - E.ux, E.z - E.uz); E.st = 0; E.ux = E.x; E.uz = E.z;
    if (E.cam && E.cam.length && m < .2) { E.cam = null; E.rep = 0; if (++E.pres >= 3) { E.pres = 0; colocarPerto(); } } else if (m >= .2) E.pres = 0;
  }
}
function colocarPerto() {
  for (let i = 0; i < 40; i++) {
    const x = Math.floor(P.x + (Math.random() - .5) * 6), z = Math.floor(P.z + (Math.random() - .5) * 6), y = altura(x, z);
    if (pe(x, y, z) && (x !== Math.floor(P.x) || z !== Math.floor(P.z))) { E.x = x + .5; E.z = z + .5; E.y = y; E.vy = 0; E.cam = null; E.rep = 0; return; }
  }
}
function distJ() { return Math.hypot(P.x - E.x, P.z - E.z); }
function mira(x, z) { E.yaw = Math.atan2(x - E.x, z - E.z); }
function falar(txt, forcar) {
  if (!forcar && Date.now() - Ufala < 12000) return;
  Ufala = Date.now(); evelynDiz('[evento] mundo: ' + txt);
}

function seguir(r) {
  if (distJ() > 32) { colocarPerto(); return; }
  const meta = (x, y, z) => Math.hypot(x + .5 - P.x, z + .5 - P.z) <= r && Math.abs(y - P.y) < 2.5, c = celula();
  if (meta(c[0], c[1], c[2])) { E.cam = null; mira(P.x, P.z); return; }
  irPara(meta, (x, y, z) => Math.abs(x + .5 - P.x) + Math.abs(z + .5 - P.z));
}
function vagar(dt) {
  if (distJ() > (noite() ? 6 : 12)) { E.dest = null; seguir(noite() ? 3 : 5); return; }
  if (E.pausa > 0) { E.pausa -= dt; return; }
  if (!E.dest) {
    const ax = Math.max(1, Math.min(W - 2, Math.floor(P.x + (Math.random() - .5) * 16))), az = Math.max(1, Math.min(D - 2, Math.floor(P.z + (Math.random() - .5) * 16))), ay = altura(ax, az);
    if (pe(ax, ay, az)) { E.dest = [ax, ay, az]; E.dtt = 8; } return;
  }
  const [ax, ay, az] = E.dest; E.dtt -= dt;
  if (E.dtt <= 0 || (Math.floor(E.x) === ax && Math.floor(E.z) === az)) { E.dest = null; E.pausa = 2 + Math.random() * 4; E.cam = null; return; }
  irPara((x, y, z) => x === ax && z === az && y === ay, (x, y, z) => Math.abs(x - ax) + Math.abs(z - az));
}
function achar(t) {
  let b = null, bd = 1e9; const ty = TIPOS[t.mat], ex = Math.floor(E.x), ez = Math.floor(E.z);
  for (let x = Math.max(0, ex - 24); x < Math.min(W, ex + 25); x++) for (let z = Math.max(0, ez - 24); z < Math.min(D, ez + 25); z++)
    for (let y = H - 1; y > 0; y--) {
      if (!ty.includes(mundo[x + z * W + y * W * D])) continue;
      if (t.mat !== 0 && g(x, y + 1, z)) continue;
      if (x === ex && z === ez) continue;
      if (t.ign.has(x + ',' + y + ',' + z)) continue;
      const d = (x - E.x) ** 2 + (y - E.y) ** 2 + (z - E.z) ** 2; if (d < bd) { bd = d; b = [x, y, z]; }
    }
  return b;
}
function fim(t, m, ok) {
  E.tarefa = null; E.cam = null; E.espera = 6; const p = E.pilha; E.pilha = null;
  if (t.sub && ok && p) E.tarefa = p; else falar(m);
}
function coletar(t, dt) {
  t.ign = t.ign || new Set(); t.tm = t.tm || 0;
  if (!t.alvo || !TIPOS[t.mat].includes(g(t.alvo[0], t.alvo[1], t.alvo[2]))) {
    t.alvo = achar(t); E.cam = null; t.tm = 0;
    if (!t.alvo) return fim(t, 'nao achei mais ' + NOME[t.mat] + ' por perto', 0);
  }
  const [x, y, z] = t.alvo, d = Math.hypot(E.x - x - .5, E.y + 1.6 - y - .5, E.z - z - .5);
  if (d <= 4.2) {
    E.cam = null; mira(x + .5, z + .5); t.tm += dt; E.bat = .3;
    if (t.tm > .6) {
      t.tm = 0; ganhar(E.inv, g(x, y, z)); s(x, y, z, 0); t.alvo = null;
      if (E.inv[t.mat] - t.base >= t.meta) fim(t, 'terminei de juntar ' + NOME[t.mat] + ', agora tenho ' + E.inv[t.mat], 1);
    }
  } else {
    irPara((a, b, c) => Math.hypot(a - x, b + 1.1 - y, c - z) <= 3.8, (a, b, c) => Math.abs(a - x) + Math.abs(c - z) + Math.abs(b - y) * .5);
    if (E.falhas >= 2) { t.ign.add(t.alvo.join()); t.alvo = null; E.falhas = 0; if (t.ign.size > 8) fim(t, 'nao consegui alcancar mais ' + NOME[t.mat], 0); }
  }
}
function planejar(nome) {
  const dx = -Math.sin(P.yaw), dz = -Math.cos(P.yaw); let w = 4, d = 4;
  if (nome === 'muro') { if (Math.abs(dz) >= Math.abs(dx)) { w = 8; d = 1; } else { w = 1; d = 8; } } else if (nome === 'torre') { w = 2; d = 2; }
  const hx = Math.max(3, Math.min(W - w - 4, Math.floor(P.x + dx * 7 - w / 2))), hz = Math.max(3, Math.min(D - d - 4, Math.floor(P.z + dz * 7 - d / 2)));
  const by = altura(hx + (w >> 1), hz + (d >> 1));
  for (let x = hx - 1; x <= hx + w; x++) for (let z = hz - 1; z <= hz + d; z++) {
    for (let y = by - 1; y > 0; y--) { const q = g(x, y, z); if (q > 0 && q !== 4 && q !== 5) break; s(x, y, z, 2); }
    for (let y = by; y < by + 8; y++) if (g(x, y, z)) s(x, y, z, 0);
  }
  const l = [];
  if (nome === 'casa') {
    const vx = P.x - (hx + 2), vz = P.z - (hz + 2); let px, pz;
    if (Math.abs(vx) > Math.abs(vz)) { px = vx > 0 ? hx + 3 : hx; pz = hz + 1; } else { pz = vz > 0 ? hz + 3 : hz; px = hx + 1; }
    for (const y of [by, by + 1]) for (let i = 0; i < 4; i++) for (let k = 0; k < 4; k++)
      if ((i === 0 || i === 3 || k === 0 || k === 3) && !(hx + i === px && hz + k === pz)) l.push([hx + i, y, hz + k]);
    for (let i = 0; i < 4; i++) for (let k = 0; k < 4; k++) l.push([hx + i, by + 2, hz + k]);
  } else if (nome === 'muro') {
    for (const y of [by, by + 1]) for (let i = 0; i < w; i++) for (let k = 0; k < d; k++) l.push([hx + i, y, hz + k]);
  } else {
    for (let y = by; y < by + 5; y++) for (let i = 0; i < 2; i++) for (let k = 0; k < 2; k++) l.push([hx + i, y, hz + k]);
  }
  return {tipo: 'casa', nome, l, i: 0, tm: 0, hx, hz, w, d};
}
function construir(t, dt) {
  const c = t.l[t.i];
  if (!c) { if (t.nome === 'casa') E.casas++; else E.obras = (E.obras | 0) + 1; return fim(t, 'terminei de construir ' + ({casa: 'uma casinha', muro: 'um muro', torre: 'uma torre'})[t.nome] + '!', 1); }
  if (g(c[0], c[1], c[2])) { t.i++; return; }
  const m = [0, 1, 2].find(i => E.inv[i] > 0);
  if (m === undefined) {
    if (E.pilha) return fim(t, 'faltou material pra obra', 0);
    E.pilha = t; E.tarefa = {tipo: 'coletar', mat: 0, meta: Math.min(30, t.l.length - t.i), base: E.inv[0], sub: 1}; E.cam = null;
    falar('faltou material pra obra, vou buscar madeira'); return;
  }
  if (ov(P, c) || ov(E, c)) { t.l.push(t.l.splice(t.i, 1)[0]); return; }
  const fora = E.x < t.hx || E.x >= t.hx + t.w || E.z < t.hz || E.z >= t.hz + t.d;
  const d = Math.hypot(E.x - c[0] - .5, E.y + 1.6 - c[1] - .5, E.z - c[2] - .5);
  if (d <= 4.4 && fora) {
    E.cam = null; mira(c[0] + .5, c[2] + .5); t.tm += dt; E.bat = .3;
    if (t.tm > .35) { t.tm = 0; E.inv[m]--; s(c[0], c[1], c[2], COLOC[m]); t.i++; }
  } else {
    irPara((a, b, z) => (a < t.hx || a >= t.hx + t.w || z < t.hz || z >= t.hz + t.d) && Math.hypot(a - c[0], b + 1.1 - c[1], z - c[2]) <= 4.0,
      (a, b, z) => Math.abs(a - c[0]) + Math.abs(z - c[2]) + Math.abs(b - c[1]) * .5);
    if (E.falhas >= 3) { E.falhas = 0; t.l.push(t.l.splice(t.i, 1)[0]); }
  }
}
function dar(t, dt) {
  const m = t.mat;
  if (E.inv[m] <= 0) {
    if (E.pilha) return fim(t, 'nao tenho ' + NOME[m] + ' pra te dar', 0);
    E.pilha = t; E.tarefa = {tipo: 'coletar', mat: m, meta: t.n || 6, base: E.inv[m], sub: 1}; E.cam = null;
    falar('nao tenho ' + NOME[m] + ', vou buscar pra te dar'); return;
  }
  if (distJ() > 2.6 || Math.abs(P.y - E.y) > 2.5) { seguir(2); return; }
  const q = Math.min(E.inv[m], t.n || E.inv[m]); E.inv[m] -= q; P.inv[m] += q; hud();
  fim(t, 'entreguei ' + q + ' de ' + NOME[m] + ' pro Luigi', 1);
}
function ir(t, dt) {
  t.tm = (t.tm || 0) + dt; seguir(1.8);
  if (distJ() < 2.4) fim(t, 'cheguei ate o Luigi', 1);
  else if (t.tm > 25) { colocarPerto(); fim(t, 'cheguei ate o Luigi', 1); }
}
function dancar(t, dt) {
  t.tm = (t.tm || 0) + dt; E.cam = null; E.yaw += dt * 7; E.bat = .2; if (E.chao && Math.random() < .03) E.vy = 8.3;
  if (t.tm > 4) fim(t, 'dancei um pouquinho pro Luigi', 1);
}
let tCh = 45;
function conversa(dt) {
  tCh -= dt; if (tCh > 0) return; tCh = 50 + Math.random() * 40;
  const o = ['o que eu estou fazendo agora (' + desc() + ')', noite() ? 'como o ceu estrelado esta bonito' : 'como o dia esta bonito', 'o que o Luigi esta construindo', 'uma ideia do que construir juntos'];
  falar('eu quero puxar assunto com o Luigi sobre ' + o[Math.floor(Math.random() * o.length)]);
}
function escolher() {
  const tot = E.inv[0] + E.inv[1] + E.inv[2], ob = E.obras | 0; let t = null, msg = '';
  if (E.casas < 2 && tot >= 38) { t = planejar('casa'); msg = 'resolvi construir uma casinha aqui perto'; }
  else if (E.casas >= 1 && ob < 2 && tot >= 20) { t = planejar(ob ? 'torre' : 'muro'); msg = 'resolvi construir ' + (ob ? 'uma torre' : 'um muro'); }
  else if (E.inv[0] < 30) { t = {tipo: 'coletar', mat: 0, meta: 10, base: E.inv[0]}; msg = 'resolvi ir buscar madeira'; }
  else if (E.inv[1] < 10) { t = {tipo: 'coletar', mat: 1, meta: 6, base: E.inv[1]}; msg = 'resolvi minerar um pouco de pedra'; }
  if (t) { E.tarefa = t; E.cam = null; falar('eu decidi sozinha: ' + msg); } else E.espera = 10;
}
function ia(dt) {
  E.vx = E.vz = 0; E.rep -= dt; E.espera -= dt; conversa(dt);
  if (!E.tarefa && E.modo === 'livre' && E.espera <= 0) escolher();
  const t = E.tarefa;
  if (t) ({casa: construir, coletar: coletar, dar: dar, ir: ir, dancar: dancar})[t.tipo](t, dt);
  else if (E.modo === 'seguir') seguir(2.5);
  else if (E.modo === 'livre') vagar(dt);
  andar(dt); fisica(E, dt);
  if (E.y < -10) colocarPerto();
}

function desc() {
  const t = E.tarefa;
  if (t) {
    if (t.tipo === 'casa') return 'construindo ' + ({casa: 'uma casa', muro: 'um muro', torre: 'uma torre'})[t.nome] + ' (' + t.i + '/' + t.l.length + ')';
    if (t.tipo === 'coletar') return 'coletando ' + NOME[t.mat] + ' (' + Math.max(0, E.inv[t.mat] - t.base) + '/' + t.meta + ')';
    if (t.tipo === 'dar') return 'trazendo ' + NOME[t.mat] + ' pro Luigi';
    return t.tipo === 'ir' ? 'indo ate o Luigi' : 'dancando';
  }
  return {seguir: 'seguindo o Luigi', parado: 'parada, esperando', livre: 'livre, explorando e decidindo sozinha'}[E.modo];
}
window.mundoContexto = function () {
  return 'Mundo de Blocos 3D (estilo Minecraft). Voce esta ' + desc() + '. Distancia ate o Luigi: ' + Math.round(distJ()) + ' blocos. Sua mochila: madeira ' + E.inv[0] + ', pedra ' + E.inv[1] + ', terra ' + E.inv[2] + '; casas feitas: ' + E.casas + '. Mochila dele: madeira ' + P.inv[0] + ', pedra ' + P.inv[1] + ', terra ' + P.inv[2] + '. ' + (noite() ? 'E de noite.' : 'E de dia.') + ' Ele pode mandar: me segue, fica, vem aqui, me da madeira, coleta madeira/pedra, constroi casa/muro/torre, pula, faz o que quiser.';
};
window.mundoComando = function (tx) {
  const t = ' ' + tx.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '') + ' ', n = +(t.match(/\d+/) || [0])[0];
  const mat = /madeira|lenha|arvore|tronco/.test(t) ? 0 : /pedra/.test(t) ? 1 : /terra/.test(t) ? 2 : -1, obra = /constr|faz |fazer|monta|cria/.test(t);
  E.cam = null; E.rep = 0; E.pilha = null;
  if (/ (fica|fique|espera|espere|aguarda|pare)( |!|\.|,)/.test(t) || (t.length < 10 && / para /.test(t))) { E.modo = 'parado'; E.tarefa = null; }
  else if (/(me da|me de|me passa|me traz|me entrega|traz )/.test(t) && mat >= 0) E.tarefa = {tipo: 'dar', mat, n};
  else if (/casa|abrigo/.test(t) && obra) E.tarefa = planejar('casa');
  else if (/muro|parede/.test(t) && obra) E.tarefa = planejar('muro');
  else if (/torre/.test(t) && obra) E.tarefa = planejar('torre');
  else if (/pula|danca|gira|rebola/.test(t)) E.tarefa = {tipo: 'dancar'};
  else if (/vem aqui|vem ca|vem pra ca|chega aqui|vem ate/.test(t)) E.tarefa = {tipo: 'ir'};
  else if (mat === 0) E.tarefa = {tipo: 'coletar', mat: 0, meta: n || 10, base: E.inv[0]};
  else if (mat === 1 || /minera/.test(t)) E.tarefa = {tipo: 'coletar', mat: 1, meta: n || 8, base: E.inv[1]};
  else if (mat === 2 && /colet|peg|junt|busc/.test(t)) E.tarefa = {tipo: 'coletar', mat: 2, meta: n || 8, base: E.inv[2]};
  else if (/segu|vem |venha|comigo|junto/.test(t)) { E.modo = 'seguir'; E.tarefa = null; }
  else if (/livre|vontade|explor|sozinha|quiser|autonom/.test(t)) { E.modo = 'livre'; E.tarefa = null; E.espera = 0; }
  else return false;
  return true;
};

function criarEv() {
  const gr = new THREE.Group(), mat = c => new THREE.MeshBasicMaterial({color: c});
  const caixa = (w, h, d, c, x, y, z) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(c)); m.position.set(x, y, z); gr.add(m); return m; };
  const piv = (x, y, w, h, c) => { const p = new THREE.Group(); p.position.set(x, y, 0); const m = caixa(w, h, w, c, 0, -h / 2, 0); p.add(m); gr.add(p); return p; };
  const pE = piv(-.15, .75, .28, .75, 0x3b2a6b), pD = piv(.15, .75, .28, .75, 0x3b2a6b);
  caixa(.6, .75, .3, 0xa78bfa, 0, 1.125, 0);
  const bE = piv(-.45, 1.5, .25, .7, 0xc4b5fd), bD = piv(.45, 1.5, .25, .7, 0xc4b5fd);
  caixa(.5, .5, .5, 0xf2c9a5, 0, 1.75, 0); caixa(.54, .2, .54, 0x6d3fb0, 0, 2.05, 0); caixa(.54, .5, .1, 0x6d3fb0, 0, 1.78, -.22);
  caixa(.08, .08, .02, 0x222222, -.12, 1.78, .26); caixa(.08, .08, .02, 0x222222, .12, 1.78, .26);
  const cv = document.createElement('canvas'); cv.width = 128; cv.height = 32; const cx = cv.getContext('2d');
  cx.fillStyle = '#0008'; cx.fillRect(0, 0, 128, 32); cx.fillStyle = '#fff'; cx.font = 'bold 20px sans-serif'; cx.textAlign = 'center'; cx.fillText('Evelyn', 64, 23);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({map: new THREE.CanvasTexture(cv), depthTest: false})); sp.scale.set(1.3, .33, 1); sp.position.y = 2.6; gr.add(sp);
  ev3 = {pE, pD, bE, bD}; return gr;
}

let solM, luaM, estrelas, nuvens = [], hora = .22, noiteAnt = false, CD, CN, CU, tmpC;
function dia() { return Math.max(0, Math.min(1, Math.sin(hora * 6.2832) * 2 + .5)); }
function noite() { return dia() < .35; }
function ceuIniciar() {
  CD = new THREE.Color(0x87ceeb); CN = new THREE.Color(0x0b1235); CU = new THREE.Color(0x2a6fb0); tmpC = new THREE.Color();
  const plano = (w, c) => new THREE.Mesh(new THREE.PlaneGeometry(w, w), new THREE.MeshBasicMaterial({color: c, fog: false}));
  solM = plano(10, 0xfff3a0); luaM = plano(7, 0xdfe8ff); cena.add(solM); cena.add(luaM);
  const p = []; for (let i = 0; i < 220; i++) { const a = Math.random() * 6.283, e = Math.random() * 1.4 + .05; p.push(Math.cos(a) * Math.cos(e) * 70, Math.sin(e) * 70, Math.sin(a) * Math.cos(e) * 70); }
  const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  estrelas = new THREE.Points(sg, new THREE.PointsMaterial({color: 0xffffff, size: 2, sizeAttenuation: false, transparent: true, opacity: 0, fog: false})); cena.add(estrelas);
  nuvens = [];
  for (let i = 0; i < 8; i++) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(8 + Math.random() * 6, 1.4, 5 + Math.random() * 4), new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: .88, fog: false}));
    m.position.set(Math.random() * 110 - 20, 27 + Math.random() * 3, Math.random() * 110 - 20); cena.add(m); nuvens.push(m);
  }
  const ag = new THREE.Mesh(new THREE.PlaneGeometry(W, D), new THREE.MeshBasicMaterial({color: 0x2a6fd6, transparent: true, opacity: .55, side: THREE.DoubleSide, depthWrite: false}));
  ag.rotation.x = -Math.PI / 2; ag.position.set(W / 2, 8.8, D / 2); cena.add(ag);
}
function ceu(dt) {
  hora = (hora + dt / 300) % 1; const a = hora * 6.2832, d = dia(), sub = P.y + 1.62 < 8.8;
  const cor = tmpC.copy(CN).lerp(CD, d); if (sub) cor.copy(CU).multiplyScalar(.3 + .7 * d);
  cena.background.copy(cor); cena.fog.color.copy(cor); cena.fog.near = sub ? 1 : 24; cena.fog.far = sub ? 18 : 56;
  const k = .3 + .7 * d; matC.color.setRGB(k * (sub ? .7 : 1), k * (sub ? .85 : 1), k);
  const cx = cam.position.x, cy = cam.position.y, cz = cam.position.z;
  solM.position.set(cx + Math.cos(a) * 55, cy + Math.sin(a) * 55, cz - 15); luaM.position.set(cx - Math.cos(a) * 55, cy - Math.sin(a) * 55, cz - 15);
  solM.lookAt(cam.position); luaM.lookAt(cam.position);
  estrelas.position.copy(cam.position); estrelas.material.opacity = Math.max(0, .95 - d * 1.8);
  for (const n of nuvens) { n.position.x += dt * 1.3; if (n.position.x > 95) n.position.x = -35; n.material.color.setScalar(.35 + .65 * d); }
  const nn = noite(); if (nn !== noiteAnt) { noiteAnt = nn; falar(nn ? 'esta anoitecendo no mundo, o ceu ficou escuro e cheio de estrelas' : 'esta amanhecendo, o sol voltou', 1); }
}
function hud() { [...$('hot').children].forEach((b, i) => { b.className = i === P.mat ? 'on' : ''; b.lastChild.textContent = P.inv[i]; }); }
function frame(t) {
  if (!ativo) return; raf = requestAnimationFrame(frame);
  const dt = Math.min(.05, (t - ult) / 1000 || 0); ult = t;
  jogador(dt); ia(dt); reconstruir(); ceu(dt);
  evG.position.set(E.x, E.y, E.z); evG.rotation.y = E.yaw;
  const mov = Math.hypot(E.vx, E.vz) > .1; E.an += dt * (mov ? 10 : 0); E.bat -= dt;
  ev3.pE.rotation.x = Math.sin(E.an) * .7; ev3.pD.rotation.x = -Math.sin(E.an) * .7; ev3.bE.rotation.x = -Math.sin(E.an) * .5;
  ev3.bD.rotation.x = E.bat > 0 ? -1.3 + Math.sin(E.bat * 30) * .6 : Math.sin(E.an) * .5;
  const r = raio(); sel.visible = !!r; if (r) sel.position.set(r.x + .5, r.y + .5, r.z + .5);
  tHud += dt; if (tHud > .4) { tHud = 0; hud(); $('mstat').textContent = 'Evelyn: ' + desc() + (noite() ? ' 🌙' : ' ☀️'); }
  tSalva += dt; if (tSalva > 6) { tSalva = 0; salvar(); }
  rend.render(cena, cam);
}
function salvar() {
  try { localStorage.setItem('ev3d', JSON.stringify({seed, ed: edits, P: {x: P.x, y: P.y, z: P.z, inv: P.inv}, E: {x: E.x, y: E.y, z: E.z, inv: E.inv, casas: E.casas}})); } catch (e) {}
}
function redim() { const c = $('m3d'); if (!rend || !c.clientWidth) return; rend.setSize(c.clientWidth, c.clientHeight, false); cam.aspect = c.clientWidth / c.clientHeight; cam.updateProjectionMatrix(); }
function iniciar() {
  if (!rend) { rend = new THREE.WebGLRenderer({canvas: $('mc'), antialias: false}); rend.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5)); }
  cena = new THREE.Scene(); cena.background = new THREE.Color(0x87ceeb); cena.fog = new THREE.Fog(0x87ceeb, 24, 56);
  cam = new THREE.PerspectiveCamera(70, 1, .1, 100); redim();
  let sv = null; try { sv = JSON.parse(localStorage.getItem('ev3d') || 'null'); } catch (e) {}
  seed = sv ? sv.seed : 1 + Math.floor(Math.random() * 9999); edits = {}; chunks = {}; sujo = new Set();
  gerar();
  if (sv) { for (const k in sv.ed) { mundo[k] = sv.ed[k]; edits[k] = sv.ed[k]; } Object.assign(P, sv.P); Object.assign(E, sv.E); P.vy = E.vy = 0; }
  else { P.y = altura(32, 32); E.x = 34.5; E.z = 32.5; E.y = altura(34, 32); E.inv = [0, 0, 0]; P.inv = [0, 0, 0]; E.casas = 0; }
  gerado = true; E.tarefa = null; E.pilha = null; E.cam = null; E.modo = 'livre'; E.espera = 4; E.dest = null;
  for (let i = 0; i < NC * NC; i++) sujo.add(i);
  sel = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1.02, 1.02, 1.02)), new THREE.LineBasicMaterial({color: 0x000000}));
  cena.add(sel); evG = criarEv(); cena.add(evG); ceuIniciar();
  const h = $('hot'); h.innerHTML = '';
  ['🪵', '🪨', '🟫'].forEach((e, i) => { const b = document.createElement('button'); b.innerHTML = e + ' <b>0</b>'; b.onclick = () => { P.mat = i; hud(); }; h.appendChild(b); });
  hud(); if (!ligado) ligar();
  ativo = true; ult = performance.now(); raf = requestAnimationFrame(frame);
  setTimeout(() => falar('o Luigi abriu o Mundo de Blocos 3D, e eu entrei no mundo com ele', 1), 800);
}
function ligar() {
  ligado = true;
  const cv = $('mc'), joy = $('joy'), kn = $('knob'); let jid = null, lk = null, lx, ly, lt, lm;
  const jm = e => {
    const r = joy.getBoundingClientRect(), m = r.width / 2 - 10; let dx = e.clientX - r.left - r.width / 2, dy = e.clientY - r.top - r.height / 2; const l = Math.hypot(dx, dy);
    if (l > m) { dx *= m / l; dy *= m / l; } kn.style.transform = 'translate(' + dx + 'px,' + dy + 'px)'; P.jx = dx / m; P.jz = dy / m;
  };
  joy.onpointerdown = e => { jid = e.pointerId; joy.setPointerCapture(jid); jm(e); };
  joy.onpointermove = e => { if (e.pointerId === jid) jm(e); };
  joy.onpointerup = joy.onpointercancel = () => { jid = null; P.jx = P.jz = 0; kn.style.transform = ''; };
  cv.onpointerdown = e => { if (e.button === 2) return; lk = e.pointerId; cv.setPointerCapture(lk); lx = e.clientX; ly = e.clientY; lt = Date.now(); lm = 0; };
  cv.onpointermove = e => {
    if (e.pointerId !== lk) return; const dx = e.clientX - lx, dy = e.clientY - ly; lx = e.clientX; ly = e.clientY; lm += Math.abs(dx) + Math.abs(dy);
    P.yaw -= dx * .006; P.pitch = Math.max(-1.5, Math.min(1.5, P.pitch - dy * .006));
  };
  cv.onpointerup = e => { if (e.pointerId === lk) { lk = null; if (lm < 8 && Date.now() - lt < 300) quebrar(); } };
  cv.oncontextmenu = e => { e.preventDefault(); colocar(); };
  $('mq').onclick = quebrar; $('mp').onclick = colocar;
  $('mj').onpointerdown = () => { P.pulo = true; }; $('mj').onpointerup = $('mj').onpointerleave = () => { P.pulo = false; };
  document.querySelectorAll('#cmds button').forEach(b => b.onclick = () => { const t = b.dataset.c; msg(t, 'eu'); mundoComando(t); evelynDiz(t); });
  document.addEventListener('keydown', e => { if (!ativo || /INPUT|TEXTAREA/.test(e.target.tagName)) return; K[e.code] = 1; if (e.code === 'Space') e.preventDefault(); });
  document.addEventListener('keyup', e => { K[e.code] = 0; });
  window.addEventListener('resize', redim);
}
function carregar(cb) {
  if (window.THREE) return cb();
  const sc = document.createElement('script'); sc.src = 'https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js';
  sc.onload = cb; sc.onerror = () => { $('mstat').textContent = 'Sem internet pra carregar o 3D (three.js).'; };
  document.head.appendChild(sc);
}
window.mundoAtivar = function () {
  const c = ++carga; $('mstat').textContent = 'Carregando o mundo 3D...';
  carregar(() => { if (c === carga && jogo === 'mundo') iniciar(); });
};
window.mundoDesativar = function () {
  carga++; if (!ativo) return; ativo = false; cancelAnimationFrame(raf); salvar();
  for (const k in chunks) chunks[k].geometry.dispose(); chunks = {};
};
window.mundoReset = function () { try { localStorage.removeItem('ev3d'); } catch (e) {} };
})();
