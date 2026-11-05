// Matrices aprobadas (biblioteca de Tarjeta Cencosud) · interfaz. Se carga solo al entrar a #/matrices.
// Pensada para el equipo de Catalogos: lo que más se hace es mirar y buscar, así que la lista va primero y la subida
// queda plegada. Cada matriz lleva el nombre de su hoja del libro, tal cual: la plataforma no inventa nombres.
let X = null;       // contexto de app.js
let lista = [];     // matrices de la biblioteca
let filtro = { q: '', cadena: '' };
let escuchaMenus = false;

const mesNombre = m => X.MESES[m - 1];
const vigencia = m => m.vigencias.slice(0, 2).join(' · ') || 'sin vigencia';

export async function montar(ctx) {
  X = ctx;
  filtro = { q: '', cadena: '' };
  await vista();
}

async function vista() {
  lista = await X.api('/biblioteca');
  X.shell(`${X.tit('Biblioteca', 'Matrices <b>aprobadas</b>')}
    <p class="muted" style="margin:12px 0 22px">Las matrices que usa el equipo para generar.</p>
    <details class="panel subir" id="subir" ${lista.length ? '' : 'open'}><summary><h2>Subir matrices</h2><span class="xs muted">Un libro con varias hojas, o una sola matriz</span></summary>
      <div class="subir-cuerpo"><div class="dos">
        <div class="op"><h3>Un libro con varias hojas</h3>
          <p class="sm muted">Cada hoja se publica como una matriz aparte, con el nombre de la hoja. Si subes el libro otra vez, solo se agregan las hojas nuevas y se actualizan las que cambiaron.</p>
          <details class="ayuda-libro"><summary>¿Cómo descargo el libro con los nombres completos?</summary>
            <ol class="sm"><li>Abre el libro en Google Sheets.</li><li>Ve a <b>Archivo → Descargar → OpenDocument (.ods)</b>.</li><li>Arrastra aquí el archivo que se descargó.</li></ol>
            <p class="xs muted"><b>¿Por qué no .xlsx?</b> Excel no permite nombres de hoja de más de 31 letras. Cuando Google Sheets descarga un .xlsx, corta los nombres largos y cambia por «Hoja 270» los que quedarían repetidos. El .ods los conserva completos.</p></details>
          <label class="zona chica" id="z-l"><strong>Arrastra el libro (.ods o .xlsx)</strong><span class="sm muted">o haz clic para buscarlo</span><input type="file" accept=".ods,.xlsx"></label><div id="form-l"></div></div>
        <div class="op"><h3>Una sola matriz</h3>
          <p class="sm muted">Para un archivo con una sola matriz. Se llama como el archivo. La cadena, el mes y el año se detectan y los puedes corregir.</p>
          <label class="zona chica" id="z-m"><strong>Arrastra la matriz (.xlsx o .ods)</strong><span class="sm muted">o haz clic para buscarla</span><input type="file" accept=".xlsx,.ods"></label><div id="form-m"></div></div>
      </div></div></details>
    <div class="biblio-barra">
      <div class="biblio-n">${resumen()}</div>
      <div class="tabs" id="fCad"><button data-c="" class="on">Todas</button><button data-c="jumbo">Jumbo</button><button data-c="metro">Metro</button></div>
      <input type="search" id="qm" placeholder="Buscar por nombre, hoja o fecha" aria-label="Buscar matriz">
    </div>
    <div id="listaM"></div>
    <dialog id="dlg"><h3>Editar matriz</h3>
      <div class="field"><label>Nombre</label><input type="text" id="en"><small class="muted">Por defecto es el nombre de la hoja del libro. Cámbialo solo si hace falta.</small></div>
      <div class="dos" style="gap:14px"><div class="field"><label>Mes</label><select id="em">${X.MESES.map((m, i) => `<option value="${i + 1}">${m}</option>`).join('')}</select></div>
      <div class="field"><label>Año</label><input type="text" id="ea"></div></div>
      <p class="xs muted" style="margin:-6px 0 12px">El mes y el año solo sirven para ordenar y agrupar la matriz en la lista.</p>
      <div class="err" id="ee"></div>
      <div style="display:flex;gap:10px;justify-content:flex-end"><button class="btn ghost" id="ec">Cancelar</button><button class="btn p" id="eg">Guardar</button></div></dialog>`, 'matrices');
  pintarLista();
  enlazarFiltros();
  enlazarSubida();
  if (!escuchaMenus) {   // se cierra el menú «Más» al hacer clic en cualquier otro lado
    escuchaMenus = true;
    document.addEventListener('click', e => { if (!e.target.closest('details.mas')) document.querySelectorAll('details.mas[open]').forEach(d => { d.open = false; }); });
  }
}

