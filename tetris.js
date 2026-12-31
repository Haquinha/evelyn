
// TETRIS VERSUS — LUIGI x EVELYN
(() => {
"use strict";

const W = 10, H = 20;
const SHAPES = [
 [[1,1,1,1]],
 [[1,0,0],[1,1,1]],
 [[0,0,1],[1,1,1]],
 [[1,1],[1,1]],
 [[0,1,1],[1,1,0]],
 [[0,1,0],[1,1,1]],
 [[1,1,0],[0,1,1]]
];
const COLORS = ["#5eead4","#60a5fa","#c084fc","#facc15","#4ade80","#fb923c","#f472b6"];

let active = false, timer = null, players = null, over = false;
let ultimaFala = 0;
let dificuldadeIA = "normal";

function comentar(evento, urgente = false) {
 if (typeof evelynDiz !== "function") return;

 const agora = Date.now();
 if (!urgente && agora - ultimaFala < 7000) return;

 ultimaFala = agora;
 evelynDiz(
  "[evento da Evelyntris] " + evento +
  " Responda como Evelyn, com sua personalidade habitual. " +
  "Faça um comentário espontâneo, curto e natural, de preferência uma frase. " +
  "Não narre os dados literalmente.",
  true
 );
}
const dropMs = 550;
const $ = id => document.getElementById(id);

window.tetrisMostrarComentario = (texto) => {
 const balao = $("tevelyn-balao");
 if (!balao) return;

 clearTimeout(window.tetrisBalaoTimer);
 balao.textContent = texto;
 balao.classList.add("visivel");

 window.tetrisBalaoTimer = setTimeout(() => {
  balao.classList.remove("visivel");
 }, 6000);
};

function clone(s) {
 return s.map(r => r.slice());
}

function empty() {
 return Array.from({length:H}, () => Array(W).fill(0));
}

function piece() {
 const k = Math.floor(Math.random() * SHAPES.length);
 return {k, shape:clone(SHAPES[k]), x:3, y:0};
}

function rotate(m) {
 return m[0].map((_,i) => m.map(r => r[i]).reverse());
}

function collide(b,p,dx=0,dy=0,shape=p.shape) {
 for(let y=0;y<shape.length;y++) {
  for(let x=0;x<shape[y].length;x++) {
   if(!shape[y][x]) continue;
   const xx=p.x+x+dx, yy=p.y+y+dy;
   if(xx<0 || xx>=W || yy>=H || (yy>=0 && b[yy][xx])) return true;
  }
 }
 return false;
}

function makePlayer(name) {
 return {name,b:empty(),p:piece(),score:0,lines:0};
}

function finish(winner) {
 if(over) return;
 over = true;
 active = false;
 clearInterval(timer);
 timer = null;
 const status = $("tstatus");
 if(status) status.textContent = winner + " venceu!";
 comentar(
  winner + " venceu a batalha de Evelyntris. Reaja ao resultado com sua personalidade.",
  true
 );
}

function stamp(pl) {
 pl.p.shape.forEach((r,y) => r.forEach((v,x) => {
  const yy=pl.p.y+y, xx=pl.p.x+x;
  if(v && yy>=0) pl.b[yy][xx]=pl.p.k+1;
 }));
}

function clearLines(pl) {
 let n=0;
 pl.b=pl.b.filter(r => {
  if(r.every(Boolean)){n++;return false}
  return true;
 });
 while(pl.b.length<H) pl.b.unshift(Array(W).fill(0));
 pl.score += [0,100,300,500,800][n] || 0;
 pl.lines += n;
 return n;
}

function garbage(pl,n) {
 for(let i=0;i<n;i++) {
  const hole=Math.floor(Math.random()*W);
  pl.b.shift();
  pl.b.push(Array.from({length:W},(_,x)=>x===hole?0:8));
 }
 if(collide(pl.b,pl.p)) finish(pl===players[0]?"Evelyn":"Luigi");
}

function spawn(pl) {
 pl.p=piece();
 if(collide(pl.b,pl.p)) {
  finish(pl===players[0]?"Evelyn":"Luigi");
  return;
 }
 if(pl===players[1]) aiMove(pl);
}

function place(pl,attack=true) {
 stamp(pl);
 const n=clearLines(pl);

 if(n>0) {
  const ataque = n>=2 && attack
   ? " Também enviou um ataque ao adversário."
   : "";
  comentar(
   pl.name + " limpou " + n + " linha(s)." + ataque +
   " Reaja ao que aconteceu na partida."
  );
 }

 if(n>=2 && attack) {
  const enemy=pl===players[0]?players[1]:players[0];
  garbage(enemy,n-1);
 }
 if(!over) spawn(pl);
 render();
}

function move(pl,dx,dy) {
 if(!collide(pl.b,pl.p,dx,dy)) {
  pl.p.x+=dx;
  pl.p.y+=dy;
  return true;
 }
 return false;
}

function rotatePiece(pl) {
 const s=rotate(pl.p.shape);
 if(!collide(pl.b,pl.p,0,0,s)) pl.p.shape=s;
}

function hardDrop(pl) {
 while(move(pl,0,1)) {}
 place(pl);
}

// IA: avalia posições e escolhe o melhor encaixe.

function aiMove(pl) {
 const originalK=pl.p.k;
 let candidatos=[];
 let shape=clone(pl.p.shape);

 for(let rot=0;rot<4;rot++) {
  for(let x=-2;x<W;x++) {
   let p={...pl.p,shape:clone(shape),x,y:0};
   if(collide(pl.b,p)) continue;

   while(!collide(pl.b,p,0,1)) p.y++;

   let b=clone(pl.b);
   shape.forEach((r,y)=>r.forEach((v,xx)=>{
    if(v && p.y+y>=0) b[p.y+y][p.x+xx]=originalK+1;
   }));

   const linhas=b.filter(r=>r.every(Boolean)).length;
   b=b.filter(r=>!r.every(Boolean));
   while(b.length<H) b.unshift(Array(W).fill(0));

   let alturas=[],buracos=0,agregado=0;
   for(let c=0;c<W;c++) {
    let y=0;
    while(y<H && !b[y][c]) y++;
    const h=H-y;
    alturas.push(h);
    agregado+=h;

    let encontrou=false;
    for(let r=0;r<H;r++) {
     if(b[r][c]) encontrou=true;
     else if(encontrou) buracos++;
    }
   }

   let irregularidade=0;
   for(let i=0;i<W-1;i++)
    irregularidade+=Math.abs(alturas[i]-alturas[i+1]);

   let transicoesLinha=0;
   for(let y=0;y<H;y++) {
    let anterior=1;
    for(let x=0;x<W;x++) {
     const atual=b[y][x]?1:0;
     if(atual!==anterior) transicoesLinha++;
     anterior=atual;
    }
    if(anterior===0) transicoesLinha++;
   }

   let transicoesColuna=0;
   for(let x=0;x<W;x++) {
    let anterior=1;
    for(let y=0;y<H;y++) {
     const atual=b[y][x]?1:0;
     if(atual!==anterior) transicoesColuna++;
     anterior=atual;
    }
    if(anterior===0) transicoesColuna++;
   }

   let pocoes=0;
   for(let x=0;x<W;x++) {
    const esquerda=x===0?H:alturas[x-1];
    const direita=x===W-1?H:alturas[x+1];
    const profundidade=Math.min(esquerda,direita)-alturas[x];
    if(profundidade>1) pocoes+=profundidade;
   }

   const topo=Math.max(...alturas);

   let valor;
   if(dificuldadeIA==="facil") {
    valor=buracos*5+agregado*0.35+irregularidade*0.45-linhas*3;
   } else if(dificuldadeIA==="normal") {
    valor=buracos*9+agregado*0.45+irregularidade*0.65-linhas*4;
   } else if(dificuldadeIA==="dificil") {
    valor=buracos*15+agregado*0.5+irregularidade*0.8+
      transicoesLinha*0.25+transicoesColuna*0.3-linhas*7;
   } else {
    valor=buracos*22+agregado*0.55+irregularidade*1.1+
      transicoesLinha*0.45+transicoesColuna*0.5+
      topo*0.8-pocoes*0.35-linhas*10;
   }

   candidatos.push({
    x:p.x,
    shape:clone(shape),
    valor
   });
  }
  shape=rotate(shape);
 }

 if(!candidatos.length) return;

 candidatos.sort((a,b)=>a.valor-b.valor);

 let escolha=candidatos[0];

 // Dificuldades menores permitem decisões menos perfeitas.
 if(dificuldadeIA==="facil" && candidatos.length>1) {
  escolha=candidatos[
   Math.floor(Math.random()*Math.min(5,candidatos.length))
  ];
 } else if(dificuldadeIA==="normal" &&
           candidatos.length>2 && Math.random()<0.12) {
  escolha=candidatos[1+Math.floor(Math.random()*2)];
 }

 pl.p={
  k:originalK,
  shape:escolha.shape,
  x:escolha.x,
  y:0
 };
}

function draw(id,pl) {
 const c=$(id);
 if(!c) return;
 const ctx=c.getContext("2d");
 const cw=c.width/W, ch=c.height/H;
 ctx.clearRect(0,0,c.width,c.height);

 for(let y=0;y<H;y++) {
  for(let x=0;x<W;x++) {
   const v=pl.b[y][x];
   if(v) {
    ctx.fillStyle=v===8?"#777":COLORS[v-1];
    ctx.fillRect(x*cw+1,y*ch+1,cw-2,ch-2);
    ctx.strokeStyle="#ffffff55";
    ctx.strokeRect(x*cw+1,y*ch+1,cw-2,ch-2);
   }
  }
 }

 if(pl.p) pl.p.shape.forEach((r,y)=>r.forEach((v,x)=>{
  if(v) {
   const xx=pl.p.x+x, yy=pl.p.y+y;
   if(yy>=0) {
    ctx.fillStyle=COLORS[pl.p.k];
    ctx.fillRect(xx*cw+1,yy*ch+1,cw-2,ch-2);
    ctx.strokeStyle="#ffffff66";
    ctx.strokeRect(xx*cw+1,yy*ch+1,cw-2,ch-2);
   }
  }
 }));
}

function render() {
 if(!players) return;
 draw("tluigi",players[0]);
 draw("tevelyn",players[1]);
 $("tscore").textContent=`Luigi: ${players[0].score} pontos · ${players[0].lines} linhas`;
 $("escore").textContent=`Evelyn: ${players[1].score} pontos · ${players[1].lines} linhas`;
}

function tick() {
 if(over || !active) return;

 if(!move(players[0],0,1)) place(players[0]);
 if(over) return;

 if(!move(players[1],0,1)) place(players[1]);
 if(over) return;

 render();
}

function start() {
 clearInterval(timer);
 over=false;
 active=true;
 players=[makePlayer("Luigi"),makePlayer("Evelyn")];
 aiMove(players[1]);
 $("tstatus").textContent="Sobreviva! Limpe linhas para atacar a Evelyn.";
 ultimaFala=0;
 render();
 comentar("A partida de Evelyntris começou. Luigi está jogando contra Evelyn. Faça uma provocação ou comentário de início.");
 timer=setInterval(tick,dropMs);
}

function build() {
 const root=$("tetris");
 if(root.dataset.ready) return;
 root.dataset.ready="1";

 root.innerHTML=`
 <style>
 #tetris{width:100%;max-width:720px;margin:0 auto;color:var(--texto)}
 .tboards{display:grid;grid-template-columns:1fr 1fr;gap:10px}
 .tplayer{text-align:center;min-width:0;background:var(--card);padding:8px;border-radius:12px}
 .tplayer b{display:block;margin-bottom:5px;font-size:14px}
 .tcanvas{width:100%;height:auto;display:block;background:#100c19;border:1px solid #59477d;border-radius:6px;touch-action:manipulation}
 .tstats{font-size:12px;color:var(--suave);margin-top:5px;min-height:18px}
 .tcontrols{display:flex;justify-content:center;gap:7px;flex-wrap:wrap;margin-top:10px}
 .tcontrols button{min-width:48px;min-height:44px;font-size:19px;touch-action:manipulation}
 #tstatus{text-align:center;color:var(--suave);padding:9px;min-height:38px}
 .tplayer{position:relative}
 .tevelyn-balao{
   position:absolute;z-index:5;left:5px;right:5px;top:34px;
   background:#21172f;border:2px solid #b47ae8;border-radius:13px;
   padding:12px;color:#fff;font-size:17px;font-weight:bold;
   line-height:1.4;overflow-wrap:anywhere;text-align:center;
   box-shadow:0 4px 18px #0009;pointer-events:none;
   opacity:0;visibility:hidden;transform:translateY(-8px);
   transition:opacity .25s,transform .25s,visibility .25s;
 }
 .tevelyn-balao.visivel{
   opacity:1;visibility:visible;transform:translateY(0);
 }
 @media(max-width:390px){.tboards{gap:6px}.tplayer{padding:5px}.tplayer b{font-size:12px}.tstats{font-size:10px}}
 </style>

 <div class="tboards">
  <div class="tplayer">
   <b>🩵 LUIGI</b>
   <canvas id="tluigi" class="tcanvas" width="200" height="400"></canvas>
   <div id="tscore" class="tstats">0 pontos</div>
  </div>
  <div class="tplayer">
   <b>💜 EVELYN (IA)</b>
   <div id="tevelyn-balao" class="tevelyn-balao"></div>
   <canvas id="tevelyn" class="tcanvas" width="200" height="400"></canvas>
   <div id="escore" class="tstats">0 pontos</div>
  </div>
 </div>

 <div id="tstatus">Preparando a batalha...</div>
 <div style="text-align:center;margin:8px">
  <label for="tdificuldade">Inteligência da Evelyn: </label>
  <select id="tdificuldade" style="padding:8px;border-radius:8px;background:var(--card);color:var(--texto)">
   <option value="facil">Fácil</option>
   <option value="normal" selected>Normal</option>
   <option value="dificil">Difícil</option>
   <option value="insana">Insana</option>
  </select>
 </div>

 <div class="tcontrols">
  <button class="sec" id="tl">◀</button>
  <button class="sec" id="tr">▶</button>
  <button class="sec" id="td">▼</button>
  <button class="sec" id="trot">⟳</button>
  <button class="sec" id="thard">⤓</button>
 </div>

 <div class="tstats" style="text-align:center">
 Controles: ← → mover · ↓ descer · ↑ girar · espaço queda rápida
 </div>`;

 $("tdificuldade").value=dificuldadeIA;
 $("tdificuldade").onchange=e=>{
  dificuldadeIA=e.target.value;
  const nomes={facil:"Fácil",normal:"Normal",dificil:"Difícil",insana:"Insana"};
  $("tstatus").textContent="Evelyn agora está jogando no nível "+nomes[dificuldadeIA]+".";
  if(players && players[1]) aiMove(players[1]);
  render();
 };
 $("tl").onclick=()=>{move(players[0],-1,0);render()};
 $("tr").onclick=()=>{move(players[0],1,0);render()};
 $("td").onclick=()=>{if(!move(players[0],0,1))place(players[0]);render()};
 $("trot").onclick=()=>{rotatePiece(players[0]);render()};
 $("thard").onclick=()=>hardDrop(players[0]);
}

function key(e) {
 if(!active || jogo!=="tetris" || over) return;
 const p=players[0];
 let handled=true;

 switch(e.key) {
  case "ArrowLeft": move(p,-1,0); break;
  case "ArrowRight": move(p,1,0); break;
  case "ArrowDown": if(!move(p,0,1))place(p); break;
  case "ArrowUp":
  case "x": rotatePiece(p); break;
  case " ": hardDrop(p); break;
  default: handled=false;
 }

 if(handled) {
  e.preventDefault();
  render();
 }
}

document.addEventListener("keydown",key);

window.tetrisContexto=()=>{
 if(!players) return "Tetris ainda não começou.";
 return `Batalha de Tetris. Luigi: ${players[0].score} pontos e ${players[0].lines} linhas. Evelyn: ${players[1].score} pontos e ${players[1].lines} linhas. ${over?"Partida encerrada.":"Partida em andamento."}`;
};

window.tetrisAtivar=()=>{
 build();
 $("tetris").style.display="block";
 start();
};

window.tetrisDesativar=()=>{
 active=false;
 clearInterval(timer);
 timer=null;
};

window.tetrisReset=()=>{
 if(jogo==="tetris") start();
};

})();

