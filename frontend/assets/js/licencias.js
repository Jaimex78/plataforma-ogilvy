// Licencias · interfaz (perfil Administración). Se carga solo al entrar a #/licencias siendo administrador.
// Cada licencia es de una persona y de una aplicación. El plugin (Illustrator, InDesign...) pregunta por su clave antes de funcionar.
let X = null;
let D = { licenses: [], applications: [] };     // lo que devuelve el servidor
let PERSONAS = [];
const F = { app: '', estado: '', q: '' };       // lo que la persona eligió en los filtros

const ESTADOS = { active: ['Activa', 'ok'], inactive: ['Inactiva', 'gris'], expired: ['Vencida', 'rev'], user_inactive: ['Usuario inactivo', 'no'] };
const ZONA = 'America/Bogota';                  // las fechas de vencimiento se leen y se escriben a la hora de Colombia
const MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const paraCampo = iso => iso ? new Intl.DateTimeFormat('en-CA', { timeZone: ZONA }).format(new Date(iso)) : '';      // AAAA-MM-DD, como lo pide un campo de fecha
const dia = iso => { const [a, m, d] = paraCampo(iso).split('-'); return `${+d} ${MES[+m - 1]} ${a}`; };
const momento = iso => !iso ? 'sin fecha' : `${dia(iso)}, ${new Date(iso).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit', timeZone: ZONA })}`;
const iniciales = n => ((n || '?').match(/\p{L}+/gu) || ['?']).slice(0, 2).map(w => w[0]).join('').toUpperCase();
const llano = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();

async function copiar(texto) {
  try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(texto); return true; } } catch {}
  const t = document.createElement('textarea'); t.value = texto; t.setAttribute('readonly', ''); t.style.cssText = 'position:fixed;opacity:0';
  (document.querySelector('dialog[open]') || document.body).appendChild(t);
  try { t.select(); return document.execCommand('copy'); } catch { return false; } finally { t.remove(); }
}

function visibles() {
  const q = llano(F.q);
  return D.licenses.filter(l => (!F.app || l.application === F.app) && (!F.estado || l.status === F.estado)
    && (!q || [l.user.name, l.user.email, l.user.username, l.key].some(t => llano(t).includes(q))));
}

function fila(l) {
  const [estado, clase] = ESTADOS[l.status] || ESTADOS.inactive;
  const id = X.esc(l.id);
  // Dos renglones por licencia para que todo quepa sin deslizar la tabla de lado: arriba lo principal; abajo las notas, quién la creó y las acciones.
  return `<tr class="lic-a">
    <td><b>${X.esc(l.application)}</b></td>
    <td><div class="lic-quien"><div class="lic-ava">${X.esc(iniciales(l.user.name))}</div><div><b>${X.esc(l.user.name)}</b><div class="xs muted">${X.esc(l.user.email || '@' + l.user.username)}</div></div></div></td>
    <td><div class="lic-clave"><code>${X.esc(l.key)}</code><button type="button" class="btn sm ghost" data-ac="copiar" data-id="${id}" title="Copiar la clave">Copiar</button></div></td>
    <td><span class="tag ${clase}">${estado}</span></td>
    <td class="xs lic-nw">${l.expiresAt ? dia(l.expiresAt) : 'No vence'}</td>
    <td class="xs lic-nw">${l.checks ? `<b>${l.checks}</b> ${l.checks === 1 ? 'consulta' : 'consultas'}<div class="muted">Última: ${momento(l.lastCheckedAt)}</div>` : '<span class="muted">Nunca consultada</span>'}</td></tr>
  <tr class="lic-b"><td colspan="6"><div class="lic-pie">
    <div class="xs lic-det">${l.notes ? `<span><b>Notas:</b> ${X.esc(l.notes)}</span>` : ''}<span class="muted"><b>Creada por:</b> ${X.esc(l.createdBy ? l.createdBy.name : 'una cuenta eliminada')}, ${dia(l.createdAt)}</span></div>
    <div class="lic-acc">
      <button type="button" class="btn sm ghost" data-ac="alternar" data-id="${id}">${l.isActive ? 'Desactivar' : 'Activar'}</button>
      <button type="button" class="btn sm ghost" data-ac="editar" data-id="${id}">Editar</button>
      <button type="button" class="btn sm ghost" data-ac="regenerar" data-id="${id}" title="Clave nueva: la actual deja de servir">Regenerar clave</button>
      <button type="button" class="btn sm ghost" data-ac="eliminar" data-id="${id}">Eliminar</button></div></div></td></tr>`;
}