const resumen = () => {
  const j = lista.filter(m => m.cadena === 'jumbo').length, t = lista.filter(m => m.cadena === 'metro').length;
  return lista.length ? `<b>${lista.length}</b> ${lista.length === 1 ? 'matriz' : 'matrices'} · Jumbo ${j} · Metro ${t}` : 'Todavía no hay matrices';
};

// ---------------------------------------------------------------- lista por mes
function visibles() {
  const k = filtro.q.trim().toLowerCase();
  return lista.filter(m => (!filtro.cadena || m.cadena === filtro.cadena)
    && (!k || [m.nombre, m.hoja, m.libro, mesNombre(m.mes), m.anio, ...m.vigencias].join(' ').toLowerCase().includes(k)));
}

function pintarLista() {
  const v = visibles(), busca = filtro.q.trim() !== '';
  const porAnio = {};
  v.forEach(m => { ((porAnio[m.anio] ||= {})[m.mes] ||= []).push(m); });
  const grupos = Object.keys(porAnio).sort((a, b) => b - a).flatMap(a => Object.keys(porAnio[a]).sort((x, y) => y - x).map(mes => [a, mes, porAnio[a][mes]]));
  X.$('listaM').innerHTML = grupos.length ? `<div class="acc">${grupos.map(([a, mes, ms], i) => `
      <details ${i === 0 || busca ? 'open' : ''}><summary><span>${mesNombre(mes)} ${a}</span><span class="muted xs">${ms.length} ${ms.length === 1 ? 'matriz' : 'matrices'}</span></summary>
      ${ms.map(item).join('')}</details>`).join('')}</div>${busca || filtro.cadena ? '' : '<p class="xs muted" style="margin-top:10px">Se muestra abierto el mes más reciente. Abre los demás con un clic.</p>'}`
    : lista.length
      ? X.vacio({ icono: 'buscar', titulo: 'No encontré matrices con eso', texto: 'Prueba con otra palabra o cambia el filtro de cadena.', accion: { texto: 'Quitar la búsqueda y el filtro', id: 'mLimpiar' }, chico: true, margen: '8px' })
      : X.vacio({ icono: 'matrices', titulo: 'Todavía no hay matrices', texto: 'Sube un libro con varias hojas o una sola matriz y queda en la biblioteca para generar.', accion: [{ texto: 'Subir un libro', clic: '#z-l' }, { texto: 'Subir una matriz', clic: '#z-m' }], chico: true, margen: '8px' });
  const lim = X.$('mLimpiar');
  if (lim) lim.onclick = () => { filtro.q = ''; filtro.cadena = ''; X.$('qm').value = ''; document.querySelectorAll('#fCad button').forEach(x => x.classList.toggle('on', !x.dataset.c)); pintarLista(); };
  enlazarItems();
}

