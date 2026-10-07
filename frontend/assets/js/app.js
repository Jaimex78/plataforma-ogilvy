// Plataforma Tarjeta Cencosud · interfaz. Sin dependencias ni paso de compilación.
const $app = document.getElementById('app');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const MESES = ['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre'];
const I = { check: '<svg class="i" viewBox="0 0 24 24"><path d="M4 12l5 5 11-11"/></svg>' };
let yo = null, timer = null;
const ROL = { admin: 'Administrador', tarjeta: 'Tarjeta', catalogos: 'Catalogos' };

// ------------------------------------------------------------------ API
// Sesión sin cookies: el servidor entrega un token firmado, se guarda en la pestaña (sessionStorage) y viaja en Authorization.
const TOKEN = { get: () => { try { return sessionStorage.getItem('pp_token') || ''; } catch { return ''; } },
  set: t => { try { t ? sessionStorage.setItem('pp_token', t) : sessionStorage.removeItem('pp_token'); } catch {} } };
async function api(ruta, { method = 'GET', body, form } = {}) {
  const opt = { method, headers: { 'X-PP': '1' }, credentials: 'omit' };
  const tk = TOKEN.get(); if (tk) opt.headers.Authorization = 'Bearer ' + tk;
  if (form) opt.body = form;
  else if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const r = await fetch('/api' + ruta, opt);
  if (r.status === 401 && ruta !== '/login') { yo = null; TOKEN.set(''); go('#/login'); throw new Error('Inicia sesión.'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Algo salió mal.');
  return j;
}
// Archivos protegidos (imágenes de capturas, Excel, CSV): un <img> o un enlace no pueden mandar Authorization,
// así que se piden con fetch y se muestran o descargan desde un blob.
const _blobs = new Map();
async function pedirBlob(ruta) {
  const tk = TOKEN.get();
  const r = await fetch(ruta, { headers: { 'X-PP': '1', ...(tk ? { Authorization: 'Bearer ' + tk } : {}) }, credentials: 'omit' });
  if (r.status === 401) { yo = null; TOKEN.set(''); go('#/login'); throw new Error('Inicia sesión.'); }
  if (!r.ok) throw new Error('No se pudo obtener el archivo.');
  const cd = r.headers.get('content-disposition') || '';
  const m = cd.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
  return { blob: await r.blob(), nombre: m ? decodeURIComponent(m[1]) : decodeURIComponent(ruta.split('?')[0].split('/').pop()) };
}
async function descargar(ruta) {
  const { blob, nombre } = await pedirBlob(ruta);
  const u = URL.createObjectURL(blob), a = document.createElement('a');
  a.href = u; a.download = nombre; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 4000);
}
function cargarImagenes(raiz) {
  raiz.querySelectorAll('img[data-api-src]').forEach(async im => {
    const ruta = im.dataset.apiSrc; im.removeAttribute('data-api-src');
    try {
      if (!_blobs.has(ruta)) _blobs.set(ruta, pedirBlob(ruta).then(x => URL.createObjectURL(x.blob)));
      im.src = await _blobs.get(ruta);
    } catch { _blobs.delete(ruta); }
  });
}
new MutationObserver(() => cargarImagenes(document.body)).observe(document.body, { childList: true, subtree: true });
document.addEventListener('click', ev => {
  const a = ev.target.closest && ev.target.closest('a[href^="/api/"]');
  if (!a) return;
  ev.preventDefault();
  descargar(a.getAttribute('href')).catch(x => toast(x.message, true));
});
function toast(msg, error = false) {
  const t = document.createElement('div'); t.className = 'toast' + (error ? ' err' : ''); t.textContent = msg;
  document.body.appendChild(t); setTimeout(() => t.remove(), 4200);
}
const go = h => { location.hash = h; };
const fecha = (ts, hora = false) => !ts ? '' : new Date(ts * 1000).toLocaleString('es-CO', hora
  ? { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' } : { day: '2-digit', month: 'short', year: 'numeric' });
const $ = id => document.getElementById(id);

// ------------------------------------------- pastilla multicolor de Tarjeta Cencosud
const PROP = {
  lupa: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/>',
  grafica: '<path d="M4 20V11M10 20V4M16 20v-7M22 20H2"/>',
  reloj: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  libros: '<path d="M4 4h4v16H4zM10 4h4v16h-4z"/><path d="M16 5l4 1-3 14-4-1z"/>',
  engranaje: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
  usuarios: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.3-5 6.5-5s5.7 1.5 6.5 5"/><path d="M16 4.5a3.5 3.5 0 010 7M18 15c2 .6 3.2 2.2 3.5 5"/>',
  pulso: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  subir: '<path d="M12 16V5M7 10l5-5 5 5"/><path d="M5 19h14"/>',
  hola: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/>',
};
// La pastilla multicolor (elemento de marca) enmarca el distintivo de cada sección.
const peek = prop => `<div class="peek" aria-hidden="true"><img class="anillo" src="/assets/tc/pastilla.png" alt="">
  <span class="prop"><svg viewBox="0 0 24 24">${PROP[prop] || PROP.hola}</svg></span></div>`;
const tit = (kick, h1, prop) => `<div class="cab-sec"><div><div class="kick">${kick}</div><h1 class="t">${h1}</h1></div>${peek(prop)}</div>`;

// ----------------------------------------------------------------- shell
const IC = {
  inicio: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/>',
  matrices: '<path d="M4 4h4v16H4zM10 4h4v16h-4z"/><path d="M16 5l4 1-3 14-4-1z"/>',
  usuarios: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.3-5 6.5-5s5.7 1.5 6.5 5"/><path d="M16 4.5a3.5 3.5 0 010 7M18 15c2 .6 3.2 2.2 3.5 5"/>',
  actividad: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  config: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
  mas: '<path d="M12 5v14M5 12h14"/>',
  reportes: '<path d="M4 20V11M10 20V4M16 20v-7M22 20H2"/>',
  historial: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
};
const ico = k => `<svg class="ic" viewBox="0 0 24 24">${IC[k]}</svg>`;
function shell(contenido, activo = '') {
  const r = yo.rol;
  const it = (h, t, k) => `<a class="it ${activo === k ? 'on' : ''}" href="${h}">${ico(k)}<span>${t}</span></a>`;
  const genera = r === 'tarjeta' || r === 'admin', biblio = r === 'catalogos' || r === 'admin';
  const ini = ((yo.nombre || '?').match(/\p{L}+/gu) || ['?']).slice(0, 2).map(w => w[0]).join('').toUpperCase();
  $app.innerHTML = `
  <div class="app">
    <aside class="side">
      <div class="marca"><a href="${r === 'catalogos' ? '#/matrices' : '#/'}"><img src="/assets/tc/logo-tarjeta-cencosud.png" alt="Tarjeta Cencosud"></a><span>Matrices de Tarjeta</span></div>
      <nav>
        ${genera ? `<div class="grupo">Generar</div>${it('#/', 'Inicio', 'inicio')}
          <button class="it" data-nueva="jumbo">${ico('mas')}<span>Nueva · Jumbo</span></button>
          <button class="it" data-nueva="metro">${ico('mas')}<span>Nueva · Metro</span></button>
          <div class="grupo">Seguimiento</div>${it('#/reportes', 'Reportes', 'reportes')}${it('#/historial', 'Historial', 'historial')}` : ''}
        ${biblio ? `<div class="grupo">Biblioteca</div>${it('#/matrices', 'Matrices aprobadas', 'matrices')}` : ''}
        ${r === 'admin' ? `<div class="grupo">Administración</div>${it('#/usuarios', 'Usuarios', 'usuarios')}${it('#/actividad', 'Actividad', 'actividad')}${it('#/configuracion', 'Configuración', 'config')}` : ''}
      </nav>
      <div class="yo"><div class="asoma"><img src="/assets/tc/persona.png" alt=""></div><div class="ava">${esc(ini)}</div><div class="quien"><b>${esc(yo.nombre)}</b><span>${esc(ROL[yo.rol])}</span></div><button class="salir" id="salir">Salir</button></div>
    </aside>
    <div class="content"><main>${contenido}</main></div>
  </div>`;
  $('salir').onclick = async () => { await api('/logout', { method: 'POST' }).catch(() => {}); TOKEN.set(''); yo = null; go('#/login'); };
  document.querySelectorAll('[data-nueva]').forEach(b => b.onclick = async () => {
    try { const x = await api('/trabajos', { method: 'POST', body: { cadena: b.dataset.nueva } }); go('#/generar/' + x.id); } catch (e) { toast(e.message, true); }
  });
}

// ----------------------------------------------------------------- login
function vistaLogin() {
  $app.innerHTML = `
  <div class="login">
    <div class="art"><div class="txt"><h1>De la captura a la matriz lista</h1><p>Genera las matrices de Tarjeta Cencosud sin transcribir.</p></div></div>
    <form class="form" id="f" autocomplete="on">
      <img class="logo" src="/assets/tc/logo-tarjeta-cencosud.png" alt="Tarjeta Cencosud">
      <div class="kick">Acceso</div>
      <h2>Ingresa a tu cuenta</h2>
      <p class="sub">Usa tu usuario y contraseña. Cada ingreso queda registrado.</p>
      <div class="field"><label for="u">Usuario</label><input type="text" id="u" name="username" autocomplete="username" autofocus></div>
      <div class="field"><label for="c">Contraseña</label><input type="password" id="c" name="password" autocomplete="current-password"></div>
      <div class="err" id="e"></div>
      <button class="btn p" type="submit" id="b">Iniciar sesión</button>
    </form>
  </div>`;
  $('f').onsubmit = async ev => {
    ev.preventDefault(); const b = $('b'), e = $('e'); b.disabled = true; e.textContent = '';
    try { yo = await api('/login', { method: 'POST', body: { usuario: $('u').value, clave: $('c').value } }); TOKEN.set(yo.token); delete yo.token; go(yo.debe_cambiar ? '#/cambiar' : '#/'); route(); }
    catch (x) { e.textContent = x.message; b.disabled = false; $('c').value = ''; $('c').focus(); }
  };
}
function vistaCambiar() {
  $app.innerHTML = `
  <div class="login">
    <div class="art"><div class="txt"><h1>Una contraseña solo tuya</h1><p>Es tu primer ingreso o un administrador la restableció.</p></div></div>
    <form class="form" id="f">
      <img class="logo" src="/assets/tc/logo-tarjeta-cencosud.png" alt="Tarjeta Cencosud">
      <div class="kick">Seguridad</div><h2>Cambia tu contraseña</h2>
      <p class="sub">Con mayúsculas, minúsculas y un número.</p>
      <div class="field"><label>Contraseña actual</label><input type="password" id="a" autocomplete="current-password"></div>
      <div class="field"><label>Nueva contraseña</label><input type="password" id="n" autocomplete="new-password"></div>
      <div class="field"><label>Repítela</label><input type="password" id="r" autocomplete="new-password"></div>
      <div class="err" id="e"></div><button class="btn p" type="submit">Guardar y continuar</button>
    </form>
  </div>`;
  $('f').onsubmit = async ev => {
    ev.preventDefault(); $('e').textContent = '';
    if ($('n').value !== $('r').value) { $('e').textContent = 'Las contraseñas nuevas no coinciden.'; return; }
    try { const rc = await api('/cambiar-clave', { method: 'POST', body: { actual: $('a').value, nueva: $('n').value } }); if (rc.token) TOKEN.set(rc.token); yo.debe_cambiar = false; go('#/'); route(); }
    catch (x) { $('e').textContent = x.message; }
  };
}

// ------------------------------------------------------------------ inicio
const ESTADO = { borrador: 'Sin generar', cruzando: 'Generando', revision: 'Por verificar', exportada: 'Descargable', error: 'Con error' };
async function vistaInicio() {
  const tr = await api('/trabajos');
  shell(`
    ${tit('Inicio', '¿Qué matriz vas a <em>generar</em>?', 'hola')}
    <div class="hola"><div><b>Hola, ${esc((yo.nombre || '').split(/[ (]/)[0])}</b><span>Jumbo y Metro entregan columnas distintas, por eso eliges primero. Sube lo del correo y la plataforma hace el resto.</span></div></div>
    <div class="elige">
      <button class="cadena rise" data-c="jumbo" aria-label="Jumbo"><img class="logo-cadena" src="/assets/tc/logo-jumbo.png" alt="Jumbo Cencosud"><div class="sub">Página, nomenclatura, producto, la dinámica completa, descuento y pague/lleve con Tarjeta Cencosud, legales, precio y PUM.</div><div class="go">Empezar →</div></button>
      <button class="cadena rise" data-c="metro" aria-label="Metro"><img class="logo-cadena" src="/assets/tc/logo-metro.png" alt="Metro Cencosud"><div class="sub">La misma dinámica, más los gramajes y las unidades por promoción de cada producto.</div><div class="go">Empezar →</div></button>
    </div>
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin:46px 0 12px"><h2 class="s" style="margin:0">Últimas generaciones</h2><a href="#/historial" class="sm" style="font-weight:700;color:var(--red-ink)">Ver todo el historial →</a></div>
    ${tr.length ? `<table class="t"><tr><th>Cuándo</th><th>Cadena</th><th>Matriz</th><th>Quién</th><th>Estado</th><th></th></tr>
      ${tr.slice(0, 5).map(t => `<tr><td class="xs">${fecha(t.creada_en, true)}</td><td><b>${esc(t.cadena)}</b></td><td>${t.matriz_id ? esc((t.nombre || '').replace(/^[^·]+· /, '')) : '<span class="muted">sin elegir</span>'}</td><td>${esc(t.autor)}</td>
        <td>${esc(ESTADO[t.estado] || t.estado)}</td><td style="white-space:nowrap">
        ${t.archivo_export ? `<a class="btn sm ghost" href="/api/descargas/${encodeURIComponent(t.archivo_export)}">Descargar</a> ` : ''}
        <a class="btn sm ghost" href="#/generar/${t.id}">Abrir</a></td></tr>`).join('')}</table>` : '<p class="muted">Todavía no hay generaciones.</p>'}`, 'inicio');
  document.querySelectorAll('.cadena').forEach(b => b.onclick = async () => {
    try { const r = await api('/trabajos', { method: 'POST', body: { cadena: b.dataset.c } }); go('#/generar/' + r.id); } catch (x) { toast(x.message, true); }
  });
}

// ------------------------------------------------------------- generación
let J = null, biblio = [], cambiando = false, qBib = '';
let cola = [], qi = 0, caps = [], elegida = {}, soloUna = false;

async function vistaGenerar(id) {
  clearInterval(timer);
  J = await api('/trabajos/' + id);
  if (J.estado === 'cruzando') return pantallaProgreso();
  if (['revision', 'exportada'].includes(J.estado)) {
    caps = await api(`/trabajos/${J.id}/capturas`);
    cola = caps.filter(c => !c.duplicada_de && c.estado === 'pendiente').map(c => c.id); qi = 0; soloUna = false;
    return cola.length ? pantallaVerificar() : pantallaListo();
  }
  biblio = await api('/biblioteca?cadena=' + J.cadena);
  pantallaPreparar();
}

const cab = (sub, prop = 'subir') => tit(`${esc(J.cadena)} · generación`, sub, prop);
function zona(id, titulo, ayuda, accept) {
  return `<label class="zona chica" id="${id}"><strong>${titulo}</strong><span class="sm muted">${ayuda}</span><input type="file" multiple accept="${accept}"></label>`;
}
function conectar(id, subir) {
  const z = $(id); if (!z) return; const inp = z.querySelector('input');
  inp.onchange = () => subir([...inp.files]);
  ['dragenter', 'dragover'].forEach(e => z.addEventListener(e, ev => { ev.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(e => z.addEventListener(e, ev => { ev.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', ev => subir([...ev.dataTransfer.files]));
}
async function subir(ruta, files) {
  if (!files.length) return;
  const fd = new FormData(); files.forEach(f => fd.append('archivos', f));
  toast('Subiendo ' + files.length + (files.length > 1 ? ' archivos…' : ' archivo…'));
  try {
    const r = await api(`/trabajos/${J.id}/${ruta}`, { method: 'POST', form: fd });
    (r.errores || []).forEach(e => toast(`${e.archivo}: ${e.error}`, true));
    // Siempre se dice qué se recibió, también cuando fue nada: antes un .zip sin imágenes se perdía en silencio.
    const caps = (r.creadas || []).length, pdfs = (r.cargados || []).reduce((t, x) => t + (x.paginas || 0), 0);
    const aPdf = (r.redirigidos || []).filter(x => x.paso === 'pdf').reduce((t, x) => t + (x.paginas || 0), 0);
    const aCap = (r.redirigidos || []).filter(x => x.paso === 'capturas').reduce((t, x) => t + (x.capturas || 0), 0);
    if (caps) toast(`${caps} captura${caps > 1 ? 's' : ''} recibida${caps > 1 ? 's' : ''}.`);
    if (pdfs) toast(`${pdfs} página${pdfs > 1 ? 's' : ''} en PDF recibida${pdfs > 1 ? 's' : ''}.`);
    if (aPdf) toast(`Eso eran PDF: lo puse en el paso 2 (${aPdf} página${aPdf > 1 ? 's' : ''}).`);
    if (aCap) toast(`Eso eran imágenes: las puse en el paso 1 (${aCap}).`);
    if (!caps && !pdfs && !aPdf && !aCap && !(r.errores || []).length) toast('No encontré nada que guardar en lo que subiste.', true);
    J = await api('/trabajos/' + J.id); pantallaPreparar();
  } catch (x) { toast(x.message, true); }
}

function selectorMatriz() {
  const k = qBib.trim().toLowerCase();
  const lista = biblio.filter(m => !k || m.nombre.toLowerCase().includes(k));
  if (!biblio.length) return '<div class="aviso">Todavía no hay matrices de esta cadena en la biblioteca. Pídele a Catalogos que la suba.</div>';
  const porAnio = {};
  lista.forEach(m => { ((porAnio[m.anio] ||= {})[m.mes] ||= []).push(m); });
  const anios = Object.keys(porAnio).sort((a, b) => b - a);
  return `<input type="search" id="qb" placeholder="Buscar matriz" value="${esc(qBib)}" style="margin-bottom:10px">
    <div class="acc">${anios.map((a, ia) => Object.keys(porAnio[a]).sort((x, y) => y - x).map((mes, im) => {
      const it = porAnio[a][mes];
      return `<details ${(ia === 0 && im === 0) || k ? 'open' : ''}><summary><span>${MESES[mes - 1]} ${a}</span><span class="muted xs">${it.length} matriz${it.length > 1 ? 'ces' : ''}</span></summary>
        ${it.map(m => `<div class="item ${J.matriz_id === m.id ? 'sel' : ''}" data-m="${m.id}"><span class="radio"></span>
          <div><div class="nm">${esc(m.nombre)}</div><div class="meta">${m.filas} filas · ${esc(m.vigencias.slice(0, 2).join(' · ') || 'sin vigencia')}</div></div></div>`).join('')}</details>`;
    }).join('')).join('') || '<p class="muted">Sin resultados.</p>'}</div>`;
}

function pantallaPreparar() {
  const nCap = J.capturas.filter(c => !c.duplicada_de).length, dups = J.capturas.length - nCap;
  const okCap = nCap > 0, okZip = J.paginas_pdf > 0, okMat = !!J.matriz;
  const falta = [!okCap && 'las capturas', !okZip && 'el .zip', !okMat && 'la matriz'].filter(Boolean);
  const pickMatriz = !okMat || cambiando;
  shell(`${cab('Genera tu <b>matriz</b>', 'subir')}
    <p class="muted" style="margin:10px 0 24px">Tres pasos y listo. La plataforma solo te pregunta lo que no sepa.</p>
    <div class="bloque rise"><div class="top"><span class="n">01</span><h2>Capturas</h2>${okCap ? `<span class="tag ok listo">${I.check}${nCap}</span>` : ''}</div>
      ${zona('z-cap', 'Arrastra las capturas del correo', 'imágenes sueltas o un .zip de imágenes', '.png,.jpg,.jpeg,.webp,.zip')}
      ${okCap ? `<div class="thumbs">${J.capturas.slice(0, 30).map(c => `<span class="${c.duplicada_de ? 'dup' : ''}"><img data-api-src="/api/trabajos/${J.id}/capturas/${c.id}/imagen" title="${esc(c.nombre)}"></span>`).join('')}</div>
        ${dups ? `<p class="xs" style="margin-top:8px;color:var(--red-ink)">${dups} duplicada${dups > 1 ? 's' : ''}: se cuentan una sola vez.</p>` : ''}` : ''}</div>
    <div class="bloque rise"><div class="top"><span class="n">02</span><h2>Páginas en PDF (.zip)</h2>${okZip ? `<span class="tag ok listo">${I.check}${J.paginas_pdf} páginas</span>` : ''}</div>
      ${zona('z-zip', 'Arrastra el .zip de ' + esc(J.cadena === 'jumbo' ? 'Jumbo' : 'Metro'), 'el que viene anclado al correo', '.zip,.pdf')}</div>
    <div class="bloque rise"><div class="top"><span class="n">03</span><h2>Matriz</h2>${okMat ? `<span class="tag ok listo">${I.check}elegida</span>` : ''}</div>
      ${okMat && !pickMatriz ? `<div class="sel-matriz"><div><div class="cap">${MESES[J.matriz.mes - 1]} ${J.matriz.anio}</div><b>${esc(J.matriz.nombre)}</b></div>
        <button class="btn sm ghost" id="cambiar" style="margin-left:auto">Cambiar</button></div>` : selectorMatriz()}</div>
    <div class="gen"><button class="btn p" id="gen" ${falta.length ? 'disabled' : ''}>Generar matriz</button>
      <span class="sm muted">${falta.length ? 'Falta: ' + falta.join(', ') + '.' : 'Todo listo.'}</span></div>`, 'inicio');
  conectar('z-cap', f => subir('capturas', f)); conectar('z-zip', f => subir('pdf', f));
  document.querySelectorAll('[data-m]').forEach(d => d.onclick = async () => {
    try { await api(`/trabajos/${J.id}/matriz`, { method: 'PUT', body: { matriz_id: +d.dataset.m } }); cambiando = false; J = await api('/trabajos/' + J.id); pantallaPreparar(); }
    catch (x) { toast(x.message, true); }
  });
  const q = $('qb'); if (q) { q.oninput = () => { qBib = q.value; const pos = q.selectionStart; pantallaPreparar(); const n = $('qb'); n.focus(); n.setSelectionRange(pos, pos); }; }
  const cb = $('cambiar'); if (cb) cb.onclick = () => { cambiando = true; pantallaPreparar(); };
  $('gen').onclick = async () => {
    try { await api(`/trabajos/${J.id}/generar`, { method: 'POST' }); J.estado = 'cruzando'; pantallaProgreso(); } catch (x) { toast(x.message, true); }
  };
}

// -------- progreso
function pantallaProgreso() {
  shell(`${cab('Leyendo tus <b>dinámicas</b>', 'reloj')}
    <div class="rise" style="max-width:640px;margin:34px 0">
      <div class="barra" style="margin:0 0 12px;height:10px"><i id="pb" style="width:${(J.progreso || 0) * 100}%"></i></div>
      <p class="sm muted" id="pm"><span class="spin"></span>&nbsp; ${esc(J.mensaje || 'Iniciando…')}</p>
      <p class="xs muted" style="margin-top:22px">Todo se lee dentro de este equipo. Puedes dejar esta pantalla abierta.</p></div>`, 'inicio');
  clearInterval(timer);
  timer = setInterval(async () => {
    try {
      const e = await api(`/trabajos/${J.id}/estado`);
      if ($('pb')) $('pb').style.width = (e.progreso * 100) + '%';
      if ($('pm')) $('pm').innerHTML = `<span class="spin"></span>&nbsp; ${esc(e.mensaje)}`;
      if (e.estado === 'revision') { clearInterval(timer); vistaGenerar(J.id); }
      if (e.estado === 'error') { clearInterval(timer); toast(e.mensaje, true); J.estado = 'borrador'; biblio = await api('/biblioteca?cadena=' + J.cadena); pantallaPreparar(); }
    } catch { clearInterval(timer); }
  }, 1200);
}

// -------- verificación rápida (solo lo dudoso)
const nomDto = { omp_dto: 'OMP', tmc_dto: 'Tarjeta (TMC)', puntos_dto: 'Puntos' };
function chipsFila(f) {
  if (!f) return '';
  const out = [];
  for (const k of ['omp_dto', 'tmc_dto', 'puntos_dto']) if (f[k]) out.push(`<span class="chip dto">${esc(f[k])}% ${nomDto[k]}</span>`);
  for (const t of ['omp', 'tmc', 'puntos']) if (f['pague_' + t]) out.push(`<span class="chip dto">paga ${esc(f['pague_' + t])} lleva ${esc(f['lleve_' + t])} ${nomDto[t + '_dto']}</span>`);
  if (f.unidades) out.push(`<span class="chip">${esc(f.unidades)}</span>`);
  if (f.vigencia) out.push(`<span class="chip">${esc(f.vigencia)}</span>`);
  return out.join('');
}
function pantallaVerificar(otras = false) {
  const x = caps.find(c => c.id === cola[qi]); if (!x) return pantallaListo();
  const cands = x.candidatas || [];
  const nom = elegida[x.id] || x.decision?.filas?.[0] || cands[0]?.nomenclatura;
  const cd = cands.find(c => c.nomenclatura === nom) || cands[0];
  const f = cd?.fila;
  const difs = x.diferencias || [];
  const ub = x.ubicacion;
  shell(`${cab(soloUna ? 'Revisa esta <b>dinámica</b>' : 'Verificación <b>rápida</b>', 'lupa')}
    <p class="muted" style="margin:10px 0 0">${soloUna ? '' : `La plataforma no está segura de ${cola.length === 1 ? 'esta dinámica' : 'estas ' + cola.length + ' dinámicas'}. Confirma o corrige.`}</p>
    <div class="pasos-v">${cola.map((_, i) => `<i class="${i < qi ? 'h' : i === qi ? 'a' : ''}"></i>`).join('')}</div>
    <div class="verif rise">
      <div><div class="cap" style="margin-bottom:8px">Captura ${qi + 1} de ${cola.length}</div>
        <div class="cap-img"><img data-api-src="/api/trabajos/${J.id}/capturas/${x.id}/imagen" alt=""></div>
        ${ub && ub.puntaje >= .5 ? `<div class="cap" style="margin:16px 0 8px">En la página ${ub.pagina} del PDF</div><div class="cap-img pdf" style="background:var(--g050)"><img data-api-src="/api/trabajos/${J.id}/capturas/${x.id}/recorte" alt="" onerror="this.parentNode.remove()"></div>` : '<div class="aviso" style="margin-top:14px">No pude ubicarla en los PDF.</div>'}</div>
      <div>
        <div class="pregunta">${cd ? '¿Es esta la dinámica?' : 'No encontré una fila clara.'}</div>
        ${cd ? `<div class="cand sel" style="cursor:default"><div class="nm">${esc(cd.nomenclatura)} · PÁG. ${esc(f?.pagina)}</div>
          <div class="pr">${esc(f?.producto)}${f?.producto_2 ? ' // ' + esc(f.producto_2) : ''}</div><div>${chipsFila(f)}</div>
          <div class="xs muted" style="margin-top:4px">${esc((cd.motivos || []).join(' · '))}</div></div>` : ''}
        ${difs.length ? `<div class="dif"><span class="tag no">Diferencia</span> <span class="sm">La captura dice algo distinto a la matriz.</span>
          <table><tr><th>Dato</th><th>Matriz</th><th>Captura</th></tr>${difs.map(d => `<tr><td>${esc(d.campo)}</td><td>${esc(d.matriz)}</td><td><b>${esc(d.captura)}</b></td></tr>`).join('')}</table>
          ${f ? `<p class="xs muted" style="margin-top:10px">Se usa la matriz. Si debe ir otro valor, cámbialo (queda anotado en el Excel):</p>
          <div class="ajuste">${['tmc_dto'].map(k => `<div><label>Descuento Tarjeta (TMC) %</label><input type="text" data-aj="${k}" value="${esc(f[k] ?? '')}"></div>`).join('')}</div>` : ''}</div>` : ''}
        <div class="botones">
          <button class="btn p" id="si" ${cd ? '' : 'disabled'}>Sí, es esta</button>
          <button class="btn" id="otra">Es otra</button>
          <button class="btn ghost" id="no">No está en la matriz</button>
          ${soloUna ? '<button class="btn ghost" id="volver">Volver</button>' : ''}
        </div>
        <p class="atajos"><kbd>Enter</kbd> confirma · <kbd>→</kbd> salta</p>
        <div id="extra">${otras ? panelOtras(x, cands, nom) : ''}</div>
      </div>
    </div>`, 'inicio');
  $('si').onclick = () => decidir(x, 'confirmada', cd?.nomenclatura, f);
  $('no').onclick = () => decidir(x, 'sin_cruce');
  $('otra').onclick = () => pantallaVerificar(true);
  const v = $('volver'); if (v) v.onclick = () => pantallaListo();
  if (otras) enlazarOtras(x);
}
function panelOtras(x, cands, nom) {
  return `<div class="buscador"><div class="cap" style="margin-bottom:8px">Otras filas posibles</div>
    ${cands.filter(c => c.nomenclatura !== nom).slice(0, 4).map(c => `<div class="cand" data-n="${esc(c.nomenclatura)}"><div class="nm">${esc(c.nomenclatura)} · PÁG. ${esc(c.fila?.pagina)}</div>
      <div class="pr" style="font-size:14px">${esc(c.fila?.producto)}</div><div>${chipsFila(c.fila)}</div></div>`).join('')}
    <input type="search" id="q" placeholder="O busca por producto o nomenclatura" style="margin-top:6px"><div class="res" id="res"></div></div>`;
}
function enlazarOtras(x) {
  document.querySelectorAll('#extra .cand').forEach(c => c.onclick = () => { elegida[x.id] = c.dataset.n; pantallaVerificar(false); });
  const q = $('q'); let t;
  const buscar = async () => {
    const f = await api(`/trabajos/${J.id}/filas?q=${encodeURIComponent(q.value)}`);
    $('res').innerHTML = f.map(r => `<div data-n="${esc(r.nomenclatura)}"><b class="num xs">${esc(r.nomenclatura)} · PÁG. ${esc(r.pagina)}</b><br>${esc(r.producto)}</div>`).join('') || '<div class="muted">Sin resultados.</div>';
    document.querySelectorAll('#res [data-n]').forEach(d => d.onclick = () => {
      const fila = f.find(r => r.nomenclatura === d.dataset.n);
      if (!x.candidatas.some(c => c.nomenclatura === fila.nomenclatura)) x.candidatas.unshift({ nomenclatura: fila.nomenclatura, puntaje: 0, motivos: ['elegida a mano'], fila });
      elegida[x.id] = fila.nomenclatura; pantallaVerificar(false);
    });
  };
  q.oninput = () => { clearTimeout(t); t = setTimeout(buscar, 250); };
}
async function decidir(x, estado, nom, fila) {
  const ajuste = {};
  document.querySelectorAll('[data-aj]').forEach(i => { const v = i.value.trim(); if (v !== '' && String(fila?.[i.dataset.aj] ?? '') !== v) ajuste[i.dataset.aj] = isNaN(+v) ? v : +v; });
  const body = { filas: estado === 'confirmada' ? [nom] : [], estado, nota: '', ajustes: Object.keys(ajuste).length && nom ? { [nom]: ajuste } : {} };
  try {
    await api(`/trabajos/${J.id}/capturas/${x.id}/decision`, { method: 'PUT', body });
    x.estado = estado; x.decision = body;
    caps.filter(c => c.duplicada_de === x.id).forEach(c => { c.estado = estado; });
    qi++; qi < cola.length ? pantallaVerificar() : (soloUna ? pantallaListo() : pantallaListo());
  } catch (e) { toast(e.message, true); }
}
addEventListener('keydown', e => {
  if (!/generar/.test(location.hash) || !$('si') || ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
  if (e.key === 'Enter' && !$('si').disabled) { e.preventDefault(); $('si').click(); }
  if (e.key === 'ArrowRight') { qi = Math.min(cola.length - 1, qi + 1); pantallaVerificar(); }
});

// -------- listo y descarga
function pantallaListo() {
  const t = caps.filter(c => !c.duplicada_de);
  const ok = t.filter(c => c.estado === 'confirmada').length, sin = t.filter(c => c.estado === 'sin_cruce').length;
  const auto = t.filter(c => c.estado === 'confirmada' && c.decision?.auto).length;
  const pend = t.filter(c => c.estado === 'pendiente').length;
  shell(`${cab('Tu matriz está <b>lista</b>', 'check')}
    <div class="listo-g rise" style="margin-top:22px">
      <div class="kick">${esc(J.nombre)}</div>
      <h2>${ok} dinámica${ok === 1 ? '' : 's'}</h2>
      <p class="sm muted" style="margin-bottom:20px">${auto} las reconoció la plataforma sola${ok - auto ? ` · ${ok - auto} las verificaste tú` : ''}${sin ? ` · <b>${sin}</b> sin cruce` : ''}${pend ? ` · <b>${pend}</b> quedaron sin revisar` : ''}.</p>
      ${pend ? `<div class="aviso">Quedan ${pend} dinámicas sin verificar. Irán a la hoja "Sin cruce" del Excel.<br><button class="btn sm" id="vpend" style="margin-top:8px">Verificarlas ahora</button></div>` : ''}
      <div class="botones" style="margin-top:6px"><button class="btn p" id="desc" ${ok ? '' : 'disabled'}>Descargar matriz</button><a class="btn" href="#/">Generar otra</a></div>
      <p class="xs muted" id="dmsg" style="margin-top:12px"></p></div>
    <details style="margin-top:30px;max-width:880px"><summary class="sm" style="cursor:pointer"><b>Revisar una dinámica</b></summary>
      <div class="thumbs" style="margin-top:12px">${t.map(c => `<span data-r="${c.id}" style="cursor:pointer;position:relative"><img data-api-src="/api/trabajos/${J.id}/capturas/${c.id}/imagen" title="${esc(c.nombre)}" style="${c.estado !== 'confirmada' ? 'outline:2px solid var(--red)' : ''}"></span>`).join('')}</div></details>`, 'inicio');
  $('desc').onclick = async e => {
    e.target.disabled = true; $('dmsg').innerHTML = '<span class="spin"></span> Armando el Excel…';
    try { const r = await api(`/trabajos/${J.id}/exportar`, { method: 'POST' }); $('dmsg').textContent = 'Descargando ' + r.archivo; J.archivo_export = r.archivo;
      await descargar('/api/descargas/' + encodeURIComponent(r.archivo)); e.target.disabled = false; e.target.textContent = 'Descargar de nuevo'; }
    catch (x) { $('dmsg').textContent = ''; toast(x.message, true); e.target.disabled = false; }
  };
  const vp = $('vpend'); if (vp) vp.onclick = () => { cola = caps.filter(c => !c.duplicada_de && c.estado === 'pendiente').map(c => c.id); qi = 0; soloUna = false; pantallaVerificar(); };
  document.querySelectorAll('[data-r]').forEach(d => d.onclick = () => { cola = [+d.dataset.r]; qi = 0; soloUna = true; pantallaVerificar(); });
}

// ------------------------------------------------------------- matrices
async function vistaMatrices() {
  const lista = await api('/biblioteca');
  const puedeEditar = m => yo.rol === 'admin' || m.subido_por_id === yo.id;
  const porAnio = {};
  lista.forEach(m => { ((porAnio[m.anio] ||= {})[m.mes] ||= []).push(m); });
  shell(`${tit('Biblioteca', 'Matrices <b>aprobadas</b>', 'libros')}
    <p class="muted" style="margin:12px 0 22px;max-width:48em">Sube aquí las matrices ya finalizadas. El equipo de Tarjeta las elige desde su pantalla, agrupadas por mes y año. Puedes editar y reemplazar las que subiste tú.</p>
    <div class="panel"><h2>Subir una matriz</h2>
      <label class="zona chica" id="z-m" style="margin-top:12px"><strong>Arrastra la matriz (.xlsx)</strong><span class="sm muted">la cadena, el mes y el año se detectan; puedes corregirlos</span><input type="file" accept=".xlsx"></label>
      <div id="form-m"></div></div>
    <div class="acc" style="margin-top:28px">${Object.keys(porAnio).sort((a, b) => b - a).map(a => Object.keys(porAnio[a]).sort((x, y) => y - x).map((mes, i) => `
      <details open><summary><span>${MESES[mes - 1]} ${a}</span><span class="muted xs">${porAnio[a][mes].length}</span></summary>
      ${porAnio[a][mes].map(m => `<div class="item" style="cursor:default"><div><div class="nm">${esc(m.nombre)} <span class="tag ${m.cadena === 'jumbo' ? 'ok' : 'gris'}" style="margin-left:6px">${esc(m.cadena)}</span></div>
        <div class="meta">${m.filas} filas · ${esc(m.vigencias.slice(0, 2).join(' · ') || 'sin vigencia')} · subida por ${esc(m.subido_por)} el ${fecha(m.subido_en)}</div></div>
        <div class="acciones">${puedeEditar(m) ? `<button class="btn sm ghost" data-ed="${m.id}">Editar</button><label class="btn sm ghost" style="cursor:pointer">Reemplazar<input type="file" accept=".xlsx" data-re="${m.id}" style="display:none"></label><button class="btn sm ghost" data-qt="${m.id}">Quitar</button>` : ''}</div></div>`).join('')}</details>`).join('')).join('') || '<p class="muted">Todavía no hay matrices.</p>'}</div>
    <dialog id="dlg"><h3>Editar matriz</h3><div class="field"><label>Nombre</label><input type="text" id="en"></div>
      <div class="dos" style="gap:14px"><div class="field"><label>Mes</label><select id="em">${MESES.map((m, i) => `<option value="${i + 1}">${m}</option>`).join('')}</select></div>
      <div class="field"><label>Año</label><input type="text" id="ea"></div></div><div class="err" id="ee"></div>
      <div style="display:flex;gap:10px;justify-content:flex-end"><button class="btn ghost" id="ec">Cancelar</button><button class="btn p" id="eg">Guardar</button></div></dialog>`, 'matrices');
  const refresh = () => vistaMatrices();
  // subir
  const z = $('z-m'), inp = z.querySelector('input');
  const analizar = async f => {
    if (!f) return; const fd = new FormData(); fd.append('archivo', f);
    try {
      const a = await api('/biblioteca/analizar', { method: 'POST', form: fd });
      $('form-m').innerHTML = `<div class="fila-inputs">
        <div><label>Archivo</label><b class="sm">${esc(f.name)}</b><small>${a.filas} filas · hoja ${esc(a.hoja)}</small></div>
        <div><label>Cadena</label><select id="mc"><option value="jumbo" ${a.cadena === 'jumbo' ? 'selected' : ''}>Jumbo</option><option value="metro" ${a.cadena === 'metro' ? 'selected' : ''}>Metro</option></select></div>
        <div><label>Mes</label><select id="mm">${MESES.map((m, i) => `<option value="${i + 1}" ${a.mes === i + 1 ? 'selected' : ''}>${m}</option>`).join('')}</select></div>
        <div><label>Año</label><input type="text" id="ma" value="${a.anio}"></div></div>
        ${a.avisos.map(x => `<div class="aviso">${esc(x)}</div>`).join('')}
        <label class="sm" style="display:flex;gap:10px;margin:12px 0;cursor:pointer"><input type="checkbox" id="mok" style="accent-color:#EF3B3A"><span>Confirmo que es la matriz <b>aprobada</b>.</span></label>
        <button class="btn p" id="pub">Publicar en la biblioteca</button>`;
      $('pub').onclick = async () => {
        const g = new FormData(); g.append('archivo', f); g.append('cadena', $('mc').value); g.append('mes', $('mm').value); g.append('anio', $('ma').value); g.append('aprobada', $('mok').checked ? '1' : '0');
        try { await api('/biblioteca', { method: 'POST', form: g }); toast('Matriz publicada.'); refresh(); } catch (x) { toast(x.message, true); }
      };
    } catch (x) { toast(x.message, true); }
  };
  inp.onchange = () => analizar(inp.files[0]);
  ['dragenter', 'dragover'].forEach(e => z.addEventListener(e, ev => { ev.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(e => z.addEventListener(e, ev => { ev.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', ev => analizar(ev.dataTransfer.files[0]));
  // editar / reemplazar / quitar
  document.querySelectorAll('[data-ed]').forEach(b => b.onclick = () => {
    const m = lista.find(x => x.id === +b.dataset.ed);
    $('en').value = m.nombre; $('em').value = m.mes; $('ea').value = m.anio; $('ee').textContent = ''; $('dlg').showModal();
    $('ec').onclick = () => $('dlg').close();
    $('eg').onclick = async () => { try { await api('/biblioteca/' + m.id, { method: 'PUT', body: { nombre: $('en').value, mes: +$('em').value, anio: +$('ea').value } }); $('dlg').close(); refresh(); } catch (x) { $('ee').textContent = x.message; } };
  });
  document.querySelectorAll('[data-re]').forEach(i => i.onchange = async () => {
    const fd = new FormData(); fd.append('archivo', i.files[0]);
    try { await api(`/biblioteca/${i.dataset.re}/reemplazar`, { method: 'POST', form: fd }); toast('Archivo reemplazado.'); refresh(); } catch (x) { toast(x.message, true); }
  });
  document.querySelectorAll('[data-qt]').forEach(b => b.onclick = async () => {
    if (!confirm('¿Quitar esta matriz de la biblioteca? Las generaciones ya hechas no se afectan.')) return;
    try { await api('/biblioteca/' + b.dataset.qt, { method: 'DELETE' }); refresh(); } catch (x) { toast(x.message, true); }
  });
}

// ----------------------------------------------------------------- historial
const dur = s => s == null ? '—' : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')} s`;
const H = { q: '', cadena: '', estado: '', usuario: '', rango: 'todo', n: 50 };
async function vistaHistorial() {
  const qs = () => `q=${encodeURIComponent(H.q)}&cadena=${H.cadena}&estado=${H.estado}&usuario=${encodeURIComponent(H.usuario)}&rango=${H.rango}&limite=${H.n}`;
  const d = await api('/historial?' + qs());
  const fila = t => `<tr><td class="xs" style="white-space:nowrap">${fecha(t.creada_en, true)}</td>
    <td><span class="tag ${t.cadena === 'jumbo' ? 'ok' : 'gris'}">${esc(t.cadena)}</span></td>
    <td>${t.matriz_id ? esc((t.nombre || '').replace(/^[^·]+· /, '')) : '<span class="muted">sin elegir</span>'}</td>
    <td>${esc(t.autor)}</td>
    <td><b>${t.capturas}</b>${t.capturas ? `<div class="xs muted">${t.auto} solas · ${t.verificadas} verif. · ${t.sin_cruce} sin cruce</div>` : ''}</td>
    <td class="xs">${dur(t.duracion)}</td><td>${esc(ESTADO[t.estado] || t.estado)}</td>
    <td style="white-space:nowrap">${t.archivo_export ? `<a class="btn sm ghost" href="/api/descargas/${encodeURIComponent(t.archivo_export)}">Descargar</a> ` : ''}<a class="btn sm ghost" href="#/generar/${t.id}">Abrir</a></td></tr>`;
  const opt = (v, t, sel) => `<option value="${v}" ${sel === v ? 'selected' : ''}>${t}</option>`;
  shell(`${tit('Seguimiento', '<b>Historial</b> de generaciones', 'reloj')}
    <p class="muted" style="margin:12px 0 20px;max-width:46em">Todas las matrices que se han generado, quién las hizo y su descarga.</p>
    <div class="filtros">
      <div style="min-width:240px"><label class="cap">Buscar por matriz</label><input type="search" id="hq" value="${esc(H.q)}" placeholder="Ej. Octavilla"></div>
      <div><label class="cap">Cadena</label><select id="hc">${opt('', 'Todas', H.cadena)}${opt('jumbo', 'Jumbo', H.cadena)}${opt('metro', 'Metro', H.cadena)}</select></div>
      <div><label class="cap">Estado</label><select id="he">${opt('', 'Todos', H.estado)}${Object.entries(ESTADO).map(([k, v]) => opt(k, v, H.estado)).join('')}</select></div>
      <div><label class="cap">Usuario</label><select id="hu">${opt('', 'Todos', H.usuario)}${d.usuarios.map(x => opt(x, x, H.usuario)).join('')}</select></div>
      <div><label class="cap">Período</label><select id="hr">${opt('todo', 'Todo', H.rango)}${opt('mes', 'Este mes', H.rango)}${opt('90', 'Últimos 90 días', H.rango)}${opt('anio', 'Este año', H.rango)}</select></div></div>
    <p class="sm muted" style="margin-bottom:10px"><b>${d.total}</b> ${d.total === 1 ? 'generación' : 'generaciones'}${d.total > d.items.length ? ` · mostrando ${d.items.length}` : ''}</p>
    ${d.items.length ? `<table class="t"><tr><th>Cuándo</th><th>Cadena</th><th>Matriz</th><th>Quién</th><th>Dinámicas</th><th>Cruce</th><th>Estado</th><th></th></tr>${d.items.map(fila).join('')}</table>
      ${d.total > d.items.length ? '<div style="margin-top:16px"><button class="btn" id="mas">Mostrar más</button></div>' : ''}` : '<p class="muted" style="padding:30px 0">No hay generaciones con esos filtros.</p>'}`, 'historial');
  const on = (id, k) => { $(id).onchange = e => { H[k] = e.target.value; H.n = 50; vistaHistorial(); }; };
  on('hc', 'cadena'); on('he', 'estado'); on('hu', 'usuario'); on('hr', 'rango');
  let t; $('hq').oninput = e => { clearTimeout(t); t = setTimeout(async () => { H.q = e.target.value; H.n = 50; const pos = e.target.selectionStart; await vistaHistorial(); const n = $('hq'); n.focus(); n.setSelectionRange(pos, pos); }, 350); };
  const m = $('mas'); if (m) m.onclick = () => { H.n += 50; vistaHistorial(); };
}

// ----------------------------------------------------------------- reportes
const R = { rango: 'mes', cadena: '', tabla: false };
const MES_C = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const etqMes = k => `${MES_C[+k.slice(5) - 1]} ${k.slice(2, 4)}`;
async function vistaReportes() {
  const d = await api(`/reportes?rango=${R.rango}&cadena=${R.cadena}`);
  const k = d.kpis, e = d.estados, tot = k.dinamicas;
  const pct = n => tot ? Math.round(100 * n / tot) : 0;
  const maxMes = Math.max(1, ...d.por_mes.map(m => m.jumbo + m.metro));
  const segs = [['auto', 'Reconocidas solas', 'var(--naranja)', ''], ['verificadas', 'Verificadas por una persona', 'var(--azul)', ''],
                ['sin_cruce', 'Sin cruce', 'var(--rojo)', ''], ['pendientes', 'Por revisar', '', 'hatch']];
  const seg = (b, n) => `<tr><td><b>${esc(b)}</b></td><td>${n.generaciones}</td><td>${n.dinamicas}</td><td>${n.dinamicas ? Math.round(100 * n.auto / n.dinamicas) + '%' : '—'}</td></tr>`;
  const vacio = !k.generaciones;
  shell(`${tit('Seguimiento', '<b>Reportes</b> de uso', 'grafica')}
    <p class="muted" style="margin:12px 0 20px;max-width:46em">Cómo se está usando la plataforma y cuánto trabajo se está evitando.</p>
    <div class="filtros" style="align-items:center">
      <div class="tabs">${[['mes', 'Este mes'], ['90', '90 días'], ['anio', 'Este año'], ['todo', 'Todo']].map(([v, t]) => `<button data-r="${v}" class="${R.rango === v ? 'on' : ''}">${t}</button>`).join('')}</div>
      <div class="tabs">${[['', 'Todas'], ['jumbo', 'Jumbo'], ['metro', 'Metro']].map(([v, t]) => `<button data-c="${v}" class="${R.cadena === v ? 'on' : ''}">${t}</button>`).join('')}</div></div>
    ${vacio ? '<div class="aviso" style="margin-top:20px">Todavía no hay generaciones terminadas en este período.</div>' : ''}
    <div class="kpis5 rise">
      <div><span class="cap">Generaciones</span><b>${k.generaciones}</b></div>
      <div><span class="cap">Dinámicas procesadas</span><b>${k.dinamicas}</b></div>
      <div><span class="cap">Reconocidas solas</span><b>${k.pct_auto == null ? '—' : k.pct_auto + '%'}</b></div>
      <div><span class="cap">Descargas</span><b>${k.descargas}</b></div>
      <div><span class="cap">Cruce promedio</span><b style="font-size:38px">${dur(k.tiempo_prom)}</b></div></div>
    <div class="dos" style="margin-top:26px;align-items:start">
      <div class="panel"><div style="display:flex;justify-content:space-between;align-items:center"><h2>Generaciones por mes</h2>
          <button class="btn sm ghost" id="vt">${R.tabla ? 'Ver gráfico' : 'Ver como tabla'}</button></div>
        <div class="leyenda"><span><i style="background:var(--morado)"></i>Jumbo</span><span><i style="background:var(--naranja)"></i>Metro</span></div>
        ${R.tabla ? `<table class="t"><tr><th>Mes</th><th>Jumbo</th><th>Metro</th><th>Dinámicas</th></tr>${d.por_mes.map(m => `<tr><td>${etqMes(m.mes)}</td><td>${m.jumbo}</td><td>${m.metro}</td><td>${m.dinamicas}</td></tr>`).join('')}</table>`
        : `<div class="barras">${d.por_mes.map(m => { const tt = m.jumbo + m.metro, h = 150 * tt / maxMes;
          return `<div class="col" data-tip="${etqMes(m.mes)}: ${m.jumbo} Jumbo · ${m.metro} Metro · ${m.dinamicas} dinámicas"><span class="v">${tt}</span>
            <div class="pila" style="height:${h}px">${m.metro ? `<i style="flex:${m.metro};background:var(--naranja)"></i>` : ''}${m.jumbo ? `<i style="flex:${m.jumbo};background:var(--morado)"></i>` : ''}</div><span class="x">${etqMes(m.mes)}</span></div>`; }).join('') || '<p class="muted sm">Sin datos.</p>'}</div>`}</div>
      <div class="panel"><h2>Cómo se resolvieron las dinámicas</h2>
        <div class="apilada">${segs.map(([kk, , c, cl]) => e[kk] ? `<i class="${cl}" style="flex:${e[kk]};${c ? 'background:' + c : ''}" data-tip="${e[kk]} dinámicas"></i>` : '').join('') || '<i style="flex:1;background:var(--g150)"></i>'}</div>
        <div style="margin-top:14px">${segs.map(([kk, t, c, cl]) => `<div class="fila-ok"><span style="display:flex;gap:10px;align-items:center"><i class="${cl}" style="width:12px;height:12px;display:inline-block;border:1px solid var(--g150);border-radius:4px;${c ? 'background:' + c : ''}"></i>${t}</span><span><b>${e[kk]}</b> <span class="muted xs">· ${pct(e[kk])}%</span></span></div>`).join('')}</div></div>
    </div>
    <div class="dos" style="margin-top:6px;align-items:start">
      <div class="panel"><h2>Por cadena</h2><table class="t" style="margin-top:10px"><tr><th>Cadena</th><th>Generaciones</th><th>Dinámicas</th><th>Reconocidas solas</th></tr>${seg('Jumbo', d.por_cadena.jumbo)}${seg('Metro', d.por_cadena.metro)}</table></div>
      ${d.por_usuario.length ? `<div class="panel"><h2>Por usuario</h2><table class="t" style="margin-top:10px"><tr><th>Usuario</th><th>Generaciones</th><th>Dinámicas</th><th>Descargas</th></tr>${d.por_usuario.map(x => `<tr><td><b>${esc(x.usuario)}</b></td><td>${x.generaciones}</td><td>${x.dinamicas}</td><td>${x.descargas}</td></tr>`).join('')}</table></div>` : '<div></div>'}
    </div>
    <div id="tip" class="tip hide"></div>`, 'reportes');
  document.querySelectorAll('[data-r]').forEach(b => b.onclick = () => { R.rango = b.dataset.r; vistaReportes(); });
  document.querySelectorAll('[data-c]').forEach(b => b.onclick = () => { R.cadena = b.dataset.c; vistaReportes(); });
  $('vt').onclick = () => { R.tabla = !R.tabla; vistaReportes(); };
  const tip = $('tip');
  document.querySelectorAll('[data-tip]').forEach(n => {
    n.onmousemove = ev => { tip.textContent = n.dataset.tip; tip.classList.remove('hide'); tip.style.left = ev.clientX + 14 + 'px'; tip.style.top = ev.clientY + 14 + 'px'; };
    n.onmouseleave = () => tip.classList.add('hide');
  });
}

// ----------------------------------------------------------------- usuarios
async function vistaUsuarios() {
  const us = await api('/usuarios');
  shell(`${tit('Administración', '<b>Usuarios</b>', 'usuarios')}
    <div class="dos" style="margin-top:26px"><div class="panel"><h2>Crear usuario</h2>
      <p class="sm muted" style="margin-bottom:14px"><b>Tarjeta</b> genera matrices. <b>Catalogos</b> sube y edita matrices. <b>Administrador</b> crea usuarios y configura todo.</p>
      <div class="field"><label>Usuario</label><input type="text" id="nu"></div><div class="field"><label>Nombre</label><input type="text" id="nn"></div>
      <div class="field"><label>Rol</label><select id="nr"><option value="tarjeta">Tarjeta</option><option value="catalogos">Catalogos</option><option value="admin">Administrador</option></select></div>
      <div class="field"><label>Contraseña temporal</label><input type="password" id="nc" autocomplete="new-password"></div>
      <div class="err" id="ne"></div><button class="btn p" id="crear">Crear usuario</button></div>
    <div><table class="t"><tr><th>Usuario</th><th>Rol</th><th>Último ingreso</th><th></th></tr>
      ${us.map(u => `<tr><td><b>${esc(u.usuario)}</b>${u.activo ? '' : ' <span class="tag gris">inactivo</span>'}<br><span class="xs muted">${esc(u.nombre)}</span></td><td>${esc(ROL[u.rol])}</td><td class="xs">${fecha(u.ultimo_ingreso, true) || '—'}</td>
        <td style="white-space:nowrap"><button class="btn sm ghost" data-rs="${u.id}">Restablecer</button> <button class="btn sm ghost" data-ac="${u.id}" data-v="${u.activo ? 0 : 1}">${u.activo ? 'Desactivar' : 'Activar'}</button></td></tr>`).join('')}</table></div></div>`, 'usuarios');
  $('crear').onclick = async () => {
    try { await api('/usuarios', { method: 'POST', body: { usuario: $('nu').value, nombre: $('nn').value, rol: $('nr').value, clave: $('nc').value } }); toast('Usuario creado.'); vistaUsuarios(); }
    catch (x) { $('ne').textContent = x.message; }
  };
  document.querySelectorAll('[data-rs]').forEach(b => b.onclick = async () => {
    const c = prompt('Nueva contraseña temporal (mayúsculas, minúsculas y un número)'); if (!c) return;
    try { await api(`/usuarios/${b.dataset.rs}/restablecer`, { method: 'POST', body: { clave: c } }); toast('Restablecida. Se pedirá cambiarla al entrar.'); } catch (x) { toast(x.message, true); }
  });
  document.querySelectorAll('[data-ac]').forEach(b => b.onclick = async () => {
    try { await api(`/usuarios/${b.dataset.ac}/activo`, { method: 'POST', body: { activo: b.dataset.v === '1' } }); vistaUsuarios(); } catch (x) { toast(x.message, true); }
  });
}

// ---------------------------------------------------------------- actividad
const ACC = { login: 'Inició sesión', login_fallido: 'Intento fallido de ingreso', cambio_clave: 'Cambió su contraseña', iniciar_generacion: 'Empezó una generación',
  subir_capturas: 'Subió capturas', subir_zip: 'Subió el .zip de PDF', elegir_matriz: 'Eligió una matriz', generar: 'Generó la matriz', verificar_dinamica: 'Verificó una dinámica',
  generar_excel: 'Armó el Excel', descargar: 'Descargó', biblioteca_subir: 'Subió una matriz a la biblioteca', biblioteca_editar: 'Editó una matriz', biblioteca_reemplazar: 'Reemplazó una matriz',
  biblioteca_quitar: 'Quitó una matriz', crear_usuario: 'Creó un usuario', restablecer_clave: 'Restableció una contraseña', activar_usuario: 'Activó un usuario', desactivar_usuario: 'Desactivó un usuario',
  configuracion: 'Cambió la configuración', retencion_manual: 'Borró archivos antiguos', retencion_automatica: 'Borrado automático de archivos', exportar_actividad: 'Exportó la actividad' };
const GRUPOS = [['', 'Todas'], ['login', 'Ingresos'], ['subir', 'Subidas'], ['generar', 'Generaciones'], ['descargar', 'Descargas'], ['biblioteca', 'Biblioteca'], ['verificar', 'Verificaciones'], ['configuracion', 'Configuración']];
async function vistaActividad() {
  const us = await api('/usuarios'); let fu = '', fa = '';
  const pintar = async () => {
    const q = `usuario=${encodeURIComponent(fu)}&accion=${encodeURIComponent(fa)}`;
    const a = await api('/auditoria?' + q);
    $('tabla').innerHTML = `<tr><th>Cuándo</th><th>Quién</th><th>Qué hizo</th><th>Detalle</th><th>IP</th></tr>` +
      a.map(r => `<tr><td class="xs" style="white-space:nowrap">${new Date(r.ts * 1000).toLocaleString('es-CO')}</td><td><b>${esc(r.usuario || '—')}</b></td><td>${esc(ACC[r.accion] || r.accion)}</td><td class="xs muted">${esc(r.detalle || r.objeto)}</td><td class="xs muted">${esc(r.ip || '')}</td></tr>`).join('');
    $('csv').href = `/api/auditoria.csv?${q}`;
  };
  shell(`${tit('Administración', '<b>Actividad</b> de la plataforma', 'pulso')}
    <p class="muted" style="margin:12px 0 20px;max-width:46em">Quién entró, quién subió qué, quién generó y quién descargó.</p>
    <div class="filtros"><div><label class="cap">Usuario</label><select id="fu"><option value="">Todos</option>${us.map(u => `<option value="${esc(u.usuario)}">${esc(u.usuario)}</option>`).join('')}</select></div>
      <div><label class="cap">Tipo</label><select id="fa">${GRUPOS.map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select></div>
      <a class="btn sm" id="csv" href="#">Exportar a CSV</a></div><table class="t" id="tabla"></table>`, 'actividad');
  $('fu').onchange = e => { fu = e.target.value; pintar(); }; $('fa').onchange = e => { fa = e.target.value; pintar(); };
  pintar();
}

// ------------------------------------------------------------ configuración
async function vistaConfig() {
  const d = await api('/configuracion'), sis = await api('/sistema');
  const A = d.ajustes; const cols = { jumbo: [...A.columnas_jumbo], metro: [...A.columnas_metro] };
  const N = (k, t, ayuda, paso = 1) => `<div><label>${t}</label><input type="text" class="num-in" data-k="${k}" value="${A[k]}"><small>${ayuda} (${d.limites[k][0]} a ${d.limites[k][1]})</small></div>`;
  const colPanel = ch => `<div><h2 class="s" style="text-transform:capitalize">${ch}</h2><div id="cl-${ch}"></div>
    <div style="display:flex;gap:8px;margin-top:10px"><select id="ad-${ch}" style="flex:1"></select><button class="btn sm" id="ag-${ch}">Agregar</button></div>
    <button class="btn sm ghost" id="rs-${ch}" style="margin-top:8px">Restablecer a lo definido</button></div>`;
  shell(`${tit('Administración', '<b>Configuración</b>', 'engranaje')}
    <div class="panel" style="margin-top:26px"><h2>Seguridad</h2><p class="sm muted">Sesión, bloqueo y contraseñas.</p>
      <div class="fila-inputs">${N('sesion_horas', 'Horas de sesión', 'Pasado este tiempo se vuelve a iniciar sesión')}${N('intentos_max', 'Intentos fallidos', 'Antes de bloquear la cuenta')}${N('bloqueo_min', 'Minutos de bloqueo', 'Cuánto dura')}${N('clave_min', 'Largo mínimo de contraseña', 'Caracteres')}</div>
      <button class="btn k" data-g="seg">Guardar seguridad</button></div>
    <div class="panel"><h2>Verificación</h2><p class="sm muted">Cuánta seguridad exige la plataforma para confirmar sola una dinámica. Más alto = te pregunta más veces.</p>
      <div class="fila-inputs">${N('umbral_seguro', 'Umbral de seguridad', 'Puntaje mínimo')}${N('margen_seguro', 'Ventaja sobre la segunda opción', 'Diferencia mínima')}</div>
      <button class="btn k" data-g="ver">Guardar verificación</button></div>
    <div class="panel"><h2>Texto de la dinámica</h2><p class="sm muted" style="margin-bottom:12px">La columna <b>descripcion_folleto</b> arma la dinámica completa, por ejemplo «40% Tarjeta Cencosud En pollo fresco y congelado». Aquí cambias cómo se nombra el medio de pago.</p>
      <div class="field" style="max-width:340px"><label>Nombre del medio de pago</label><input type="text" id="etq" value="${esc(A.etiqueta_medio)}" maxlength="40"></div>
      <button class="btn k" id="gtmc">Guardar texto</button></div>
    <div class="panel"><h2>Columnas del Excel</h2><p class="sm muted" style="margin-bottom:14px">Lo que recibe el equipo de Tarjeta en cada cadena. Ordena con las flechas.</p>
      <div class="cols">${colPanel('jumbo')}${colPanel('metro')}</div>
      <button class="btn k" id="gcols" style="margin-top:18px">Guardar columnas</button></div>
    <div class="panel"><h2>Retención de archivos</h2><p class="sm muted">Borra del disco las capturas, PDF y Excel de generaciones con más de cierto tiempo. 0 = no borrar nunca.</p>
      <div class="fila-inputs">${N('retencion_dias', 'Días a conservar', 'Después se borran')}</div>
      <button class="btn k" data-g="ret">Guardar retención</button> <button class="btn" id="purgar">Borrar ahora lo antiguo</button></div>
    <div class="panel"><h2>Sistema</h2><table class="t" style="margin-top:10px"><tr><th>Dato</th><th>Valor</th></tr>
      <tr><td>Usuarios · generaciones · capturas · matrices</td><td>${sis.conteos.usuario} · ${sis.conteos.campana} · ${sis.conteos.captura} · ${sis.conteos.biblioteca}</td></tr>
      <tr><td>Espacio usado: cargas · Excel · biblioteca</td><td>${sis.uploads_mb} MB · ${sis.exports_mb} MB · ${sis.biblioteca_mb} MB</td></tr>
      <tr><td>Disco libre</td><td>${sis.disco_libre_gb} GB</td></tr>
      <tr><td>Lectura de capturas (OCR local)</td><td>${sis.ocr ? 'Disponible' : '<b>No disponible</b>: el cruce usa solo el PDF y la matriz'}</td></tr>
      <tr><td>Sesión</td><td>Por token en la pestaña, sin cookies</td></tr></table></div>`, 'config');
  const pintarCols = ch => {
    $('cl-' + ch).innerHTML = cols[ch].map((c, i) => `<div class="colitem"><span>${esc(d.columnas_disponibles[c] || c)}</span>
      <button data-u="${ch}:${i}" ${i === 0 ? 'disabled' : ''}>▲</button><button data-d="${ch}:${i}" ${i === cols[ch].length - 1 ? 'disabled' : ''}>▼</button><button data-x="${ch}:${i}">✕</button></div>`).join('');
    const libres = Object.keys(d.columnas_disponibles).filter(c => !cols[ch].includes(c));
    $('ad-' + ch).innerHTML = libres.map(c => `<option value="${c}">${esc(d.columnas_disponibles[c])}</option>`).join('');
    document.querySelectorAll(`[data-u^="${ch}:"]`).forEach(b => b.onclick = () => { const i = +b.dataset.u.split(':')[1]; [cols[ch][i - 1], cols[ch][i]] = [cols[ch][i], cols[ch][i - 1]]; pintarCols(ch); });
    document.querySelectorAll(`[data-d^="${ch}:"]`).forEach(b => b.onclick = () => { const i = +b.dataset.d.split(':')[1]; [cols[ch][i + 1], cols[ch][i]] = [cols[ch][i], cols[ch][i + 1]]; pintarCols(ch); });
    document.querySelectorAll(`[data-x^="${ch}:"]`).forEach(b => b.onclick = () => { cols[ch].splice(+b.dataset.x.split(':')[1], 1); pintarCols(ch); });
  };
  ['jumbo', 'metro'].forEach(ch => {
    pintarCols(ch);
    $('ag-' + ch).onclick = () => { const v = $('ad-' + ch).value; if (v) { cols[ch].push(v); pintarCols(ch); } };
    $('rs-' + ch).onclick = () => { cols[ch] = [...d.defecto[ch]]; pintarCols(ch); };
  });
  const guardar = async cambios => { try { await api('/configuracion', { method: 'PUT', body: cambios }); toast('Guardado.'); } catch (x) { toast(x.message, true); } };
  document.querySelectorAll('[data-g]').forEach(b => b.onclick = () => {
    const grupo = { seg: ['sesion_horas', 'intentos_max', 'bloqueo_min', 'clave_min'], ver: ['umbral_seguro', 'margen_seguro'], ret: ['retencion_dias'] }[b.dataset.g];
    guardar(Object.fromEntries(grupo.map(k => [k, document.querySelector(`[data-k="${k}"]`).value.replace(',', '.')])));
  });
  $('gcols').onclick = () => guardar({ columnas_jumbo: cols.jumbo, columnas_metro: cols.metro });
  $('gtmc').onclick = () => guardar({ etiqueta_medio: $('etq').value });
  $('purgar').onclick = async () => {
    if (!confirm('Se borrarán del disco los archivos de las generaciones con más días que los indicados. ¿Continuar?')) return;
    try { const r = await api('/configuracion/purgar', { method: 'POST' }); toast(`Borradas ${r.generaciones} generaciones y ${r.excels} Excel.`); } catch (x) { toast(x.message, true); }
  };
}

// ------------------------------------------------------------------ rutas
async function route() {
  clearInterval(timer);
  const h = location.hash || '#/';
  try {
    if (!yo) { try { yo = await api('/yo'); } catch { yo = null; } }
    if (!yo) return vistaLogin();
    if (yo.debe_cambiar) return vistaCambiar();
    if (h.startsWith('#/login') || h.startsWith('#/cambiar')) return go(yo.rol === 'catalogos' ? '#/matrices' : '#/');
    const solo = (...roles) => roles.includes(yo.rol) || yo.rol === 'admin';
    if (h.startsWith('#/matrices')) return solo('catalogos') ? vistaMatrices() : go('#/');
    if (h.startsWith('#/reportes')) return solo('tarjeta') ? vistaReportes() : go('#/matrices');
    if (h.startsWith('#/historial')) return solo('tarjeta') ? vistaHistorial() : go('#/matrices');
    if (h.startsWith('#/usuarios')) return yo.rol === 'admin' ? vistaUsuarios() : go('#/');
    if (h.startsWith('#/actividad')) return yo.rol === 'admin' ? vistaActividad() : go('#/');
    if (h.startsWith('#/configuracion')) return yo.rol === 'admin' ? vistaConfig() : go('#/');
    const m = h.match(/^#\/generar\/(\d+)/);
    if (m) { if (!solo('tarjeta')) return go('#/matrices'); cambiando = false; qBib = ''; elegida = {}; return vistaGenerar(+m[1]); }
    if (!solo('tarjeta')) return go('#/matrices');
    return vistaInicio();
  } catch (x) { if (x.message !== 'Inicia sesión.') toast(x.message, true); }
}
addEventListener('hashchange', route);
route();
