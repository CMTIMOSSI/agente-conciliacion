"""Genera docs/demo/index.html: un visor autocontenido de investigaciones y evals.

No necesita servidor ni base de datos: los datos van embebidos. Se puede publicar en
GitHub Pages (carpeta docs/) y mostrar desde el celular en una entrevista.
"""
import base64
import json

from . import escenarios, trazas
from .config import RAIZ

SALIDA = RAIZ / "docs" / "demo" / "index.html"


def _evals() -> list[dict]:
    resultados = []
    for ruta in sorted((RAIZ / "evals").glob("resultados*.json")):
        try:
            resultados.append(json.loads(ruta.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return resultados


def _fuentes() -> str:
    """Public Sans (SIL OFL) incrustada: el visor funciona sin internet."""
    reglas = []
    for peso in (400, 600, 800):
        ruta = RAIZ / "conciliacion" / "recursos" / f"public-sans-latin-{peso}-normal.woff2"
        if ruta.exists():
            b64 = base64.b64encode(ruta.read_bytes()).decode()
            reglas.append(f"@font-face{{font-family:'Public Sans';font-weight:{peso};font-display:swap;"
                          f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return "\n".join(reglas)


def generar() -> str:
    datos = {
        "trazas": [{k: v for k, v in t.items() if k != "_archivo"} for t in trazas.leer_todas()],
        "evals": _evals(),
        "escenarios": escenarios.DESCRIPCIONES,
    }
    incrustado = json.dumps(datos, ensure_ascii=False, default=str).replace("<", "\\u003c")
    html = PLANTILLA.replace("/*__DATOS__*/null", incrustado).replace("/*__FUENTES__*/", _fuentes())
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(html, encoding="utf-8")
    return str(SALIDA)


PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agente de conciliación — visor de investigaciones</title>
<meta name="claude:search" content="Visor de investigaciones de un agente de IA que explica diferencias de conciliación entre la cartera de préstamos del core y el mayor contable. Se elige un escenario y se ve el puente de conciliación, la comparación contra SQL y la respuesta esperada, y la investigación paso a paso. Incluye una matriz de evals. Estilo de libro contable sobrio.">
<style>
/*__FUENTES__*/
:root{
  --papel:#EEF2EE; --hoja:#FFFFFF; --tinta:#1F2A44; --tinta-suave:#55607A;
  --rojo:#B3261E; --verde:#2E7D5B; --ocre:#B8901C; --linea:#C9D3CB; --linea-fuerte:#9AA89E;
  --s1:4px; --s2:8px; --s3:16px; --s4:24px; --s5:40px; --s6:64px;
}
*{box-sizing:border-box}
html{font-family:"Public Sans",system-ui,sans-serif;color:var(--tinta);background:var(--papel);
  font-size:16px;line-height:1.5;font-variant-numeric:tabular-nums}
body{margin:0}
a{color:inherit}
:focus-visible{outline:3px solid var(--verde);outline-offset:2px}
header.top{display:flex;flex-wrap:wrap;gap:var(--s3);align-items:baseline;justify-content:space-between;
  padding:var(--s4) var(--s5);border-bottom:2px solid var(--tinta);background:var(--hoja)}
header.top h1{font-size:1.25rem;font-weight:800;margin:0;letter-spacing:-.01em}
header.top p{margin:0;color:var(--tinta-suave);font-size:.9rem;max-width:62ch}
nav.vistas{display:flex;gap:var(--s2)}
nav.vistas button{font:inherit;font-weight:600;border:1.5px solid var(--tinta);background:var(--hoja);
  color:var(--tinta);padding:6px 14px;border-radius:2px;cursor:pointer}
nav.vistas button[aria-pressed="true"]{background:var(--tinta);color:var(--hoja)}
.layout{display:grid;grid-template-columns:260px 1fr;min-height:calc(100vh - 90px)}
aside{border-right:1px solid var(--linea);padding:var(--s4) var(--s3);background:#E4EAE5}
aside h2{font-size:.85rem;font-weight:600;color:var(--tinta-suave);margin:0 0 var(--s2) var(--s2)}
.esc{display:grid;grid-template-columns:2.6em 1fr auto;gap:var(--s2);align-items:start;width:100%;text-align:left;
  font:inherit;font-size:.9rem;background:none;border:0;border-left:3px solid transparent;padding:var(--s2);
  cursor:pointer;color:var(--tinta)}
.esc:hover{background:#D9E2DB}
.esc[aria-current="true"]{background:var(--hoja);border-left-color:var(--tinta)}
.esc b{font-weight:800}
.marca{font-weight:800}
.ok{color:var(--verde)} .mal{color:var(--rojo)} .gris{color:var(--tinta-suave)}
main{padding:var(--s5);max-width:1100px;min-width:0}
.tabla{overflow-x:auto}
.aviso{border:1.5px dashed var(--ocre);background:#FBF6E6;padding:var(--s2) var(--s3);margin-bottom:var(--s4);font-size:.9rem}
h2.titulo{font-size:2rem;line-height:1.15;font-weight:800;margin:0 0 var(--s2);letter-spacing:-.02em;max-width:30ch}
.bajada{font-size:1.1rem;color:var(--tinta-suave);margin:0 0 var(--s4);max-width:70ch}
.meta{display:flex;flex-wrap:wrap;gap:var(--s4);font-size:.85rem;color:var(--tinta-suave);margin-bottom:var(--s5)}
.meta strong{display:block;color:var(--tinta);font-size:1.05rem}
select{font:inherit;padding:4px 8px;border:1px solid var(--linea-fuerte);background:var(--hoja);color:var(--tinta)}
section{margin-bottom:var(--s6)}
section>h3{font-size:1.15rem;font-weight:800;margin:0 0 var(--s1)}
section>p.ayuda{margin:0 0 var(--s3);color:var(--tinta-suave);font-size:.9rem;max-width:72ch}
/* Puente de conciliación */
.puente{background:var(--hoja);border:1px solid var(--linea);padding:var(--s4);margin-bottom:var(--s3)}
.puente h4{margin:0 0 var(--s3);font-size:1rem}
.fila{display:grid;grid-template-columns:minmax(180px,260px) 1fr 120px;gap:var(--s3);align-items:center;
  padding:6px 0;border-bottom:1px solid var(--linea)}
.fila:last-child{border-bottom:0}
.fila .rotulo{font-size:.9rem}
.fila .rotulo small{display:block;color:var(--tinta-suave);font-size:.78rem}
.pista{position:relative;height:22px}
.pista .cero{position:absolute;top:-6px;bottom:-6px;width:0;border-left:1.5px solid var(--tinta)}
.seg{position:absolute;top:3px;height:16px;transform-origin:left;animation:crecer .5s ease-out both}
.seg.pos{background:var(--verde)} .seg.neg{background:var(--rojo)}
.seg.res{background:repeating-linear-gradient(135deg,var(--ocre) 0 4px,#E9D9A6 4px 8px)}
.seg.total{background:var(--tinta);top:1px;height:20px}
.fila.total{border-top:2px solid var(--tinta);margin-top:4px;font-weight:800}
.importe{text-align:right;font-weight:600}
.importe.neg{color:var(--rojo)}
@keyframes crecer{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@media (prefers-reduced-motion:reduce){.seg{animation:none}}
.cuadra{font-size:.85rem;margin-top:var(--s2)}
/* tablas */
table{border-collapse:collapse;width:100%;background:var(--hoja);font-size:.9rem}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--linea);vertical-align:top}
th{font-weight:600;color:var(--tinta-suave);border-bottom:1.5px solid var(--tinta)}
td.num{text-align:right}
/* investigación */
ol.pasos{list-style:none;margin:0;padding:0;counter-reset:p}
ol.pasos li{position:relative;padding:0 0 var(--s3) 48px}
ol.pasos li::before{counter-increment:p;content:counter(p);position:absolute;left:0;top:0;width:30px;height:30px;
  border:1.5px solid var(--tinta);border-radius:50%;display:grid;place-items:center;font-weight:800;font-size:.85rem;background:var(--hoja)}
ol.pasos li::after{content:"";position:absolute;left:15px;top:32px;bottom:0;border-left:1.5px solid var(--linea-fuerte)}
ol.pasos li:last-child::after{display:none}
.paso{background:var(--hoja);border:1px solid var(--linea);padding:var(--s2) var(--s3)}
.razon{margin:4px 0 6px;max-width:75ch}
.razon q{font-style:italic}
.paso+.paso{margin-top:6px}
.paso .herr{font-weight:800}
.paso .args{color:var(--tinta-suave);font-size:.85rem;word-break:break-word}
.paso.error{border-color:var(--rojo)}
.paso.entrega{border:2px solid var(--tinta)}
details summary{cursor:pointer;font-size:.85rem;color:var(--tinta-suave);margin-top:4px}
pre{white-space:pre-wrap;word-break:break-word;font-size:.78rem;background:#F5F7F5;padding:var(--s2);max-height:320px;overflow:auto;margin:var(--s1) 0 0}
.causa{background:var(--hoja);border:1px solid var(--linea);border-left:4px solid var(--verde);padding:var(--s3);margin-bottom:var(--s2)}
.causa.neg{border-left-color:var(--rojo)}
.causa .cab{display:flex;justify-content:space-between;gap:var(--s3);font-weight:800}
.causa p{margin:var(--s1) 0 var(--s2)}
.evid{display:flex;flex-wrap:wrap;gap:6px}
.evid span{border:1px solid var(--linea-fuerte);padding:1px 8px;font-size:.8rem;background:#F5F7F5}
.vacio{padding:var(--s5);background:var(--hoja);border:1px solid var(--linea);max-width:70ch}
.matriz td.celda{text-align:center;font-weight:800}
@media (max-width:820px){
  header.top{padding:var(--s3)}
  .layout{grid-template-columns:minmax(0,1fr)}
  aside{border-right:0;border-bottom:1px solid var(--linea);padding:var(--s2)}
  aside h2{display:none}
  #lista{display:flex;overflow-x:auto;gap:4px}
  .esc{display:flex;gap:4px;width:auto;flex:none;border-left:0;border-bottom:3px solid transparent}
  .esc[aria-current="true"]{border-bottom-color:var(--tinta)}
  .esc span:not(.marca){display:none}
  main{padding:var(--s4) var(--s3)}
  .fila{grid-template-columns:1fr 90px}
  .fila .pista{grid-column:1/-1;grid-row:2}
  h2.titulo{font-size:1.6rem}
}
</style>
</head>
<body>
<header class="top">
  <div>
    <h1>Agente de conciliación: core vs contabilidad</h1>
    <p>Cómo un agente de IA explica por qué no cierra la cartera de préstamos contra el mayor, con evidencia y sin contabilizar nada.</p>
  </div>
  <nav class="vistas" aria-label="Vistas">
    <button id="v-inv" aria-pressed="true">Investigaciones</button>
    <button id="v-evals" aria-pressed="false">Evals</button>
  </nav>
</header>
<div class="layout">
  <aside aria-label="Escenarios"><h2>Escenarios</h2><div id="lista"></div></aside>
  <main id="main"></main>
</div>
<script>
const DATOS = /*__DATOS__*/null;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = n => Number(n).toLocaleString("es-AR",{minimumFractionDigits:0,maximumFractionDigits:2});
const NOMBRES = {cambio_estado_cierre:"Cambio de estado en el cierre",duplicado_sin_reversar:"Duplicado sin reversar",
  no_contabilizada:"Operación no contabilizada",asiento_manual_sin_correlato:"Asiento manual sin correlato",
  parametria_incorrecta:"Parametría incorrecta",otra:"Otra causa (no prevista)",residuo:"Residuo no explicado"};
const ORIGEN = {ejemplo:"Traza de ejemplo guionada: las herramientas se ejecutaron de verdad, pero las decisiones las tomó un guion, no un modelo.",
  demo:"Corrida real del comando demo.", evals:"Corrida real de las evals."};

const porEsc = {};
for (const t of DATOS.trazas) (porEsc[t.escenario] ??= []).push(t);
for (const k in porEsc) porEsc[k].sort((a,b)=> (b.origen!=="ejemplo") - (a.origen!=="ejemplo") || b.fecha.localeCompare(a.fecha));
let actual = Object.keys(DATOS.escenarios).find(e => porEsc[e]) || "E1";
let indice = 0;

function lista(){
  $("#lista").innerHTML = Object.entries(DATOS.escenarios).map(([e,d]) => {
    const t = porEsc[e]?.[0];
    const m = !t ? '<span class="marca gris" title="Sin trazas">·</span>'
      : t.puntaje.acierto ? '<span class="marca ok" aria-label="acierto">✓</span>' : '<span class="marca mal" aria-label="falla">✗</span>';
    return `<button class="esc" data-e="${e}" aria-current="${e===actual}"><b>${e}</b><span>${esc(d)}</span>${m}</button>`;
  }).join("");
  document.querySelectorAll(".esc").forEach(b => b.onclick = () => { actual = b.dataset.e; indice = 0; vista("inv"); });
}

function puente(cuenta, esperado){
  const filas = cuenta.causas.map(c => ({rot:NOMBRES[c.tipo]||c.tipo, sub:c.evidencia.slice(0,2).join(", "), m:c.monto, cls:c.monto>=0?"pos":"neg"}));
  if (Math.abs(cuenta.residuo_no_explicado) >= 0.01) filas.push({rot:"Residuo no explicado", sub:"sin evidencia suficiente", m:cuenta.residuo_no_explicado, cls:"res"});
  let acum = 0; const pts = [0];
  for (const f of filas){ f.desde = acum; acum += f.m; f.hasta = acum; pts.push(acum); }
  pts.push(cuenta.diferencia);
  const min = Math.min(...pts), max = Math.max(...pts), rango = (max-min) || 1;
  const x = v => ((v-min)/rango*100);
  const barra = (a,b,cls) => `<div class="pista"><div class="cero" style="left:${x(0)}%"></div><div class="seg ${cls}" style="left:${x(Math.min(a,b))}%;width:${Math.max(Math.abs(b-a)/rango*100,.6)}%"></div></div>`;
  const cuadra = Math.abs(acum - cuenta.diferencia) < 0.01;
  return `<div class="puente"><h4>Cuenta ${esc(cuenta.cuenta)}</h4>
    ${filas.map(f => `<div class="fila"><div class="rotulo">${esc(f.rot)}<small>${esc(f.sub)}</small></div>${barra(f.desde,f.hasta,f.cls)}<div class="importe ${f.m<0?"neg":""}">${fmt(f.m)}</div></div>`).join("")
      || `<div class="fila"><div class="rotulo">Sin causas informadas</div><div></div><div></div></div>`}
    <div class="fila total"><div class="rotulo">Diferencia (mayor − core)</div>${barra(0,cuenta.diferencia,"total")}<div class="importe ${cuenta.diferencia<0?"neg":""}">${fmt(cuenta.diferencia)}</div></div>
    <p class="cuadra ${cuadra?"ok":"mal"}">${cuadra?"Cuadra: causas + residuo = diferencia.":"No cuadra."}</p></div>`;
}

function comparacion(t){
  const filas = [];
  const add = (fuente, tipo, cuenta, monto) => {
    let f = filas.find(x => x.tipo===tipo && x.cuenta===cuenta);
    if (!f) filas.push(f = {tipo, cuenta});
    f[fuente] = (f[fuente]||0) + monto;
  };
  for (const e of t.esperado) add("esp", e.causa, e.cuenta, e.monto);
  for (const c of (t.workflow?.cuentas||[])) { for (const x of c.causas) add("wf", x.tipo, c.cuenta, x.monto);
    if (Math.abs(c.residuo_no_explicado)>=.01) add("wf","residuo",c.cuenta,c.residuo_no_explicado); }
  for (const c of t.informe.cuentas) { for (const x of c.causas) add("ag", x.tipo, c.cuenta, x.monto);
    if (Math.abs(c.residuo_no_explicado)>=.01) add("ag","residuo",c.cuenta,c.residuo_no_explicado); }
  const celda = (v, ref) => v===undefined ? '<td class="num gris">—</td>'
    : `<td class="num ${ref!==undefined && Math.abs(v-ref)<=1 ? "ok":"mal"}">${fmt(v)}</td>`;
  return `<div class="tabla"><table><thead><tr><th>Causa</th><th>Cuenta</th><th class="num">Esperado</th><th class="num">Solo SQL</th><th class="num">Agente</th></tr></thead><tbody>
    ${filas.map(f => `<tr><td>${esc(NOMBRES[f.tipo]||f.tipo)}</td><td>${esc(f.cuenta)}</td><td class="num">${f.esp===undefined?'<span class="gris">—</span>':fmt(f.esp)}</td>${celda(f.wf,f.esp)}${celda(f.ag,f.esp)}</tr>`).join("")}
    </tbody></table></div>`;
}

function pasos(t){
  // Un paso = una decisión del modelo: lo que razonó + las herramientas que pidió.
  const grupos = []; let g = null;
  for (const p of t.pasos){
    if (p.tipo==="modelo"){ g = {razon:p.texto, seg:p.segundos, forzado:p.forzado, llamadas:[]}; grupos.push(g); }
    else if (p.tipo==="recordatorio"){ grupos.push({aviso:p.texto, llamadas:[]}); g = null; }
    else { if (!g){ g = {llamadas:[]}; grupos.push(g); } g.llamadas.push(p); }
  }
  const llamada = p => {
    if (p.tipo==="entrega") return `<div class="paso entrega ${p.es_error?"error":""}"><span class="herr">${p.es_error?"Informe rechazado por la validación":"Entrega el informe: aceptado por la validación"}</span>${p.es_error?`<p class="mal">${esc(p.resultado)}</p>`:""}</div>`;
    const args = Object.entries(p.argumentos||{}).map(([k,v]) => `${esc(k)}=${esc(typeof v==="object"?JSON.stringify(v):v)}`).join(", ");
    let res = p.resultado; try { res = JSON.stringify(JSON.parse(p.resultado), null, 1); } catch(e){}
    return `<div class="paso ${p.es_error?"error":""}"><span class="herr">${esc(p.nombre)}</span> <span class="args">${args}</span>
      <details><summary>Ver lo que devolvió${p.es_error?" (error)":""}</summary><pre>${esc(res)}</pre></details></div>`;
  };
  return `<ol class="pasos">${grupos.map(gr => gr.aviso ? `<li><div class="paso error">${esc(gr.aviso)}</div></li>` :
    `<li>${gr.razon ? `<p class="razon"><q>${esc(gr.razon)}</q>${gr.seg>=1?` <span class="gris">${gr.seg}s</span>`:""}</p>`:""}${gr.forzado?'<p class="mal razon">Límite de pasos alcanzado: solo puede entregar.</p>':""}${gr.llamadas.map(llamada).join("")}</li>`).join("")}</ol>`;
}

function causas(t){
  return t.informe.cuentas.map(c => c.causas.map(x => `<div class="causa ${x.monto<0?"neg":""}">
    <div class="cab"><span>${esc(NOMBRES[x.tipo]||x.tipo)} · cuenta ${esc(c.cuenta)}</span><span class="${x.monto<0?"mal":""}">${fmt(x.monto)}</span></div>
    <p>${esc(x.descripcion)}</p><div class="evid">${x.evidencia.map(e => `<span>${esc(e)}</span>`).join("")}</div></div>`).join("")).join("")
    || '<p class="gris">El agente no informó causas: toda la diferencia quedó como residuo.</p>';
}

function investigacion(){
  const lista_t = porEsc[actual];
  if (!lista_t) { $("#main").innerHTML = `<h2 class="titulo">${actual}: ${esc(DATOS.escenarios[actual])}</h2>
    <div class="vacio">Todavía no hay trazas de este escenario. Generalas con <code>python -m conciliacion demo ${actual}</code> o con las evals, y volvé a correr <code>python -m conciliacion visor</code>.</div>`; return; }
  const t = lista_t[indice];
  const i = t.informe, ok = t.puntaje.acierto;
  const total = i.cuentas.reduce((s,c)=>s+Math.abs(c.diferencia),0);
  const resid = i.cuentas.reduce((s,c)=>s+Math.abs(c.residuo_no_explicado),0);
  const bajada = !i.cuentas.length ? "No había diferencias: el código no llamó al agente." :
    resid < .01 ? `El agente explicó toda la diferencia con evidencia, en ${i.pasos} consultas.` :
    `El agente dejó ${fmt(resid)} sin explicar de ${fmt(total)} en valor absoluto.`;
  $("#main").innerHTML = `
    ${t.origen==="ejemplo" ? `<div class="aviso">${ORIGEN.ejemplo}</div>` : ""}
    <h2 class="titulo">${actual}: ${esc(t.descripcion)}</h2>
    <p class="bajada">${bajada} <span class="${ok?"ok":"mal"}">${ok?"Coincide con la respuesta esperada.":"No coincide con la respuesta esperada."}</span></p>
    <div class="meta">
      <div><strong>${esc(t.modelo)}</strong>modelo</div>
      <div><strong>${i.pasos}</strong>consultas a herramientas</div>
      <div><strong>${i.latencia_s}s</strong>duración</div>
      <div><strong>${fmt((i.tokens_entrada||0)+(i.tokens_salida||0))}</strong>tokens</div>
      <div><strong>USD ${i.costo_usd}</strong>costo</div>
      <div><strong>${i.ajustes_propuestos.length}</strong>ajustes en borrador</div>
      ${lista_t.length>1 ? `<div><label>Corrida<br><select id="sel">${lista_t.map((x,k)=>`<option value="${k}" ${k===indice?"selected":""}>${esc(x.modelo)} · ${esc(x.fecha.replace("T"," "))} · ${x.origen}</option>`).join("")}</select></label></div>` : ""}
    </div>
    <section><h3>Cómo se explica la diferencia</h3>
      <p class="ayuda">Puente de conciliación: cada causa suma o resta hasta llegar a la diferencia. Verde suma, rojo resta, rayado es lo que quedó sin explicar.</p>
      ${i.cuentas.map(c => puente(c)).join("") || '<p class="gris">Sin diferencias.</p>'}</section>
    <section><h3>Agente vs solo SQL vs respuesta esperada</h3>
      <p class="ayuda">"Solo SQL" son los chequeos conocidos C1–C5, sin IA. En verde lo que coincide con lo esperado.</p>${comparacion(t)}</section>
    <section><h3>Causas informadas y su evidencia</h3>${causas(t)}</section>
    <section><h3>La investigación, paso a paso</h3>
      <p class="ayuda">Cada consulta es de solo lectura. El informe final lo valida el código: si no cuadra o falta evidencia, se rechaza.</p>${pasos(t)}</section>`;
  const s = $("#sel"); if (s) s.onchange = () => { indice = +s.value; investigacion(); };
}

function evals(){
  const tabs = DATOS.evals;
  if (!tabs.length) { $("#main").innerHTML = `<div class="vacio">Todavía no hay resultados. Corré <code>python -m conciliacion evals</code>.</div>`; return; }
  const columnas = [];
  for (const r of tabs) for (const f of r.filas) { const k = f.modo==="workflow" ? "Solo SQL" : r.titulo; if (!columnas.includes(k)) columnas.push(k); }
  const celdas = {};
  for (const r of tabs) for (const f of r.filas) { const k = f.modo==="workflow" ? "Solo SQL" : r.titulo; celdas[f.escenario+"|"+k] = f; }
  const resueltos = k => Object.keys(DATOS.escenarios).filter(e => { const f = celdas[e+"|"+k]; return f && f.aciertos===f.corridas; }).length;
  $("#main").innerHTML = `<h2 class="titulo">¿Dónde aporta el agente?</h2>
    <p class="bajada">Los mismos ${Object.keys(DATOS.escenarios).length} escenarios, con respuesta conocida, resueltos solo con SQL y con el agente. Un escenario cuenta como resuelto si acierta en todas sus corridas.</p>
    <div class="tabla"><table class="matriz"><thead><tr><th>Escenario</th>${columnas.map(c=>`<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>
    ${Object.entries(DATOS.escenarios).map(([e,d]) => `<tr><td><b>${e}</b> ${esc(d)}</td>${columnas.map(c => { const f = celdas[e+"|"+c];
      return !f ? '<td class="celda gris">—</td>' : `<td class="celda ${f.aciertos===f.corridas?"ok":f.aciertos?"":"mal"}">${f.aciertos}/${f.corridas}${f.modo==="hibrido"?`<br><small class="gris">${(f.pasos||(f.tokens_entrada||0))?`${f.pasos.toFixed(1)} pasos · ${fmt((f.tokens_entrada||0)+(f.tokens_salida||0))} tokens · ${f.latencia_s.toFixed(0)}s`:"sin modelo"}</small>`:""}</td>`; }).join("")}</tr>`).join("")}
    <tr><td><b>Resueltos</b></td>${columnas.map(c=>`<td class="celda">${resueltos(c)}/${Object.keys(DATOS.escenarios).length}</td>`).join("")}</tr></tbody></table></div>
    <p class="ayuda" style="margin-top:16px">${Object.keys(DATOS.escenarios).length} escenarios sirven para encontrar patrones de falla, no para afirmar un porcentaje de precisión.</p>`;
}

function vista(v){
  $("#v-inv").setAttribute("aria-pressed", v==="inv"); $("#v-evals").setAttribute("aria-pressed", v==="evals");
  lista(); v==="inv" ? investigacion() : evals();
}
$("#v-inv").onclick = () => vista("inv"); $("#v-evals").onclick = () => vista("evals");
vista("inv");
</script>
</body>
</html>
"""