function pintar() {
  const caja = X.$('licTabla');
  if (!caja) return;
  X.$('licFiltros').classList.toggle('hide', !D.licenses.length);
  X.$('licNueva').classList.toggle('hide', !D.licenses.length);      // sin licencias, el botón va en el aviso del centro
  if (!D.licenses.length) {
    caja.innerHTML = X.vacio({ icono: 'candado', titulo: 'Crea la primera licencia', margen: '26px',
      texto: 'Elige a una persona y la aplicación. Te doy una clave para que la escriba en el plugin.', accion: { texto: 'Nueva licencia', id: 'licPrimera' } });
    X.$('licPrimera').onclick = nueva;
    return;
  }
  const lista = visibles();
  if (!lista.length) {
    caja.innerHTML = X.vacio({ icono: 'buscar', titulo: 'Ninguna licencia coincide', texto: 'Prueba con otra aplicación, otro estado u otra búsqueda.', chico: true,
      accion: { texto: 'Quitar filtros', id: 'licLimpiar' } });
    X.$('licLimpiar').onclick = () => { F.app = F.estado = F.q = ''; X.$('licApp').value = ''; X.$('licEstado').value = ''; X.$('licBusca').value = ''; pintar(); };
    return;
  }
  caja.innerHTML = `<div class="lic-caja"><table class="t lic-t"><tr><th>Aplicación</th><th>Usuario</th><th>Clave</th><th>Estado</th><th>Vence</th><th>Consultas del plugin</th></tr>
    ${lista.map(fila).join('')}</table></div>
    <p class="xs muted" style="margin-top:10px">${lista.length === D.licenses.length ? `${lista.length} en total` : `${lista.length} de ${D.licenses.length}`}</p>`;
}

function pintarAplicaciones() {
  const sel = X.$('licApp');
  const usadas = D.applications.filter(a => D.licenses.some(l => l.application === a));
  if (F.app && !usadas.includes(F.app)) F.app = '';
  sel.innerHTML = '<option value="">Todas</option>' + usadas.map(a => `<option value="${X.esc(a)}"${a === F.app ? ' selected' : ''}>${X.esc(a)}</option>`).join('');
}

async function cargar() {
  D = await X.api('/licenses');
  if (!X.$('licTabla')) return;
  pintarAplicaciones(); pintar();
}

// Una acción sobre una licencia: si sale bien se vuelve a leer la lista; si no, se dice por qué.
async function hacer(fn, listo) {
  try { await fn(); await cargar(); if (listo) X.toast(listo); } catch (x) { X.toast(x.message, true); }
}

function dialogo(id, html) {
  document.getElementById(id)?.remove();
  const d = document.createElement('dialog'); d.id = id; d.className = 'lic-dlg'; d.innerHTML = html;
  document.body.appendChild(d);
  d.addEventListener('close', () => d.remove());
  return d;
}

const camposComunes = (vence, notas) => `
  <div class="field"><label for="lcVence">Fecha de vencimiento <span class="muted">(opcional)</span></label><input type="date" id="lcVence" value="${X.esc(vence)}">
    <div class="xs muted" style="margin-top:6px">Sin fecha, no vence. Con fecha, sirve hasta el final de ese día.</div></div>
  <div class="field"><label for="lcNotas">Notas <span class="muted">(opcional)</span></label><textarea id="lcNotas" rows="3" maxlength="500">${X.esc(notas)}</textarea></div>`;

function nueva() {
  let elegida = null;
  const d = dialogo('dlgLicNueva', `<h3>Nueva licencia</h3>
    <div class="field"><label for="lcBusca">Persona</label><input type="search" id="lcBusca" placeholder="Busca por nombre, usuario o correo" autocomplete="off">
      <div class="lic-personas" id="lcPersonas"></div></div>
    <div class="field"><label for="lcApp">Aplicación</label><input type="text" id="lcApp" list="lcApps" maxlength="40" placeholder="Elige una o escribe otra" autocomplete="off">
      <datalist id="lcApps">${D.applications.map(a => `<option value="${X.esc(a)}"></option>`).join('')}</datalist></div>
    ${camposComunes('', '')}
    <div class="err" id="lcErr"></div>
    <div class="botones"><button type="button" class="btn ghost" id="lcNo">Cancelar</button><button type="button" class="btn p" id="lcSi">Crear licencia</button></div>`);
  const listar = () => {
    const q = llano(X.$('lcBusca').value);
    const hay = PERSONAS.filter(u => !q || [u.nombre, u.usuario, u.correo].some(t => llano(t).includes(q)));
    X.$('lcPersonas').innerHTML = hay.map(u => `<button type="button" class="lic-per${elegida === u.id ? ' on' : ''}" data-uid="${u.id}" aria-pressed="${elegida === u.id}">
      <span class="lic-ava">${X.esc(iniciales(u.nombre))}</span><span class="grow"><b>${X.esc(u.nombre)}</b><span class="xs muted">@${X.esc(u.usuario)}${u.correo ? ' · ' + X.esc(u.correo) : ''}</span></span>
      ${u.activo ? '' : '<span class="tag gris">inactivo</span>'}</button>`).join('') || '<div class="lic-nadie xs">Nadie coincide con esa búsqueda.</div>';
  };
  X.$('lcBusca').oninput = listar;
  X.$('lcPersonas').onclick = ev => { const b = ev.target.closest('[data-uid]'); if (!b) return; elegida = +b.dataset.uid; X.$('lcErr').textContent = ''; listar(); };
  X.$('lcNo').onclick = () => d.close();
  X.$('lcSi').onclick = async () => {
    const err = X.$('lcErr'); err.textContent = '';
    if (!elegida) { err.textContent = 'Elige a la persona dueña de la licencia.'; return; }
    if (X.$('lcApp').value.trim().length < 2) { err.textContent = 'Elige la aplicación o escribe su nombre.'; return; }
    try {
      await X.api('/licenses', { method: 'POST', body: { userId: elegida, application: X.$('lcApp').value, expiresAt: X.$('lcVence').value || null, notes: X.$('lcNotas').value } });
      d.close(); await cargar(); X.toast('Licencia creada. Copia la clave y pásasela a la persona.');
    } catch (x) { err.textContent = x.message; }
  };
  listar(); d.showModal(); X.$('lcBusca').focus();
}