const puedeEditar = m => X.yo().rol === 'admin' || m.subido_por_id === X.yo().id;
function item(m) {
  return `<div class="item" style="cursor:default"><div style="min-width:0"><div class="nm">${X.esc(m.nombre)} <span class="tag ${m.cadena === 'jumbo' ? 'ok' : 'gris'}" style="margin-left:6px">${X.esc(m.cadena)}</span></div>
    <div class="meta">${m.filas} filas · vigencia ${X.esc(vigencia(m))}${m.libro ? ` · del libro «${X.esc(m.libro)}»` : ''}</div>
    <div class="meta">Subida por ${X.esc(m.subido_por)} el ${X.fecha(m.subido_en)}</div></div>
    <div class="acciones">${puedeEditar(m) ? `<button class="btn sm ghost" data-ed="${m.id}">Editar</button>
      <details class="mas"><summary class="btn sm ghost">Más</summary><div class="mas-menu">
        <label>Reemplazar el archivo<input type="file" accept=".xlsx,.ods" data-re="${m.id}" style="display:none"></label>
        <button data-qt="${m.id}">Quitar de la biblioteca</button></div></details>` : ''}</div></div>`;
}

function enlazarFiltros() {
  X.$('qm').oninput = e => { filtro.q = e.target.value; pintarLista(); };
  document.querySelectorAll('#fCad button').forEach(b => b.onclick = () => {
    filtro.cadena = b.dataset.c; document.querySelectorAll('#fCad button').forEach(x => x.classList.toggle('on', x === b)); pintarLista();
  });
}

function enlazarItems() {
  document.querySelectorAll('[data-ed]').forEach(b => b.onclick = () => {
    const m = lista.find(x => x.id === +b.dataset.ed);
    X.$('en').value = m.nombre; X.$('em').value = m.mes; X.$('ea').value = m.anio; X.$('ee').textContent = ''; X.$('dlg').showModal();
    X.$('ec').onclick = () => X.$('dlg').close();
    X.$('eg').onclick = async () => {
      try { await X.api('/biblioteca/' + m.id, { method: 'PUT', body: { nombre: X.$('en').value, mes: +X.$('em').value, anio: +X.$('ea').value } }); X.$('dlg').close(); X.toast('Guardado.'); vista(); }
      catch (x) { X.$('ee').textContent = x.message; }
    };
  });
  document.querySelectorAll('[data-re]').forEach(i => i.onchange = async () => {
    const fd = new FormData(); fd.append('archivo', i.files[0]);
    try { await X.api(`/biblioteca/${i.dataset.re}/reemplazar`, { method: 'POST', form: fd }); X.toast('Archivo reemplazado.'); vista(); } catch (x) { X.toast(x.message, true); }
  });
  document.querySelectorAll('[data-qt]').forEach(b => b.onclick = async () => {
    if (!confirm('¿Quitar esta matriz de la biblioteca? Las generaciones que ya se hicieron con ella no se afectan.')) return;
    try { await X.api('/biblioteca/' + b.dataset.qt, { method: 'DELETE' }); X.toast('Matriz quitada.'); vista(); } catch (x) { X.toast(x.message, true); }
  });
}

