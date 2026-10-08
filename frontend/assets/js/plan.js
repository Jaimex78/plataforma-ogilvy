// Plan de medios de Jumbo · interfaz. Se carga solo al entrar a #/plan (import dinámico desde app.js).
// Recibe de app.js lo que necesita (api, shell, toast...) para no depender del orden de carga ni repetir código.
// Pensada para personas que no son técnicas: pasos numerados, cada cosa explicada y las piezas cerradas hasta que se abren.
let X = null;      // contexto de app.js
let P = null;      // plan abierto
let abierto = {};  // qué desplegables abrió la persona, para no cerrárselos al repintar

const pesos = v => v ? '$' + Number(v).toLocaleString('es-CO') : '';
const palabras = t => (String(t || '').match(/[\wÁÉÍÓÚÜÑáéíóúüñ$%.,'-]+/g) || []).length;
const corto = (t, n) => { t = String(t || '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n - 1).trimEnd() + '…' : t; };
const OK = '<svg class="i" viewBox="0 0 24 24"><path d="M4 12l5 5 11-11"/></svg>';

const ICONO = {
  spot: '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/>',
  cuna: '<rect x="3" y="9" width="18" height="11" rx="2"/><path d="M7 9l9-5"/><circle cx="9" cy="14.5" r="2.5"/><path d="M15 13h3M15 16h3"/>',
  digital: '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
  otro: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>',
};

// Ayuda de cada campo, en palabras sencillas.
const AYUDA = {
  locucion: 'Es el texto que lee el locutor. Escribe los números con cifras (14 de octubre, $779.900).',
  ap_titular: 'La frase que llama la atención. Corta y sin precios.',
  ap_apoyo: 'Una línea extra, solo si hace falta. Puede quedar vacía.',
  pr_titular: 'Lo más importante de la oferta, en pocas palabras.',
  pr_oferta: 'Cómo se paga o qué beneficio trae (por ejemplo, «pagando con Tarjeta Cencosud»). Los precios ya salen del Excel.',
  pr_detalle: 'Qué incluye: productos, marcas o características.',
  pr_nota: 'Un dato corto de apoyo (unidades, «combínalos como quieras»). Puede quedar vacío.',
  ci_texto: 'La invitación final para ir a Jumbo.',
  ci_url: 'El enlace del botón. Déjalo vacío si la oferta es solo en tienda: entonces no lleva botón.',
  asunto: 'Lo primero que lee la persona en su bandeja de correo. Máximo 60 letras.',
  preheader: 'El texto gris que acompaña al asunto en la bandeja. Máximo 90 letras.',
  hero_titular: 'El título grande de la portada del mail.',
  hero_apoyo: 'Una línea debajo del título, por ejemplo la vigencia. Puede quedar vacía.',
  cta: 'El texto del botón que cierra el mail.',
};
const ayudaDe = (clave, z) => {
  if (AYUDA[clave]) return AYUDA[clave];
  const m = clave.match(/^b(\d+)_(titular|texto)$/);
  if (!m) return '';
  const llamado = z.dinamicas[+m[1] - 1]?.llamado;
  return m[2] === 'titular' ? (llamado ? 'El título de este bloque.' : 'Un gancho corto sobre el producto. Puede quedar vacío si el producto se explica solo.')
    : (llamado ? 'El texto de este bloque.' : 'Una línea de apoyo sobre el producto. El precio y la ficha ya salen del Excel.');
};
const MAXIMO = { asunto: 60, preheader: 90 };
const GRUPO_AYUDA = {
  'Pantalla 1 · Apertura': 'Lo primero que se ve. Una frase que llame la atención.',
  'Pantalla 2 · Producto y oferta': 'Muestra el producto o la oferta. Los precios salen del Excel.',
  'Pantalla 3 · Cierre': 'Invita a ir a Jumbo.',
  'Mail': 'Lo que se ve en la bandeja de entrada, antes de abrir el correo.',
  'Portada': 'La parte de arriba del mail.',
  'Cierre': 'El botón del final.',
};

const ORIGEN = { ia: ['ok', 'Propuesta de IA'], muestra: ['rev', 'Texto de ejemplo'], editado: ['azul', 'Editada por ti'] };
const ORIGEN_V = { ia: 'IA', muestra: 'Ejemplo', editado: 'Editada por ti' };

export function montar(ctx, h) {
  X = ctx;
  const m = h.match(/^#\/plan\/(\d+)/);
  return m ? vistaDetalle(+m[1]) : vistaLista();
}

// ---------------------------------------------------------------- lista y subida
async function vistaLista() {
  const items = await X.api('/plan');
  const EST = { limpio: 'Por generar', generando: 'Escribiendo', listo: 'Con propuestas', error: 'Con error' };
  X.shell(`${X.tit('Jumbo', 'Plan de <b>medios</b>')}
    <div class="hola"><div><b>Sube el Excel que manda Jumbo</b><span>La plataforma deja solo lo de Jumbo, propone el texto de cada pieza y arma un boceto en grises para guiar el diseño. Tú lo revisas, lo ajustas y descargas el Excel.</span></div></div>
    <label class="zona" id="zPlan"><strong>Arrastra aquí el Excel del plan de medios</strong><span class="sm muted">O haz clic para buscarlo. Tiene que ser un archivo .xlsx con las hojas del cliente: Comercial, Cuña, Digital, Mail...</span><input type="file" accept=".xlsx"></label>
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin:40px 0 12px"><h2 class="s" style="margin:0">Planes anteriores</h2></div>
    ${items.length ? `<table class="t"><tr><th>Cuándo</th><th>Archivo</th><th>Quién</th><th>Piezas</th><th>Estado</th><th></th></tr>
      ${items.map(p => `<tr><td class="xs">${X.fecha(p.creado_en, true)}</td><td><b>${X.esc(p.nombre)}</b></td><td>${X.esc(p.autor || '')}</td><td>${p.piezas}</td>
        <td>${X.esc(EST[p.estado] || p.estado)}</td><td style="white-space:nowrap">${p.exportado_en ? `<a class="btn sm ghost" href="/api/plan/${p.id}/excel">Descargar Excel</a> ` : ''}<a class="btn sm ghost" href="#/plan/${p.id}">Abrir</a></td></tr>`).join('')}</table>`
      : '<p class="muted">Todavía no has subido ningún plan.</p>'}`, 'm-plan_medios');
  const z = X.$('zPlan'), inp = z.querySelector('input');
  const subir = async f => {
    if (!f) return;
    if (!/\.xlsx$/i.test(f.name)) return X.toast('Sube un archivo .xlsx. Si es un .xls antiguo, ábrelo en Excel y guárdalo como .xlsx.', true);
    z.classList.add('sobre'); z.querySelector('strong').textContent = 'Leyendo el Excel…';
    try {
      const fd = new FormData(); fd.append('archivo', f);
      const r = await X.api('/plan', { method: 'POST', form: fd });
      X.go('#/plan/' + r.id);
    } catch (e) { X.toast(e.message, true); z.classList.remove('sobre'); z.querySelector('strong').textContent = 'Arrastra aquí el Excel del plan de medios'; }
  };
  inp.onchange = () => subir(inp.files[0]);
  ['dragover', 'dragenter'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', e => subir(e.dataTransfer.files[0]));
}

// ---------------------------------------------------------------- plan abierto
async function vistaDetalle(id) {
  P = await X.api('/plan/' + id);
  abierto = {};
  pintar();
  if (P.estado === 'generando') vigilar();
}

function vigilar() {
  X.poll(async () => {
    try {
      const e = await X.api(`/plan/${P.id}/estado`);
      const b = document.querySelector('#progreso i'), t = X.$('progresoTxt');
      if (b) b.style.width = Math.round(e.progreso * 100) + '%';
      if (t) t.textContent = e.mensaje;
      if (e.estado !== 'generando') { X.parar(); P = await X.api('/plan/' + P.id); pintar(); }
    } catch (x) { X.toast(x.message, true); }
  }, 1200);
}

function pintar() {
  X.shell(`<a class="sm volver" href="#/plan">← Todos los planes</a>
    <div style="margin-top:12px">${X.tit('Jumbo · plan de medios', X.esc(P.nombre))}</div>
    ${pasos()}${guia()}${resumen()}${listaPiezas()}`, 'm-plan_medios');
  enlazar();
}

// --- en qué paso va la persona
const PASOS = ['Subir el Excel', 'Revisar lo de Jumbo', 'Generar propuestas', 'Leer y ajustar', 'Descargar el Excel'];
function paso() {
  if (P.estado === 'limpio') return 2;
  if (P.estado === 'generando') return 3;
  if (P.estado === 'error' && !P.piezas.some(z => z.copy)) return 3;
  return P.archivo_export ? 5 : 4;
}
function pasos() {
  const p = paso();
  return `<ol class="pasos" aria-label="Pasos">${PASOS.map((t, i) => `<li class="${i + 1 < p ? 'hecho' : i + 1 === p ? 'actual' : ''}"><span>${i + 1 < p ? OK : i + 1}</span>${t}</li>`).join('')}</ol>`;
}

// --- qué sigue: un cuadro con lo que toca hacer, dicho en sencillo
function guia() {
  const conCopy = P.piezas.filter(z => z.con_copy).length;
  const muestra = P.piezas.some(z => z.origen === 'muestra');
  const avisoMuestra = muestra ? '<div class="aviso warn" style="margin-top:14px">Algunos textos son <b>de ejemplo</b>: se armaron con plantillas porque todavía no hay una llave de OpenAI. Quien administra la pega en <b>Jumbo, Configuración, IA para los copys</b>. Después puedes pedir una propuesta de IA en cada pieza.</div>' : '';
  const arch = P.archivado_en && !P.archivo_export ? `<div class="aviso" style="margin-top:14px">Los archivos de este plan (el Excel del cliente y el que armó la plataforma) pasaron al backup el ${X.fecha(P.archivado_en)}. El plan sigue aquí y puedes volver a armar el Excel cuando quieras.</div>` : '';
  if (P.estado === 'generando') {
    return `<div class="guia"><h2>Paso 3 de 5 · Escribiendo las propuestas</h2><p>La IA está escribiendo el texto de cada pieza. Tarda menos de un minuto; no cierres esta página.</p>
      <div class="barra" id="progreso" style="margin:14px 0 8px"><i style="width:${Math.round(P.progreso * 100)}%"></i></div><span class="sm muted" id="progresoTxt">${X.esc(P.mensaje)}</span></div>`;
  }
  if (P.estado === 'limpio') {
    return `<div class="guia"><h2>Paso 2 de 5 · Revisa lo que quedó de Jumbo</h2>
      <p>Quité las filas de Metro y de otras marcas. Abajo ves qué piezas encontré. Si todo está bien, pulsa <b>«Generar propuestas»</b> y la IA escribe un texto para cada pieza.</p>
      ${conCopy ? '<div class="guia-bot"><button class="btn p" id="generar">Generar propuestas</button></div>'
        : '<div class="aviso warn" style="margin-top:12px">En este archivo no hay piezas de Jumbo que lleven texto (spot, cuña, digital o mail). Revisa el tipo de cada hoja en el resumen de abajo.</div>'}</div>`;
  }
  const err = P.estado === 'error' ? `<div class="aviso warn" style="margin-top:14px">${X.esc(P.mensaje)}</div>` : '';
  if (P.estado === 'error' && !P.piezas.some(z => z.copy)) {
    return `<div class="guia"><h2>Paso 3 de 5 · No se pudieron escribir las propuestas</h2><p>Revisa el mensaje de abajo. Si no lo entiendes, avisa a quien administra la plataforma.</p>${err}
      <div class="guia-bot"><button class="btn p" id="regenTodo">Reintentar</button></div></div>`;
  }
  if (P.archivo_export) {
    return `<div class="guia"><h2>Paso 5 de 5 · Descarga tu Excel</h2>
      <p>El Excel está listo (armado el ${X.fecha(P.exportado_en, true)}). Si cambias algo en las piezas, vuelve a armarlo para que lleve los cambios.</p>
      <div class="guia-bot"><a class="btn p" href="/api/plan/${P.id}/excel">Descargar Excel</a><button class="btn ghost" id="armar">Volver a armar el Excel</button></div>${err}${avisoMuestra}</div>`;
  }
  return `<div class="guia"><h2>Paso 4 de 5 · Lee y ajusta cada pieza</h2>
    <p>Abre cada pieza de la lista para leer lo que escribió la IA. Puedes cambiar el texto, pedir otra propuesta o volver a una anterior. Cuando termines, pulsa <b>«Armar el Excel»</b>.</p>
    <div class="guia-bot"><button class="btn p" id="armar">Armar el Excel</button>
      <button class="btn ghost" id="regenTodo">${P.estado === 'error' ? 'Reintentar' : 'Volver a generar todo'}</button></div>
    <p class="xs muted" style="margin-top:10px">«Volver a generar todo» escribe propuestas nuevas para todas las piezas. Las que tienen ahora no se pierden: quedan en «Versiones anteriores» de cada pieza.</p>${err}${arch}${avisoMuestra}</div>`;
}

// --- resumen de la limpieza (se abre solo cuando toca revisarlo)
function resumen() {
  const limpio = P.estado === 'limpio';
  const hojas = P.hojas.map(h => `<tr><td><b>${X.esc(h.nombre)}</b></td>
    <td>${limpio ? `<select data-hoja="${X.esc(h.nombre)}" aria-label="Qué es la hoja ${X.esc(h.nombre)}">${Object.entries(P.tipos).map(([k, v]) => `<option value="${k}" ${k === h.tipo ? 'selected' : ''}>${X.esc(v)}</option>`).join('')}</select>` : X.esc(P.tipos[h.tipo] || h.tipo)}
      ${h.tipo !== h.tipo_detectado ? '<span class="xs muted"> (lo cambiaste)</span>' : ''}</td>
    <td>${h.total}</td><td><b>${h.jumbo}</b></td></tr>`).join('');
  const abre = abierto.resumen ?? limpio;
  return `<details class="panel resumen" data-d="resumen" ${abre ? 'open' : ''}><summary><h2>Lo que quedó de Jumbo</h2>
      <span class="xs muted">${P.piezas.length} pieza${P.piezas.length === 1 ? '' : 's'} · ${P.descartadas} fila${P.descartadas === 1 ? '' : 's'} de otras marcas quitada${P.descartadas === 1 ? '' : 's'}</span></summary>
    <div class="resumen-cuerpo">
    <p class="sm muted" style="margin-bottom:14px">${P.descartadas ? `Quité <b>${P.descartadas}</b> fila${P.descartadas === 1 ? '' : 's'} de Metro y otras marcas.` : 'No había filas de otras marcas.'}
      ${P.descartadas ? `<details style="display:inline"><summary style="display:inline;cursor:pointer;color:var(--primario-ink);font-weight:700">Ver cuáles</summary>
        <div class="xs" style="margin-top:8px;max-height:180px;overflow:auto">${P.descartadas_detalle.map(d => `<div>${X.esc(d.hoja)} · ${X.esc(d.agrupado)} · ${X.esc(d.detalle)}</div>`).join('')}${P.descartadas > P.descartadas_detalle.length ? '<div>…</div>' : ''}</div></details>` : ''}</p>
    ${P.avisos.map(a => `<div class="aviso warn">${X.esc(a)}</div>`).join('')}
    ${P.ignoradas.length ? `<div class="aviso warn">Hay hojas sin la tabla del plan que no pude leer: ${P.ignoradas.map(X.esc).join(', ')}.</div>` : ''}
    <table class="t" style="margin-top:12px"><tr><th>Hoja del Excel</th><th>¿Qué es?</th><th>Filas en el archivo</th><th>Filas de Jumbo</th></tr>${hojas}</table>
    ${limpio ? `<p class="xs muted" style="margin-top:8px">Los nombres de las hojas cambian de un cliente a otro. Si alguna quedó mal clasificada, cámbiala aquí antes de generar.</p>
      <div style="margin-top:18px;display:flex;gap:22px;flex-wrap:wrap">
        <div><label class="cap">¿Cuántos segundos dura el spot de TV?</label><input type="text" class="num-in" id="dSpot" value="${P.opciones.duracion_spot}" style="width:110px"></div>
        <div><label class="cap">¿Y la cuña de radio?</label><input type="text" class="num-in" id="dCuna" value="${P.opciones.duracion_cuna}" style="width:110px"></div></div>
      <p class="xs muted" style="margin-top:8px">Sirve para saber cuántas palabras caben en la locución (unas 2,5 por segundo).</p>` : ''}</div></details>`;
}

// --- piezas
function listaPiezas() {
  if (!P.piezas.length) return '<div class="vacio" style="margin-top:20px"><h2>No hay filas de Jumbo</h2><p>El archivo no trae filas de Jumbo en las hojas que pude leer.</p></div>';
  let out = `<div class="piezas-cab"><h2 class="s" style="margin:0">Las piezas</h2>${P.piezas.some(z => z.con_copy && z.copy) ? '<span><button class="enlace" id="abrirTodas">Abrir todas</button> · <button class="enlace" id="cerrarTodas">Cerrar todas</button></span>' : ''}</div>`;
  let hoja = null;
  P.piezas.forEach(z => {
    if (z.hoja !== hoja) { hoja = z.hoja; out += `<h3 class="hoja-t">Hoja «${X.esc(hoja)}»</h3>`; }
    out += tarjeta(z);
  });
  return out;
}

const tipoDe = z => {
  const d = z.dinamicas[0] || {};
  return z.tipo_nombre + (['spot', 'cuna', 'digital'].includes(z.tipo) ? (d.llamado ? ' · varias marcas' : ' · producto') : '');
};
const tituloDe = z => {
  if (z.tipo === 'mail') return `${z.dinamicas.length} bloque${z.dinamicas.length === 1 ? '' : 's'}: ${corto(z.dinamicas.map(d => d.llamado ? 'llamado' : d.nombre).join(', '), 70)}`;
  const d = z.dinamicas[0] || {};
  return corto(d.llamado ? d.texto.split(/(?<=[.!?])\s/)[0] : d.nombre, 80);
};
const previaDe = z => {
  if (!z.con_copy) return 'Esta hoja no lleva texto: solo se limpió y va en el Excel.';
  if (z.estado === 'error') return z.mensaje;
  if (!z.copy) return 'Todavía sin texto.';
  const c = z.copy;
  return corto(z.tipo === 'digital' ? [c.ap_titular, c.pr_titular].filter(Boolean).join('  →  ') : z.tipo === 'mail' ? c.asunto : c.locucion, 120);
};

function etiquetas(z) {
  if (!z.con_copy) return '<span class="tag gris">Solo limpieza</span>';
  if (z.estado === 'error') return '<span class="tag no">No se pudo escribir</span>';
  if (z.estado === 'pendiente') return '<span class="tag gris">Sin escribir</span>';
  const [cl, tx] = ORIGEN[z.origen] || ['gris', ''];
  return `<span class="tag ${cl}">${tx}</span>${z.avisos.length ? '<span class="tag rev">Revisar</span>' : ''}`;
}

function datosExcel(z) {
  const filas = z.dinamicas.map((d, i) => `<div class="dato">
    <div class="cap">${z.dinamicas.length > 1 ? `Bloque ${i + 1} · ` : ''}${d.llamado ? 'Llamado de varias marcas' : 'Producto'}${d.seccion ? ` · sección ${X.esc(d.seccion)}` : ''}</div>
    <div class="sm"><b>${X.esc(d.llamado ? d.texto : d.nombre)}</b></div>
    ${d.apoyo.length ? `<div class="xs muted">Incluye: ${d.apoyo.map(X.esc).join(', ')}</div>` : ''}
    <div class="xs muted">${[d.pvp_regular ? 'Regular ' + pesos(d.pvp_regular) : '', d.pvp_oferta ? 'Oferta ' + pesos(d.pvp_oferta) : '', d.pvp_tmc ? 'Con tarjeta ' + pesos(d.pvp_tmc) : '',
        d.unidades !== '' && d.unidades != null ? X.esc(d.unidades) + ' unidades' : '', d.garantia ? 'garantía ' + X.esc(String(d.garantia).toLowerCase()) : '', d.vigencia ? 'vigencia ' + X.esc(String(d.vigencia).toLowerCase()) : ''].filter(Boolean).join(' · ')}</div>
    ${d.obs_agencia ? `<div class="nota-d">Nota del cliente para la agencia: ${X.esc(d.obs_agencia)}</div>` : ''}</div>`).join('');
  return `<details class="datos" data-d="d${z.id}" ${abierto['d' + z.id] ? 'open' : ''}><summary>De dónde sale: datos del Excel</summary>${filas}</details>`;
}

function campo(z, c) {
  const v = X.esc(z.copy[c.clave] || ''), id = `f${z.id}-${c.clave}`, ayuda = ayudaDe(c.clave, z), max = MAXIMO[c.clave];
  // Los textos cortos también van en una caja que crece, para que se lea completo lo que escribió la IA (sin saltos de línea).
  const filas = c.multilinea ? (c.clave === 'locucion' ? 5 : 3) : Math.max(2, Math.ceil((z.copy[c.clave] || '').length / (z.tipo === 'digital' ? 30 : 44)));
  return `<div class="cf-c"><label for="${id}">${X.esc(c.etiqueta)}</label>${ayuda ? `<p class="ayuda">${X.esc(ayuda)}</p>` : ''}` + (c.clave === 'ci_url'
    ? `<input type="text" id="${id}" data-k="${c.clave}" value="${v}">` : `<textarea id="${id}" data-k="${c.clave}" rows="${filas}" ${c.multilinea ? '' : 'data-linea'}>${v}</textarea>`)
    + (max ? `<div class="xs muted" data-max="${c.clave}:${max}"></div>` : '') + '</div>';
}

function grupos(z) {
  const g = {};
  z.campos.forEach(c => (g[c.grupo] = g[c.grupo] || []).push(c));
  return Object.entries(g);
}

function tituloGrupo(z, nombre) {
  const m = nombre.match(/^Bloque (\d+)$/);
  if (!m) return nombre;
  const d = z.dinamicas[+m[1] - 1] || {};
  return `Bloque ${m[1]} · ${d.llamado ? 'Llamado de varias marcas' : corto(d.nombre, 48)}`;
}

function acciones(z) {
  const seg = z.tipo === 'spot' ? P.opciones.duracion_spot : z.tipo === 'cuna' ? P.opciones.duracion_cuna : 0;
  return `${seg ? `<div class="cont" data-cont="${Math.round(seg * 2.5)}" data-seg="${seg}"></div>` : ''}
    ${z.avisos.filter(a => !(seg && /palabras/.test(a))).map(a => `<div class="aviso warn">${X.esc(a)}</div>`).join('')}
    <div class="acciones"><button class="btn sm p" data-guardar="${z.id}" disabled>Guardar cambios</button>
      <button class="btn sm ghost" data-otra="${z.id}">Pedir otra propuesta</button>
      ${z.tipo === 'spot' || z.tipo === 'cuna' ? `<a class="btn sm" data-word="${z.id}" href="/api/plan/${P.id}/piezas/${z.id}/word">Descargar Word</a>` : ''}
      <span class="xs sin-guardar hide" data-sin-guardar="${z.id}">Hay cambios sin guardar.</span></div>
    <div class="reg hide" data-reg="${z.id}"><label for="ind${z.id}">¿Quieres algo distinto? Cuéntaselo a la IA (es opcional)</label>
      <input type="text" id="ind${z.id}" maxlength="400" placeholder="Por ejemplo: más corto, más cercano, que arranque con el producto...">
      <div class="botones" style="margin-top:10px"><button class="btn sm k" data-regen="${z.id}">Escribir de nuevo</button></div>
      <p class="xs muted" style="margin-top:6px">Tu texto actual no se pierde: queda en «Versiones anteriores».</p></div>`;
}

function versiones(z) {
  if (!z.versiones.length) return '';
  return `<details class="vers" data-d="v${z.id}" ${abierto['v' + z.id] ? 'open' : ''}><summary>Versiones anteriores (${z.versiones.length})</summary>
    <p class="xs muted" style="margin:2px 0 10px">Cada vez que pides otra propuesta, la anterior se guarda aquí. Elige «Usar esta versión» para volver a ella; la que está puesta ahora también queda guardada.</p>
    ${z.versiones.map(v => `<div class="ver"><div><div class="xs muted"><b>${X.fecha(v.ts, true)}</b> · ${X.esc(ORIGEN_V[v.origen] || '')}</div><div class="sm">${X.esc(v.resumen)}</div></div>
      <button class="btn sm ghost" data-restaurar="${z.id}:${v.n}">Usar esta versión</button></div>`).join('')}</details>`;
}

function cuerpo(z) {
  if (!z.con_copy) return `<div class="pz-cuerpo"><p class="sm muted">Esta hoja no lleva texto de propuesta: solo se limpió y va en el Excel.</p>${datosExcel(z)}</div>`;
  if (z.estado === 'error') return `<div class="pz-cuerpo"><div class="aviso warn">${X.esc(z.mensaje)}</div><button class="btn sm" data-regen="${z.id}">Intentar de nuevo</button>${datosExcel(z)}</div>`;
  if (!z.copy) return `<div class="pz-cuerpo"><p class="sm muted">Todavía sin propuesta. Pulsa «Generar propuestas» arriba.</p>${datosExcel(z)}</div>`;
  const wf = z.wireframe ? `<div class="wf-bloque ${z.tipo}"><button class="wf" data-ver="${z.id}" aria-label="Ver el boceto grande"><img data-api-src="/api/plan/${P.id}/piezas/${z.id}/wireframe.png?v=${z.version}" alt="Boceto en grises de ${X.esc(z.titulo)}"></button>
    <p class="xs muted" style="margin-top:6px">Boceto en grises: muestra dónde va cada texto, sin diseño. Clic para verlo grande. Se actualiza al guardar.</p></div>` : '';
  const g = grupos(z);
  const gr = ([n, cs]) => `<section class="cf-g"><h4>${X.esc(tituloGrupo(z, n))}</h4>${GRUPO_AYUDA[n] ? `<p class="ayuda">${X.esc(GRUPO_AYUDA[n])}</p>` : ''}${cs.map(c => campo(z, c)).join('')}</section>`;
  const pie = `${acciones(z)}${versiones(z)}${datosExcel(z)}`;
  if (z.tipo === 'digital') return `<div class="pz-cuerpo">${wf}<div class="tres-col">${g.map(gr).join('')}</div>${pie}</div>`;
  if (z.tipo === 'mail') {
    const orden = [...g.filter(([n]) => n !== 'Cierre'), ...g.filter(([n]) => n === 'Cierre')];
    return `<div class="pz-cuerpo mail-cols"><div>${orden.map(gr).join('')}${pie}</div>${wf}</div>`;
  }
  return `<div class="pz-cuerpo"><div class="una-col">${g.map(gr).join('')}${pie}</div></div>`;
}

function tarjeta(z) {
  const abre = abierto[z.id] ? 'open' : '';
  return `<details class="pz" data-z="${z.id}" ${abre}><summary>
      <span class="pz-ico"><svg viewBox="0 0 24 24">${ICONO[z.tipo] || ICONO.otro}</svg></span>
      <span class="pz-tit"><b>${X.esc(tipoDe(z))}</b><span class="pz-sub">${X.esc(tituloDe(z))}</span><span class="pz-prev">${X.esc(previaDe(z))}</span></span>
      <span class="pz-est">${etiquetas(z)}</span><span class="pz-chev" aria-hidden="true"></span></summary>${cuerpo(z)}</details>`;
}

// ---------------------------------------------------------------- eventos
function contar(raiz) {
  raiz.querySelectorAll('[data-cont]').forEach(c => {
    const t = raiz.querySelector('[data-k="locucion"]'); if (!t) return;
    const n = palabras(t.value), obj = +c.dataset.cont, largo = n > obj * 1.2;
    c.textContent = `${n} palabras. Para ${c.dataset.seg} segundos caben unas ${obj}${largo ? ': conviene recortar el texto.' : '.'}`;
    c.classList.toggle('alto', largo);
  });
  raiz.querySelectorAll('[data-max]').forEach(c => {
    const [k, max] = c.dataset.max.split(':'), t = raiz.querySelector(`[data-k="${k}"]`); if (!t) return;
    const n = t.value.length; c.textContent = `${n} de ${max} letras${n > +max ? ': es largo, puede cortarse en la bandeja.' : ''}`;
    c.style.color = n > +max ? '#B26A00' : '';
  });
}

const ajustar = t => { if (t.offsetParent) { t.style.height = 'auto'; t.style.height = (t.scrollHeight + 2) + 'px'; } };

function enlazarTarjeta(sec) {
  const z = P.piezas.find(p => p.id === +sec.dataset.z); if (!z) return;
  contar(sec);
  sec.addEventListener('toggle', e => { if (e.target === sec) { abierto[z.id] = sec.open; if (sec.open) sec.querySelectorAll('textarea').forEach(ajustar); } });
  sec.querySelectorAll('textarea').forEach(ajustar);
  sec.querySelectorAll('textarea[data-linea]').forEach(t => t.addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); }));
  sec.querySelectorAll('details.datos, details.vers').forEach(d => d.addEventListener('toggle', () => { abierto[d.dataset.d] = d.open; }));
  sec.querySelectorAll('[data-k]').forEach(i => i.addEventListener('input', () => {
    if (i.tagName === 'TEXTAREA') ajustar(i);
    sec.querySelector('[data-guardar]').disabled = false; contar(sec);
    sec.querySelector('[data-sin-guardar]')?.classList.remove('hide');
    const w = sec.querySelector('[data-word]'); if (w) w.setAttribute('disabled', '');
  }));
  const g = sec.querySelector('[data-guardar]');
  if (g) g.onclick = async () => {
    const campos = {}; sec.querySelectorAll('[data-k]').forEach(i => campos[i.dataset.k] = i.value);
    g.disabled = true; g.textContent = 'Guardando…';
    try { reemplazar(z.id, await X.api(`/plan/${P.id}/piezas/${z.id}`, { method: 'PUT', body: { campos } })); X.toast('Guardado.'); }
    catch (e) { X.toast(e.message, true); g.disabled = false; g.textContent = 'Guardar cambios'; }
  };
  const otra = sec.querySelector('[data-otra]');
  if (otra) otra.onclick = () => sec.querySelector('[data-reg]').classList.toggle('hide');
  const r = sec.querySelector('[data-regen]');
  if (r) r.onclick = async () => {
    const ind = sec.querySelector('#ind' + z.id)?.value || '';
    r.disabled = true; r.textContent = 'Escribiendo…';
    try {
      const nueva = await X.api(`/plan/${P.id}/piezas/${z.id}/regenerar`, { method: 'POST', body: { indicacion: ind } });
      abierto['v' + z.id] = true; reemplazar(z.id, nueva); X.toast('Listo: hay una propuesta nueva. La anterior quedó en «Versiones anteriores».');
    } catch (e) { X.toast(e.message, true); r.disabled = false; r.textContent = 'Escribir de nuevo'; }
  };
  sec.querySelectorAll('[data-restaurar]').forEach(b => b.onclick = async () => {
    const n = +b.dataset.restaurar.split(':')[1]; b.disabled = true;
    try { abierto['v' + z.id] = true; reemplazar(z.id, await X.api(`/plan/${P.id}/piezas/${z.id}/restaurar`, { method: 'POST', body: { n } })); X.toast('Listo: volviste a esa versión. La que estaba puesta quedó guardada.'); }
    catch (e) { X.toast(e.message, true); b.disabled = false; }
  });
  const v = sec.querySelector('[data-ver]');
  if (v) v.onclick = () => verGrande(z);
}

function reemplazar(id, nueva) {
  const i = P.piezas.findIndex(p => p.id === id);
  P.piezas[i] = nueva; abierto[id] = true;
  const viejo = document.querySelector(`.pz[data-z="${id}"]`);
  if (P.estado !== 'listo') {   // el cuadro de arriba cambia (de «generar» o «error» a «armar el Excel»)
    P.estado = 'listo'; P.mensaje = ''; const y = scrollY; pintar(); scrollTo(0, y); return;
  }
  const t = document.createElement('div'); t.innerHTML = tarjeta(nueva);
  viejo.replaceWith(t.firstElementChild);
  enlazarTarjeta(document.querySelector(`.pz[data-z="${id}"]`));
}

function verGrande(z) {
  document.getElementById('dlgWf')?.remove();
  const d = document.createElement('dialog'); d.id = 'dlgWf'; d.className = 'dlg-wf';
  d.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px"><h3 style="margin:0">${X.esc(tituloDe(z))}</h3><button class="btn sm ghost" id="cierraWf">Cerrar</button></div>
    <div class="dlg-img"><img data-api-src="/api/plan/${P.id}/piezas/${z.id}/wireframe.png?v=${z.version}" alt="Boceto grande"></div>`;
  document.body.appendChild(d);
  X.$('cierraWf').onclick = () => d.close(); d.addEventListener('close', () => d.remove());
  d.addEventListener('click', e => { if (e.target === d) d.close(); });
  d.showModal();
}

function enlazar() {
  document.querySelectorAll('.pz').forEach(enlazarTarjeta);
  const res = document.querySelector('details.resumen');
  if (res) res.addEventListener('toggle', () => { abierto.resumen = res.open; });
  document.querySelectorAll('[data-hoja]').forEach(s => s.onchange = async () => {
    try { P = await X.api(`/plan/${P.id}/hojas`, { method: 'PUT', body: { hoja: s.dataset.hoja, tipo: s.value } }); abierto.resumen = true; pintar(); }
    catch (e) { X.toast(e.message, true); }
  });
  const dur = async () => {
    const a = parseInt(X.$('dSpot').value, 10), b = parseInt(X.$('dCuna').value, 10);
    try { await X.api(`/plan/${P.id}/opciones`, { method: 'PUT', body: { duracion_spot: a, duracion_cuna: b } }); P.opciones = { duracion_spot: a, duracion_cuna: b }; X.toast('Guardado.'); }
    catch (e) { X.toast(e.message, true); }
  };
  ['dSpot', 'dCuna'].forEach(id => { const e = X.$(id); if (e) e.onchange = dur; });
  const lanzar = async () => {
    try { await X.api(`/plan/${P.id}/generar`, { method: 'POST', body: { incluir_editadas: true } }); P.estado = 'generando'; P.progreso = 0; P.mensaje = 'Empezando…'; pintar(); vigilar(); }
    catch (e) { X.toast(e.message, true); }
  };
  if (X.$('generar')) X.$('generar').onclick = lanzar;
  if (X.$('regenTodo')) X.$('regenTodo').onclick = () => {
    if (P.estado === 'error' || confirm('Se escribirán propuestas nuevas para todas las piezas. Las que tienen ahora no se pierden: quedan en «Versiones anteriores» de cada pieza. ¿Continuar?')) lanzar();
  };
  if (X.$('armar')) X.$('armar').onclick = async e => {
    e.target.disabled = true; e.target.textContent = 'Armando el Excel…';
    try { await X.api(`/plan/${P.id}/exportar`, { method: 'POST' }); P = await X.api('/plan/' + P.id); pintar(); X.toast('Excel listo para descargar.'); scrollTo(0, 0); }
    catch (x) { X.toast(x.message, true); e.target.disabled = false; e.target.textContent = P.archivo_export ? 'Volver a armar el Excel' : 'Armar el Excel'; }
  };
  const todas = abre => { P.piezas.forEach(z => { abierto[z.id] = abre; }); document.querySelectorAll('details.pz').forEach(d => { d.open = abre; }); };
  if (X.$('abrirTodas')) X.$('abrirTodas').onclick = () => todas(true);
  if (X.$('cerrarTodas')) X.$('cerrarTodas').onclick = () => todas(false);
}

// ---------------------------------------------------------------- Configuración de Jumbo: IA para los copys (solo administración)
export async function panelIA(ctx, el) {
  X = ctx;
  const d = await X.api('/ia');
  const lista = [...d.modelos];
  if (!lista.some(m => m.id === d.modelo)) lista.push({ id: d.modelo, nombre: d.modelo, nivel: 'Otro modelo', cuesta: 'No lo medimos.', sirve: 'Es un modelo que se configuró antes y no está en la lista recomendada. Funciona si OpenAI lo acepta.', segundos: 0, personalizado: true });
  const opcion = m => `<option value="${X.esc(m.id)}" ${m.id === d.modelo ? 'selected' : ''} ${m.disponible === false ? 'disabled' : ''}>${X.esc(m.nombre)} · ${X.esc(m.nivel)}${m.recomendado ? ' (recomendado)' : ''}${m.disponible === false ? ' · no disponible en tu cuenta' : ''}</option>`;
  el.innerHTML = `<div class="panel ia"><h2>IA para los copys</h2>
    <p class="sm muted" style="margin-bottom:6px">La IA escribe la propuesta de texto de cada pieza del plan de medios. Para usarla hace falta una <b>llave de OpenAI</b>: es como una contraseña que OpenAI le da a Ogilvy.</p>
    <div class="ia-paso"><span class="n">1</span><div class="ia-c"><h3>Llave de OpenAI</h3>
      <p class="sm">${d.configurada ? `<span class="tag ok">Guardada</span> Termina en <b>${X.esc(d.final)}</b>${d.desde_entorno ? ' y viene de la configuración del servidor' : ''}. Por seguridad no se vuelve a mostrar.` : '<span class="tag rev">Falta</span> Mientras no haya llave, la plataforma escribe textos de ejemplo con plantillas.'}</p>
      ${X.campoClave('iaClave', d.configurada ? 'Reemplazar la llave' : 'Pega aquí la llave', 'off')}
      <div class="botones" style="margin-top:0"><button class="btn k sm" id="iaGuardaClave">Guardar llave</button>${d.configurada && !d.desde_entorno ? '<button class="btn sm ghost" id="iaBorra">Borrar llave</button>' : ''}<button class="btn sm" id="iaProbar" ${d.configurada ? '' : 'disabled'}>Probar que funciona</button></div></div></div>
    <div class="ia-paso"><span class="n">2</span><div class="ia-c"><h3>Modelo de IA</h3>
      <p class="sm muted">Es el «cerebro» que escribe. Los más económicos son rápidos y suficientes para el día a día; los más avanzados escriben con más variedad pero cuestan más.</p>
      <div class="field" style="max-width:460px;margin-bottom:10px"><label for="iaModelo">¿Cuál quieres usar?</label><select id="iaModelo">${lista.map(opcion).join('')}</select></div>
      <div class="ia-desc" id="iaDesc"></div>
      <div class="botones" style="margin-top:12px"><button class="btn k sm" id="iaGuardaModelo">Usar este modelo</button></div>
      <p class="xs muted" style="margin-top:10px">Un <b>plan completo</b> son las 6 piezas del Excel del 8 de octubre. Costo y tiempo medidos con ese Excel el 8 de octubre de 2026, con los precios que publica OpenAI: pueden cambiar. Verifícalos en la página de precios de OpenAI.</p></div></div>
    <details class="ia-avanzado"><summary>Opciones avanzadas: guía de voz de Jumbo</summary>
      <p class="sm muted" style="margin:8px 0 12px">Es el texto que lee la IA antes de escribir cada pieza: cómo habla Jumbo y qué cuidar. Solo cámbialo si quieres otro tono.</p>
      <textarea id="iaGuia" rows="9" placeholder="${X.esc(d.guia_defecto)}">${X.esc(d.guia)}</textarea><small class="muted">Vacía = usa la guía que trae la plataforma (la que ves en gris).</small>
      <div class="botones"><button class="btn k sm" id="iaGuardaGuia">Guardar guía</button> <button class="btn sm ghost" id="iaGuiaBase">Volver a la guía original</button></div></details></div>`;
  X.enlazarOjos(el);
  const pintaDesc = () => {
    const m = lista.find(x => x.id === X.$('iaModelo').value);
    X.$('iaDesc').innerHTML = `<div class="ia-nombre"><b>${X.esc(m.nombre)}</b><span class="tag ${m.recomendado ? 'ok' : 'gris'}">${X.esc(m.nivel)}${m.recomendado ? ' · recomendado' : ''}</span>${m.id === d.modelo ? '<span class="tag azul">En uso ahora</span>' : ''}</div>
      <p><b>Cuánto cuesta:</b> ${X.esc(m.cuesta)}</p><p><b>Para qué sirve:</b> ${X.esc(m.sirve)}</p>${m.segundos ? `<p><b>Cuánto tarda:</b> unos ${m.segundos} segundos por plan completo.</p>` : ''}
      ${m.disponible === null && d.configurada ? '<p class="xs muted">No pude confirmar si tu cuenta de OpenAI tiene este modelo.</p>' : ''}`;
  };
  X.$('iaModelo').onchange = pintaDesc; pintaDesc();
  const guardar = async (cuerpo, msg) => { try { await X.api('/ia', { method: 'PUT', body: cuerpo }); if (msg) X.toast(msg); return true; } catch (e) { X.toast(e.message, true); return false; } };
  const probar = async () => { try { const r = await X.api('/ia/probar', { method: 'POST' }); return `La conexión funciona (modelo ${r.modelo}).`; } catch (x) { return 'Pero la prueba falló: ' + x.message; } };
  X.$('iaGuardaClave').onclick = async () => {
    const v = X.$('iaClave').value.trim(); if (!v) return X.toast('Pega primero la llave.', true);
    if (await guardar({ clave: v })) { X.toast('Llave guardada. ' + await probar()); panelIA(ctx, el); }
  };
  if (X.$('iaBorra')) X.$('iaBorra').onclick = async () => { if (confirm('¿Borrar la llave de OpenAI? Los textos volverán a ser de ejemplo.') && await guardar({ clave: '' }, 'Llave borrada.')) panelIA(ctx, el); };
  X.$('iaGuardaModelo').onclick = async () => {
    const m = X.$('iaModelo').value; if (m === d.modelo) return X.toast('Ese modelo ya está en uso.');
    if (await guardar({ modelo: m })) { X.toast(`Ahora se usa ${m}. ${d.configurada ? await probar() : ''}`); panelIA(ctx, el); }
  };
  X.$('iaGuardaGuia').onclick = () => guardar({ guia: X.$('iaGuia').value }, 'Guía guardada.');
  X.$('iaGuiaBase').onclick = async () => { if (await guardar({ guia: '' }, 'Volviste a la guía original.')) panelIA(ctx, el); };
  X.$('iaProbar').onclick = async e => { e.target.disabled = true; e.target.textContent = 'Probando…'; X.toast(await probar()); e.target.disabled = false; e.target.textContent = 'Probar que funciona'; };
}


// Backup de los Excel del plan de medios (solo administración): pasan a una carpeta aparte, no se borran.
export async function panelBackup(ctx, el) {
  X = ctx;
  const d = await X.api('/plan-backup');
  el.innerHTML = `<div class="panel"><h2>Backup de los Excel del plan de medios</h2>
    <p class="sm muted" style="margin-bottom:14px">El Excel que sube el cliente y el que arma la plataforma pasan solos a una carpeta de backup en el servidor (<b>${X.esc(d.carpeta)}/año-mes</b>) cuando el plan cumple estos días. No se borran, y el plan sigue abierto: el Excel se puede volver a armar. Con 0 no se mueve nada.</p>
    <div class="fila-inputs" style="display:flex;gap:18px;align-items:flex-end;flex-wrap:wrap"><div><label class="cap">Días antes de pasar al backup</label><input type="text" class="num-in" id="bkDias" value="${d.dias}" style="width:130px"><small class="muted" style="display:block;margin-top:4px">0 a 3650</small></div>
      <button class="btn k sm" id="bkGuarda">Guardar</button><button class="btn sm" id="bkAhora" ${d.dias ? '' : 'disabled'}>Pasar al backup ahora</button></div>
    <p class="sm" style="margin-top:14px">Pendientes de pasar: <b>${d.pendientes}</b> · Planes con archivos ya en el backup: <b>${d.archivados}</b></p></div>`;
  X.$('bkGuarda').onclick = async () => {
    try { await X.api('/plan-backup', { method: 'PUT', body: { dias: parseInt(X.$('bkDias').value, 10) } }); X.toast('Guardado.'); panelBackup(ctx, el); }
    catch (e) { X.toast(e.message, true); }
  };
  X.$('bkAhora').onclick = async e => {
    if (!confirm(`Los archivos de los planes con más de ${d.dias} días pasan a la carpeta de backup. ¿Continuar?`)) return;
    e.target.disabled = true;
    try { const r = await X.api('/plan-backup/ejecutar', { method: 'POST' }); X.toast(`Listo: ${r.planes} plan${r.planes === 1 ? '' : 'es'}, ${r.archivos} archivo${r.archivos === 1 ? '' : 's'}.`); panelBackup(ctx, el); }
    catch (x) { X.toast(x.message, true); e.target.disabled = false; }
  };
}