function editar(l) {
  const antes = paraCampo(l.expiresAt);
  const d = dialogo('dlgLicEditar', `<h3>Licencia de ${X.esc(l.application)}</h3>
    <p class="sm muted" style="margin-bottom:14px">${X.esc(l.user.name)}</p>
    ${camposComunes(antes, l.notes)}
    <div class="err" id="lcErr"></div>
    <div class="botones"><button type="button" class="btn ghost" id="lcNo">Cancelar</button><button type="button" class="btn p" id="lcSi">Guardar</button></div>`);
  X.$('lcNo').onclick = () => d.close();
  X.$('lcSi').onclick = async () => {
    const cambios = {};
    if (X.$('lcVence').value !== antes) cambios.expiresAt = X.$('lcVence').value || null;     // solo si se tocó: no se pisa la hora que ya tenía
    if (X.$('lcNotas').value.trim() !== l.notes) cambios.notes = X.$('lcNotas').value;
    if (!Object.keys(cambios).length) return d.close();
    try { await X.api(`/licenses/${l.id}`, { method: 'PATCH', body: cambios }); d.close(); await cargar(); X.toast('Cambios guardados.'); }
    catch (x) { X.$('lcErr').textContent = x.message; }
  };
  d.showModal();
}

async function accion(ev) {
  const b = ev.target.closest('button[data-ac]');
  const l = b && D.licenses.find(x => x.id === b.dataset.id);
  if (!l) return;
  const de = `${l.application} de ${l.user.name}`;
  if (b.dataset.ac === 'copiar') return X.toast((await copiar(l.key)) ? 'Clave copiada.' : 'No pude copiar sola la clave: selecciónala y cópiala.');
  if (b.dataset.ac === 'editar') return editar(l);
  if (b.dataset.ac === 'alternar') return hacer(() => X.api(`/licenses/${l.id}`, { method: 'PATCH', body: { isActive: !l.isActive } }), l.isActive ? 'Licencia desactivada.' : 'Licencia activada.');
  if (b.dataset.ac === 'regenerar') {
    if (!confirm(`¿Generar una clave nueva para la licencia de ${de}? La clave de ahora deja de servir desde este momento y el plugin va a pedir la nueva.`)) return;
    return hacer(() => X.api(`/licenses/${l.id}/regenerate`, { method: 'POST' }), 'Clave nueva lista. Cópiala y pásasela a la persona.');
  }
  if (b.dataset.ac === 'eliminar') {
    if (!confirm(`¿Eliminar la licencia de ${de}? El plugin deja de funcionar con esa clave. Si solo quieres pausarla, usa Desactivar.`)) return;
    return hacer(() => X.api(`/licenses/${l.id}`, { method: 'DELETE' }), 'Licencia eliminada.');
  }
}

export async function montar(ctx) {
  X = ctx;
  [D, PERSONAS] = await Promise.all([X.api('/licenses'), X.api('/usuarios')]);
  X.shell(`${X.tit('Administración', '<b>Licencias</b>')}
    <p class="muted" style="margin:12px 0 20px;max-width:52em">Las claves con las que los plugins de Illustrator, InDesign y otras aplicaciones comprueban que la persona puede usarlos. Una licencia por persona y aplicación.</p>
    <div class="lic-barra"><div class="filtros" id="licFiltros">
      <div><label class="cap" for="licApp">Aplicación</label><select id="licApp"></select></div>
      <div><label class="cap" for="licEstado">Estado</label><select id="licEstado"><option value="">Todos</option>${Object.entries(ESTADOS).map(([v, [t]]) => `<option value="${v}"${v === F.estado ? ' selected' : ''}>${t}</option>`).join('')}</select></div>
      <div><label class="cap" for="licBusca">Buscar</label><input type="search" id="licBusca" placeholder="Nombre, correo o clave" value="${X.esc(F.q)}"></div></div>
      <button type="button" class="btn p" id="licNueva">Nueva licencia</button></div>
    <div id="licTabla"></div>`, 'licencias');
  X.$('licApp').onchange = e => { F.app = e.target.value; pintar(); };
  X.$('licEstado').onchange = e => { F.estado = e.target.value; pintar(); };
  X.$('licBusca').oninput = e => { F.q = e.target.value; pintar(); };
  X.$('licNueva').onclick = nueva;
  X.$('licTabla').onclick = accion;
  pintarAplicaciones(); pintar();
}