// ---------------------------------------------------------------- subida: una matriz o un libro
function zona(id, alSoltar) {
  const z = X.$(id), inp = z.querySelector('input');
  inp.onchange = () => alSoltar(inp.files[0]);
  ['dragenter', 'dragover'].forEach(e => z.addEventListener(e, ev => { ev.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(e => z.addEventListener(e, ev => { ev.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', ev => alSoltar(ev.dataTransfer.files[0]));
}

function enlazarSubida() {
  zona('z-m', async f => {
    if (!f) return; const fd = new FormData(); fd.append('archivo', f);
    try {
      const a = await X.api('/biblioteca/analizar', { method: 'POST', form: fd });
      X.$('form-m').innerHTML = `<p class="sm" style="margin:14px 0 8px">Revisa los datos y publica.</p><div class="fila-inputs">
        <div><label>Archivo</label><b class="sm">${X.esc(f.name)}</b><small>${a.filas} filas · hoja ${X.esc(a.hoja)}</small></div>
        <div><label>Cadena</label><select id="mc"><option value="jumbo" ${a.cadena === 'jumbo' ? 'selected' : ''}>Jumbo</option><option value="metro" ${a.cadena === 'metro' ? 'selected' : ''}>Metro</option></select></div>
        <div><label>Mes</label><select id="mm">${X.MESES.map((m, i) => `<option value="${i + 1}" ${a.mes === i + 1 ? 'selected' : ''}>${m}</option>`).join('')}</select></div>
        <div><label>Año</label><input type="text" id="ma" value="${a.anio}"></div></div>
        ${a.avisos.map(x => `<div class="aviso warn">${X.esc(x)}</div>`).join('')}
        <label class="sm" style="display:flex;gap:10px;margin:12px 0;cursor:pointer"><input type="checkbox" id="mok" style="accent-color:var(--primario)"><span>Confirmo que es la matriz <b>aprobada</b>.</span></label>
        <button class="btn p" id="pub">Publicar en la biblioteca</button>`;
      X.$('pub').onclick = async () => {
        const g = new FormData(); g.append('archivo', f); g.append('cadena', X.$('mc').value); g.append('mes', X.$('mm').value); g.append('anio', X.$('ma').value); g.append('aprobada', X.$('mok').checked ? '1' : '0');
        try { await X.api('/biblioteca', { method: 'POST', form: g }); X.toast('Matriz publicada.'); vista(); } catch (x) { X.toast(x.message, true); }
      };
    } catch (x) { X.toast(x.message, true); }
  });
  zona('z-l', async f => {
    if (!f) return; const fd = new FormData(); fd.append('archivo', f);
    X.$('form-l').innerHTML = '<p class="sm muted" style="margin-top:12px"><span class="spin"></span>&nbsp; Leyendo las hojas…</p>';
    try {
      const a = await X.api('/biblioteca/libro/analizar', { method: 'POST', form: fd });
      const tag = h => h.accion === 'nueva' ? '<span class="tag ok">Nueva</span>' : h.accion === 'actualiza' ? '<span class="tag rev">Cambió</span>'
        : h.accion === 'renombra' ? '<span class="tag azul">Nombre completo</span>' : '<span class="tag gris">Sin cambios</span>';
      const sinEst = a.hojas.filter(h => !h.tiene_estatus).length;
      const n = k => a.hojas.filter(h => h.accion === k).length;
      X.$('form-l').innerHTML = `<p class="sm" style="margin:14px 0 6px"><b>${a.hojas.length} hojas</b> en «${X.esc(f.name)}»: ${n('nueva')} nueva${n('nueva') === 1 ? '' : 's'}, ${n('actualiza')} con cambios, ${n('renombra')} que recibirán su nombre completo y ${n('igual')} sin cambios.</p>
        ${a.nombres_cortados.length ? `<div class="aviso warn"><b>Este libro es .xlsx y ${a.nombres_cortados.length} hoja${a.nombres_cortados.length === 1 ? '' : 's'} tiene${a.nombres_cortados.length === 1 ? '' : 'n'} el nombre cortado</b> (por ejemplo «${X.esc(a.nombres_cortados[0])}»). Excel corta los nombres de hoja a 31 letras. Para que cada matriz quede con su nombre completo, descarga el libro de Google Sheets como <b>.ods</b> (Archivo → Descargar → OpenDocument) y súbelo otra vez.</div>` : ''}
        ${n('renombra') ? `<div class="aviso">${n('renombra')} ${n('renombra') === 1 ? 'matriz' : 'matrices'} que ya estaba${n('renombra') === 1 ? '' : 'n'} publicada${n('renombra') === 1 ? '' : 's'} va${n('renombra') === 1 ? '' : 'n'} a recibir su nombre completo. No se duplican y no pierden sus datos; los nombres que alguien puso a mano se respetan.</div>` : ''}
        <p class="xs muted" style="margin-bottom:8px">Están marcadas las que se van a publicar. Desmarca las que no deban usarse.</p>
        ${a.sin_cadena.length ? `<div class="aviso warn">No pude saber si es de Jumbo o de Metro: ${X.esc(a.sin_cadena.join(', '))}. Esas hojas se omiten.</div>` : ''}
        ${sinEst ? `<div class="aviso warn">${sinEst} hoja${sinEst > 1 ? 's' : ''} sin la columna «estatus» (matrices que todavía no pasaron por aprobación). Desmárcalas si no deben usarse.</div>` : ''}
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0 0"><button type="button" class="btn sm ghost" id="marcarTodas">Marcar todas</button><button type="button" class="btn sm ghost" id="desmarcarTodas">Desmarcar todas</button><span class="xs muted" id="contMarcadas" aria-live="polite"></span></div>
        <div style="max-height:340px;overflow:auto;border:1px solid var(--g150);border-radius:12px;margin:10px 0">${a.hojas.map((h, i) => `
          <label class="fila-ok" style="cursor:pointer;padding:9px 14px;gap:12px;border-top:${i ? '' : '0'}"><span style="display:flex;gap:10px;align-items:center;min-width:0"><input type="checkbox" data-h="${X.esc(h.hoja)}" ${h.accion === 'igual' || !h.cadena ? '' : 'checked'} ${h.cadena ? '' : 'disabled'} style="accent-color:var(--primario)">
            <span style="min-width:0"><b class="sm">${X.esc(h.nombre)}</b> <span class="tag ${h.cadena === 'jumbo' ? 'ok' : 'gris'}">${X.esc(h.cadena || '?')}</span>${h.antes ? ` <span class="xs muted">(antes: «${X.esc(h.antes)}»)</span>` : ''}<br><span class="xs muted">${h.filas} filas · vigencia ${X.esc(h.vigencias.slice(0, 1).join('') || 'sin vigencia')} · queda en ${mesNombre(h.mes)} ${h.anio}${h.tiene_estatus ? '' : ' · sin estatus'}</span></span></span>${tag(h)}</label>`).join('')}</div>
        <label class="sm" style="display:flex;gap:10px;margin:12px 0;cursor:pointer"><input type="checkbox" id="lok" style="accent-color:var(--primario)"><span>Confirmo que son las matrices <b>aprobadas</b> que el equipo debe usar.</span></label>
        <button class="btn p" id="publ">Publicar las hojas marcadas</button>`;
      // «Marcar todas» y «Desmarcar todas» solo cambian las casillas de la lista (las hojas sin cadena siguen bloqueadas); publicar sigue igual.
      const casillas = () => [...document.querySelectorAll('#form-l [data-h]:not(:disabled)')];
      const contar = () => { const t = casillas(); X.$('contMarcadas').textContent = `${t.filter(c => c.checked).length} de ${t.length} marcadas`; };
      const marcar = v => { casillas().forEach(c => { c.checked = v; }); contar(); };
      X.$('marcarTodas').onclick = () => marcar(true);
      X.$('desmarcarTodas').onclick = () => marcar(false);
      X.$('form-l').onchange = e => { if (e.target.matches && e.target.matches('[data-h]')) contar(); };
      contar();
      X.$('publ').onclick = async () => {
        const marcadas = [...document.querySelectorAll('#form-l [data-h]:checked')].map(c => c.dataset.h);
        if (!marcadas.length) return X.toast('Marca al menos una hoja.', true);
        const g = new FormData(); g.append('archivo', f); g.append('hojas', JSON.stringify(marcadas)); g.append('aprobada', X.$('lok').checked ? '1' : '0');
        try {
          const r = await X.api('/biblioteca/libro', { method: 'POST', form: g });
          X.toast(`Listo: ${r.nuevas.length} nueva${r.nuevas.length === 1 ? '' : 's'}, ${r.actualizadas.length} actualizada${r.actualizadas.length === 1 ? '' : 's'}, ${r.renombradas.length} con nombre completo, ${r.sin_cambios.length} sin cambios.`); vista();
        } catch (x) { X.toast(x.message, true); }
      };
    } catch (x) { X.$('form-l').innerHTML = ''; X.toast(x.message, true); }
  });
}
