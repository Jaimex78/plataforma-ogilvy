// Plan de medios de Jumbo · interfaz. Se carga solo al entrar a #/plan (import dinámico desde app.js).
// Recibe de app.js lo que necesita (api, shell, toast...) para no depender del orden de carga ni repetir código.
let X = null;      // contexto de app.js
let P = null;      // plan abierto
let abierto = {};  // <details> que la persona abrió, para no cerrárselos al repintar

const pesos = v => v ? '$' + Number(v).toLocaleString('es-CO') : '';
const palabras = t => (String(t || '').match(/[\wÁÉÍÓÚÜÑáéíóúüñ$%.,'-]+/g) || []).length;
const ORIGEN = { ia: ['ok', 'IA'], muestra: ['rev', 'Muestra, sin IA'], editado: ['', 'Editado a mano'] };

export function montar(ctx, h) {
  X = ctx;
  const m = h.match(/^#\/plan\/(\d+)/);
  return m ? vistaDetalle(+m[1]) : vistaLista();
}

// ---------------------------------------------------------------- lista y subida
async function vistaLista() {
  const items = await X.api('/plan');
  const EST = { limpio: 'Limpio, sin copys', generando: 'Redactando', listo: 'Con copys', error: 'Con error' };
  X.shell(`${X.tit('Jumbo', 'Plan de <b>medios</b>')}
    <div class="hola"><div><b>Sube el Excel que manda Jumbo</b><span>La plataforma deja solo lo de Jumbo en una sola lista, propone los copys y arma los wireframes en grises. Tú revisas, editas y descargas.</span></div></div>
    <label class="zona" id="zPlan"><strong>Arrastra aquí el Excel del plan de medios</strong><span class="sm muted">Un archivo .xlsx con las hojas del cliente: Comercial, Cuña, Digital, Mail...</span><input type="file" accept=".xlsx"></label>
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin:40px 0 12px"><h2 class="s" style="margin:0">Planes anteriores</h2></div>
    ${items.length ? `<table class="t"><tr><th>Cuándo</th><th>Archivo</th><th>Quién</th><th>Piezas</th><th>Estado</th><th></th></tr>
      ${items.map(p => `<tr><td class="xs">${X.fecha(p.creado_en, true)}</td><td><b>${X.esc(p.nombre)}</b></td><td>${X.esc(p.autor || '')}</td><td>${p.piezas}</td>
        <td>${X.esc(EST[p.estado] || p.estado)}</td><td style="white-space:nowrap">${p.exportado_en ? `<a class="btn sm ghost" href="/api/plan/${p.id}/excel">Descargar Excel</a> ` : ''}<a class="btn sm ghost" href="#/plan/${p.id}">Abrir</a></td></tr>`).join('')}</table>`
      : '<p class="muted">Todavía no has subido ningún plan.</p>'}`, 'm-plan_medios');
  const z = X.$('zPlan'), inp = z.querySelector('input');
  const subir = async f => {
    if (!f) return;
    if (!/\.xlsx$/i.test(f.name)) return X.toast('Sube un archivo .xlsx. Si es un .xls antiguo, guárdalo como .xlsx desde Excel.', true);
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
  X.shell(`${X.tit('Jumbo · plan de medios', X.esc(P.nombre))}
    ${resumen()}${barra()}${listaPiezas()}`, 'm-plan_medios');
  enlazar();
}

// --- resumen de la limpieza
function resumen() {
  const limpio = P.estado === 'limpio';
  const hojas = P.hojas.map(h => `<tr><td><b>${X.esc(h.nombre)}</b></td>
    <td>${limpio ? `<select data-hoja="${X.esc(h.nombre)}" aria-label="Qué es la hoja ${X.esc(h.nombre)}">${Object.entries(P.tipos).map(([k, v]) => `<option value="${k}" ${k === h.tipo ? 'selected' : ''}>${X.esc(v)}</option>`).join('')}</select>` : X.esc(P.tipos[h.tipo] || h.tipo)}
      ${h.tipo !== h.tipo_detectado ? '<span class="xs muted"> (lo cambiaste)</span>' : ''}</td>
    <td>${h.total}</td><td><b>${h.jumbo}</b></td></tr>`).join('');
  return `<div class="panel plan-res"><h2>Lo que quedó de Jumbo</h2>
    <p class="sm muted" style="margin-bottom:14px">${P.descartadas ? `Quité <b>${P.descartadas}</b> fila${P.descartadas === 1 ? '' : 's'} de Metro y otras marcas.` : 'No había filas de otras marcas.'}
      ${P.descartadas ? `<details style="display:inline"><summary style="display:inline;cursor:pointer;color:var(--primario-ink);font-weight:700">Ver cuáles</summary>
        <div class="xs" style="margin-top:8px;max-height:180px;overflow:auto">${P.descartadas_detalle.map(d => `<div>${X.esc(d.hoja)} · ${X.esc(d.agrupado)} · ${X.esc(d.detalle)}</div>`).join('')}${P.descartadas > P.descartadas_detalle.length ? '<div>…</div>' : ''}</div></details>` : ''}</p>
    ${P.avisos.map(a => `<div class="aviso warn">${X.esc(a)}</div>`).join('')}
    ${P.ignoradas.length ? `<div class="aviso warn">Hojas sin la tabla del plan, no las leí: ${P.ignoradas.map(X.esc).join(', ')}.</div>` : ''}
    <table class="t" style="margin-top:12px"><tr><th>Hoja</th><th>Qué es</th><th>Filas en el archivo</th><th>Filas de Jumbo</th></tr>${hojas}</table>
    ${limpio ? `<div class="fila-inputs" style="margin-top:16px;display:flex;gap:18px;flex-wrap:wrap">
      <div><label class="cap">Duración del spot (segundos)</label><input type="text" class="num-in" id="dSpot" value="${P.opciones.duracion_spot}" style="width:110px"></div>
      <div><label class="cap">Duración de la cuña (segundos)</label><input type="text" class="num-in" id="dCuna" value="${P.opciones.duracion_cuna}" style="width:110px"></div></div>
      <p class="xs muted" style="margin-top:8px">Los nombres de las hojas cambian de un cliente a otro: si alguna quedó mal clasificada, corrígela antes de generar.</p>` : ''}</div>`;
}

// --- barra de acciones
function barra() {
  const conCopy = P.piezas.filter(z => z.con_copy).length;
  const muestra = P.piezas.some(z => z.origen === 'muestra');
  if (P.estado === 'generando') return `<div class="panel"><h2>Redactando las propuestas</h2><div class="barra" id="progreso" style="margin:14px 0 8px"><i style="width:${Math.round(P.progreso * 100)}%"></i></div><span class="sm muted" id="progresoTxt">${X.esc(P.mensaje)}</span></div>`;
  if (P.estado === 'limpio') {
    return `<div class="gen">${conCopy ? '<button class="btn p" id="generar">Generar propuestas</button><span class="sm muted">Redacta el copy de cada pieza y arma los wireframes. Después lo puedes editar.</span>'
      : '<div class="aviso warn" style="margin:0">En este archivo no hay piezas de Jumbo que lleven copy (spot, cuña, digital o mail). Revisa el tipo de cada hoja.</div>'}</div>`;
  }
  const err = P.estado === 'error' ? `<div class="aviso warn" style="max-width:900px">${X.esc(P.mensaje)}</div>` : '';
  const arch = P.archivado_en && !P.archivo_export ? `<div class="aviso" style="max-width:900px">Los archivos de este plan (el Excel del cliente y el que armó la plataforma) pasaron al backup el ${X.fecha(P.archivado_en)}. El plan sigue aquí y puedes volver a armar el Excel cuando quieras.</div>` : '';
  return `${err}${arch}${muestra ? '<div class="aviso warn" style="max-width:900px">Estos copys son de <b>muestra</b>: se armaron con plantillas porque todavía no hay llave de OpenAI. La administración la pega en Configuración. Después puedes pedir otra versión de cada pieza con IA.</div>' : ''}
    <div class="gen"><button class="btn p" id="armar">${P.archivo_export ? 'Volver a armar el Excel' : 'Armar el Excel'}</button>
      ${P.archivo_export ? `<a class="btn" href="/api/plan/${P.id}/excel">Descargar Excel</a><span class="xs muted">armado ${X.fecha(P.exportado_en, true)}</span>` : ''}
      <button class="btn ghost" id="regenTodo">${P.estado === 'error' ? 'Reintentar' : 'Volver a generar todo'}</button></div>`;
}

// --- piezas
function listaPiezas() {
  if (!P.piezas.length) return '<div class="vacio" style="margin-top:20px"><h2>No hay filas de Jumbo</h2><p>El archivo no trae filas de Jumbo en las hojas que pude leer.</p></div>';
  let out = '', hoja = null;
  P.piezas.forEach(z => {
    if (z.hoja !== hoja) { hoja = z.hoja; out += `<h2 class="s" style="margin:30px 0 12px">${X.esc(hoja)}</h2>`; }
    out += tarjeta(z);
  });
  return out;
}

function etiquetas(z) {
  if (!z.con_copy) return '<span class="tag gris">Solo limpieza</span>';
  if (z.estado === 'error') return '<span class="tag no">Con error</span>';
  if (z.estado === 'pendiente') return '<span class="tag gris">Sin redactar</span>';
  const [cl, tx] = ORIGEN[z.origen] || ['gris', ''];
  return `<span class="tag ${cl}">${tx}</span>${z.avisos.length ? `<span class="tag rev">${z.avisos.length} por revisar</span>` : ''}`;
}

function datosExcel(z) {
  const filas = z.dinamicas.map((d, i) => `<div class="dato">
    <div class="cap">${z.dinamicas.length > 1 ? `Bloque ${i + 1} · ` : ''}${d.llamado ? 'Llamado de varias marcas' : 'Producto'}${d.seccion ? ` · sección ${X.esc(d.seccion)}` : ''}</div>
    <div class="sm"><b>${X.esc(d.llamado ? d.texto : d.nombre)}</b></div>
    ${d.apoyo.length ? `<div class="xs muted">Incluye: ${d.apoyo.map(X.esc).join(', ')}</div>` : ''}
    <div class="xs muted">${[d.pvp_regular ? 'Regular ' + pesos(d.pvp_regular) : '', d.pvp_oferta ? 'Oferta ' + pesos(d.pvp_oferta) : '', d.pvp_tmc ? 'TMC ' + pesos(d.pvp_tmc) : '',
        d.unidades !== '' && d.unidades != null ? X.esc(d.unidades) + ' unidades' : '', d.garantia ? 'garantía ' + X.esc(String(d.garantia).toLowerCase()) : '', d.vigencia ? 'vigencia ' + X.esc(String(d.vigencia).toLowerCase()) : ''].filter(Boolean).join(' · ')}</div>
    ${d.obs_agencia ? `<div class="nota-d">Nota del cliente para la agencia: ${X.esc(d.obs_agencia)}</div>` : ''}</div>`).join('');
  const abre = abierto[z.id] ?? z.dinamicas.length === 1;
  return `<details class="datos" data-d="${z.id}" ${abre ? 'open' : ''}><summary>Datos del Excel</summary>${filas}</details>`;
}

function formulario(z) {
  if (!z.con_copy) return '<p class="sm muted">Esta hoja no lleva copy: solo se limpió y va en el Excel.</p>';
  if (z.estado === 'error') return `<div class="aviso warn">${X.esc(z.mensaje)}</div><button class="btn sm" data-regen="${z.id}">Intentar de nuevo</button>`;
  if (!z.copy) return '<p class="sm muted">Todavía sin propuesta. Pulsa «Generar propuestas» arriba.</p>';
  let grupo = null, html = '';
  z.campos.forEach(c => {
    if (c.grupo !== grupo) { grupo = c.grupo; html += c.grupo ? `<div class="grupo-cf">${X.esc(c.grupo)}</div>` : ''; }
    const v = X.esc(z.copy[c.clave] || '');
    html += `<label for="f${z.id}-${c.clave}">${X.esc(c.etiqueta)}</label>` + (c.multilinea
      ? `<textarea id="f${z.id}-${c.clave}" data-k="${c.clave}" rows="${c.clave === 'locucion' ? 5 : 3}">${v}</textarea>` : `<input type="text" id="f${z.id}-${c.clave}" data-k="${c.clave}" value="${v}">`);
  });
  const seg = z.tipo === 'spot' ? P.opciones.duracion_spot : z.tipo === 'cuna' ? P.opciones.duracion_cuna : 0;
  return `<div class="cf">${html}
    ${seg ? `<div class="xs muted" style="margin-top:6px" data-cont="${Math.round(seg * 2.5)}"></div>` : ''}
    ${z.avisos.map(a => `<div class="aviso warn">${X.esc(a)}</div>`).join('')}
    <div class="botones" style="margin-top:14px"><button class="btn sm p" data-guardar="${z.id}" disabled>Guardar cambios</button>
      <button class="btn sm ghost" data-otra="${z.id}">Pedir otra versión</button>
      ${z.tipo === 'spot' || z.tipo === 'cuna' ? `<a class="btn sm" data-word="${z.id}" href="/api/plan/${P.id}/piezas/${z.id}/word">Descargar Word</a>` : ''}</div>
    <p class="xs muted hide" data-aviso-word="${z.id}" style="margin-top:8px">Guarda los cambios para que el Word lleve el texto nuevo.</p>
    <div class="reg hide" data-reg="${z.id}"><label for="ind${z.id}">¿Qué quieres distinto? (opcional)</label>
      <input type="text" id="ind${z.id}" maxlength="400" placeholder="Más corto, más cercano, que mencione el descuento...">
      <div class="botones" style="margin-top:10px"><button class="btn sm k" data-regen="${z.id}">Redactar de nuevo</button></div>
      <p class="xs muted" style="margin-top:6px">Reemplaza el texto actual de esta pieza.</p></div></div>`;
}

function tarjeta(z) {
  const wf = z.wireframe && z.copy;
  return `<section class="pz" data-z="${z.id}"><header><span class="tag gris">${X.esc(z.tipo_nombre)}</span><h3>${X.esc(z.titulo)}</h3>${etiquetas(z)}</header>
    <div class="pz-cols ${wf ? '' : 'una'}"><div class="pz-izq">${datosExcel(z)}${formulario(z)}</div>
    ${wf ? `<div class="pz-der ${z.tipo}"><button class="wf" data-ver="${z.id}" aria-label="Ver el wireframe grande"><img data-api-src="/api/plan/${P.id}/piezas/${z.id}/wireframe.png?v=${z.version}" alt="Wireframe en grises de ${X.esc(z.titulo)}"></button>
      <div class="xs muted" style="margin-top:6px">Wireframe en grises, con el copy de la izquierda. Clic para verlo grande.</div></div>` : ''}</div></section>`;
}

// ---------------------------------------------------------------- eventos
function contar(raiz) {
  raiz.querySelectorAll('[data-cont]').forEach(c => {
    const t = raiz.querySelector('[data-k="locucion"]'); if (!t) return;
    const n = palabras(t.value), obj = +c.dataset.cont;
    c.textContent = `${n} palabras · para este tiempo caben unas ${obj}`;
    c.style.color = n > obj * 1.2 ? 'var(--rojo)' : '';
  });
}

function enlazarTarjeta(sec) {
  const z = P.piezas.find(p => p.id === +sec.dataset.z); if (!z) return;
  contar(sec);
  sec.querySelectorAll('[data-k]').forEach(i => i.addEventListener('input', () => {
    sec.querySelector('[data-guardar]').disabled = false; contar(sec);
    const w = sec.querySelector('[data-word]'); if (w) { w.setAttribute('disabled', ''); sec.querySelector('[data-aviso-word]').classList.remove('hide'); }
  }));
  sec.querySelector('details.datos')?.addEventListener('toggle', e => { abierto[z.id] = e.target.open; });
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
    r.disabled = true; r.textContent = 'Redactando…';
    try { reemplazar(z.id, await X.api(`/plan/${P.id}/piezas/${z.id}/regenerar`, { method: 'POST', body: { indicacion: ind } })); X.toast('Listo, hay una versión nueva.'); }
    catch (e) { X.toast(e.message, true); r.disabled = false; r.textContent = 'Redactar de nuevo'; }
  };
  const v = sec.querySelector('[data-ver]');
  if (v) v.onclick = () => verGrande(z);
}

function reemplazar(id, nueva) {
  const i = P.piezas.findIndex(p => p.id === id);
  P.piezas[i] = nueva;
  const viejo = document.querySelector(`.pz[data-z="${id}"]`);
  if (P.estado !== 'listo') {   // la barra de arriba cambia (de «generar» o «error» a «armar el Excel»)
    P.estado = 'listo'; P.mensaje = ''; const y = scrollY; pintar(); scrollTo(0, y); return;
  }
  const t = document.createElement('div'); t.innerHTML = tarjeta(nueva);
  viejo.replaceWith(t.firstElementChild);
  enlazarTarjeta(document.querySelector(`.pz[data-z="${id}"]`));
}

function verGrande(z) {
  document.getElementById('dlgWf')?.remove();
  const d = document.createElement('dialog'); d.id = 'dlgWf'; d.className = 'dlg-wf';
  d.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px"><h3 style="margin:0">${X.esc(z.titulo)}</h3><button class="btn sm ghost" id="cierraWf">Cerrar</button></div>
    <div class="dlg-img"><img data-api-src="/api/plan/${P.id}/piezas/${z.id}/wireframe.png?v=${z.version}" alt="Wireframe grande"></div>`;
  document.body.appendChild(d);
  X.$('cierraWf').onclick = () => d.close(); d.addEventListener('close', () => d.remove());
  d.addEventListener('click', e => { if (e.target === d) d.close(); });
  d.showModal();
}

function enlazar() {
  document.querySelectorAll('.pz').forEach(enlazarTarjeta);
  document.querySelectorAll('[data-hoja]').forEach(s => s.onchange = async () => {
    try { P = await X.api(`/plan/${P.id}/hojas`, { method: 'PUT', body: { hoja: s.dataset.hoja, tipo: s.value } }); pintar(); }
    catch (e) { X.toast(e.message, true); }
  });
  const dur = async () => {
    const a = parseInt(X.$('dSpot').value, 10), b = parseInt(X.$('dCuna').value, 10);
    try { await X.api(`/plan/${P.id}/opciones`, { method: 'PUT', body: { duracion_spot: a, duracion_cuna: b } }); P.opciones = { duracion_spot: a, duracion_cuna: b }; X.toast('Guardado.'); }
    catch (e) { X.toast(e.message, true); }
  };
  ['dSpot', 'dCuna'].forEach(id => { const e = X.$(id); if (e) e.onchange = dur; });
  const lanzar = async todo => {
    try { await X.api(`/plan/${P.id}/generar`, { method: 'POST', body: { incluir_editadas: false } }); P.estado = 'generando'; P.progreso = 0; P.mensaje = 'Empezando…'; pintar(); vigilar(); }
    catch (e) { X.toast(e.message, true); }
  };
  if (X.$('generar')) X.$('generar').onclick = lanzar;
  if (X.$('regenTodo')) X.$('regenTodo').onclick = () => {
    if (P.estado === 'error' || confirm('Se vuelven a redactar todas las piezas, menos las que editaste a mano. ¿Continuar?')) lanzar();
  };
  if (X.$('armar')) X.$('armar').onclick = async e => {
    e.target.disabled = true; e.target.textContent = 'Armando el Excel…';
    try { await X.api(`/plan/${P.id}/exportar`, { method: 'POST' }); P = await X.api('/plan/' + P.id); pintar(); X.toast('Excel listo para descargar.'); }
    catch (x) { X.toast(x.message, true); e.target.disabled = false; e.target.textContent = 'Armar el Excel'; }
  };
}

// ---------------------------------------------------------------- Configuración: IA para los copys (solo administración)
export async function panelIA(ctx, el) {
  X = ctx;
  const d = await X.api('/ia');
  el.innerHTML = `<div class="panel"><h2>IA para los copys (plan de medios de Jumbo)</h2>
    <p class="sm muted" style="margin-bottom:14px">${d.configurada ? `Hay una llave de OpenAI guardada (termina en <b>${X.esc(d.final)}</b>)${d.desde_entorno ? ', y viene de la configuración del servidor' : ''}.` : 'Todavía no hay llave de OpenAI: la plataforma arma copys de <b>muestra</b> con plantillas.'}
      La llave no se vuelve a mostrar.</p>
    <div class="dos"><div>${X.campoClave('iaClave', d.configurada ? 'Reemplazar la llave' : 'Llave de OpenAI', 'off')}
      <div class="botones" style="margin-top:0"><button class="btn k sm" id="iaGuardaClave">Guardar llave</button>${d.configurada && !d.desde_entorno ? '<button class="btn sm ghost" id="iaBorra">Borrar llave</button>' : ''}<button class="btn sm" id="iaProbar" ${d.configurada ? '' : 'disabled'}>Probar conexión</button></div></div>
      <div><div class="field"><label>Modelo</label><input type="text" id="iaModelo" value="${X.esc(d.modelo)}" maxlength="60"><small class="muted">Nombre exacto del modelo de OpenAI. «Probar conexión» confirma que existe.</small></div>
        <button class="btn k sm" id="iaGuardaModelo">Guardar modelo</button></div></div>
    <div class="field" style="margin-top:20px"><label>Guía de voz de Jumbo (la que lee la IA antes de cada pieza)</label>
      <textarea id="iaGuia" rows="9" placeholder="${X.esc(d.guia_defecto)}">${X.esc(d.guia)}</textarea><small class="muted">Vacía = usa la guía que trae la plataforma (se ve en gris). Aquí se cambia el tono sin tocar código.</small></div>
    <button class="btn k sm" id="iaGuardaGuia">Guardar guía</button> <button class="btn sm ghost" id="iaGuiaBase">Usar la guía original</button></div>`;
  el.insertAdjacentHTML('beforeend', '<div id="panelBackupPlan"></div>');
  panelBackup(X.$('panelBackupPlan'));
  X.enlazarOjos(el);
  const guardar = async (cuerpo, msg) => { try { await X.api('/ia', { method: 'PUT', body: cuerpo }); X.toast(msg); return true; } catch (e) { X.toast(e.message, true); return false; } };
  X.$('iaGuardaClave').onclick = async () => { const v = X.$('iaClave').value.trim(); if (!v) return X.toast('Pega primero la llave.', true); if (await guardar({ clave: v }, 'Llave guardada.')) panelIA(ctx, el); };
  if (X.$('iaBorra')) X.$('iaBorra').onclick = async () => { if (confirm('¿Borrar la llave de OpenAI? Los copys volverán a ser de muestra.') && await guardar({ clave: '' }, 'Llave borrada.')) panelIA(ctx, el); };
  X.$('iaGuardaModelo').onclick = () => guardar({ modelo: X.$('iaModelo').value }, 'Modelo guardado.');
  X.$('iaGuardaGuia').onclick = () => guardar({ guia: X.$('iaGuia').value }, 'Guía guardada.');
  X.$('iaGuiaBase').onclick = async () => { if (await guardar({ guia: '' }, 'Guía original restablecida.')) panelIA(ctx, el); };
  X.$('iaProbar').onclick = async e => {
    e.target.disabled = true; e.target.textContent = 'Probando…';
    try { const r = await X.api('/ia/probar', { method: 'POST' }); X.toast(`Conexión lista. Modelo: ${r.modelo}.`); }
    catch (x) { X.toast(x.message, true); }
    e.target.disabled = false; e.target.textContent = 'Probar conexión';
  };
}


// Backup de los Excel del plan de medios (solo administración): pasan a una carpeta aparte, no se borran.
async function panelBackup(el) {
  const d = await X.api('/plan-backup');
  el.innerHTML = `<div class="panel"><h2>Backup de los Excel del plan de medios</h2>
    <p class="sm muted" style="margin-bottom:14px">El Excel que sube el cliente y el que arma la plataforma pasan solos a una carpeta de backup en el servidor (<b>${X.esc(d.carpeta)}/año-mes</b>) cuando el plan cumple estos días. No se borran, y el plan sigue abierto: el Excel se puede volver a armar. 0 lo apaga.</p>
    <div class="fila-inputs" style="display:flex;gap:18px;align-items:flex-end;flex-wrap:wrap"><div><label class="cap">Días antes de pasar al backup</label><input type="text" class="num-in" id="bkDias" value="${d.dias}" style="width:130px"><small class="muted" style="display:block;margin-top:4px">0 a 3650</small></div>
      <button class="btn k sm" id="bkGuarda">Guardar</button><button class="btn sm" id="bkAhora" ${d.dias ? '' : 'disabled'}>Pasar al backup ahora</button></div>
    <p class="sm" style="margin-top:14px">Pendientes de pasar: <b>${d.pendientes}</b> · Planes con archivos ya en el backup: <b>${d.archivados}</b></p></div>`;
  X.$('bkGuarda').onclick = async () => {
    try { await X.api('/plan-backup', { method: 'PUT', body: { dias: parseInt(X.$('bkDias').value, 10) } }); X.toast('Guardado.'); panelBackup(el); }
    catch (e) { X.toast(e.message, true); }
  };
  X.$('bkAhora').onclick = async e => {
    if (!confirm(`Los archivos de los planes con más de ${d.dias} días pasan a la carpeta de backup. ¿Continuar?`)) return;
    e.target.disabled = true;
    try { const r = await X.api('/plan-backup/ejecutar', { method: 'POST' }); X.toast(`Listo: ${r.planes} plan${r.planes === 1 ? '' : 'es'}, ${r.archivos} archivo${r.archivos === 1 ? '' : 's'}.`); panelBackup(el); }
    catch (x) { X.toast(x.message, true); e.target.disabled = false; }
  };
}
