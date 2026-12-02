// Plataforma Tarjeta Cencosud · interfaz. Sin dependencias ni paso de compilación.
const $app = document.getElementById('app');
const V = new URL(import.meta.url).search;   // ?v=<huella de los archivos>: cada despliegue cambia la dirección y nada queda viejo en la caché
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const MESES = ['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre'];
const I = { check: '<svg class="i" viewBox="0 0 24 24"><path d="M4 12l5 5 11-11"/></svg>' };
let yo = null, timer = null;
const ROL = { admin: 'Administración', usuario: 'Usuario', tarjeta: 'Tarjeta', catalogos: 'Catálogos' };

// ------------------------------------------------------------------ API
// Sesión sin cookies: el servidor entrega un token firmado, se guarda en la pestaña (sessionStorage) y viaja en Authorization.
const TOKEN = { get: () => { try { return sessionStorage.getItem('pp_token') || ''; } catch { return ''; } },
  set: t => { try { t ? sessionStorage.setItem('pp_token', t) : sessionStorage.removeItem('pp_token'); } catch {} } };
// Respuesta lenta (umbral de Doherty, 400 ms): si una petición tarda más, aparece una barra fina arriba para que se vea que algo ocurre.
// Antes de ese tiempo no se muestra nada, así no parpadea en lo que responde rápido.
const ESPERA = { n: 0, t: 0 };
const esperaInicia = () => { if (ESPERA.n++ === 0) ESPERA.t = setTimeout(() => { if (!document.getElementById('espera')) document.body.insertAdjacentHTML('beforeend', '<div id="espera" class="espera" role="progressbar" aria-label="Trabajando"><i></i></div>'); }, 400); };
const esperaTermina = () => { if (--ESPERA.n > 0) return; ESPERA.n = 0; clearTimeout(ESPERA.t); document.getElementById('espera')?.remove(); };
async function api(ruta, { method = 'GET', body, form } = {}) {
  const opt = { method, headers: { 'X-PP': '1' }, credentials: 'omit' };
  const tk = TOKEN.get(); if (tk) opt.headers.Authorization = 'Bearer ' + tk;
  if (form) opt.body = form;
  else if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  esperaInicia();
  try {
    const r = await fetch('/api' + ruta, opt);
    if (r.status === 401 && ruta !== '/login') { yo = null; TOKEN.set(''); go('#/login'); throw new Error('Inicia sesión.'); }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Algo salió mal.');
    return j;
  } finally { esperaTermina(); }
}
// Archivos protegidos (imágenes de capturas, Excel, CSV): un <img> o un enlace no pueden mandar Authorization,
// así que se piden con fetch y se muestran o descargan desde un blob. Las miniaturas piden en silencio (sin barra de espera).
const _blobs = new Map();
async function pedirBlob(ruta, silencio = false) {
  const tk = TOKEN.get();
  if (!silencio) esperaInicia();
  try {
    const r = await fetch(ruta, { headers: { 'X-PP': '1', ...(tk ? { Authorization: 'Bearer ' + tk } : {}) }, credentials: 'omit' });
    if (r.status === 401) { yo = null; TOKEN.set(''); go('#/login'); throw new Error('Inicia sesión.'); }
    if (!r.ok) throw new Error('No se pudo obtener el archivo.');
    const cd = r.headers.get('content-disposition') || '';
    const m = cd.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
    return { blob: await r.blob(), nombre: m ? decodeURIComponent(m[1]) : decodeURIComponent(ruta.split('?')[0].split('/').pop()) };
  } finally { if (!silencio) esperaTermina(); }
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
      if (!_blobs.has(ruta)) _blobs.set(ruta, pedirBlob(ruta, true).then(x => URL.createObjectURL(x.blob)));
      im.src = await _blobs.get(ruta);
    } catch { _blobs.delete(ruta); im.classList.add('rota'); im.alt = 'No se puede mostrar'; }
  });
}
new MutationObserver(() => cargarImagenes(document.body)).observe(document.body, { childList: true, subtree: true });
document.addEventListener('click', ev => {
  const a = ev.target.closest && ev.target.closest('a[href^="/api/"]');
  if (!a) return;
  ev.preventDefault();
  descargar(a.getAttribute('href')).catch(x => toast(x.message, true));
});
// El enlace .json de una cadena, para que Creativo lo conecte con Illustrator: los mismos datos del Excel, siempre al día.
const enlaceJsonHtml = (tid, cadena) => `<div class="enlace-json" data-enlace="${tid}" data-cadena="${esc(cadena)}"><span class="xs muted">Cargando el enlace…</span></div>`;
async function pintarEnlaces(raiz = document) {
  const renueva = !!yo && (yo.admin || (yo.clientes || []).some(c => c.slug === 'tarjeta' && c.modulos.some(m => m.id === 'generar')));
  for (const el of raiz.querySelectorAll('[data-enlace]')) {
    const tid = el.dataset.enlace, nom = el.dataset.cadena;
    const dibujar = e => {
      el.innerHTML = e.existe ? `<div class="cap" style="margin-bottom:6px">Enlace .json de ${esc(nom)} para Illustrator</div>
        <div class="enlace-fila"><input type="text" readonly value="${esc(location.origin + e.ruta)}" aria-label="Enlace .json de ${esc(nom)}">
          <button type="button" class="btn sm" data-copiar>Copiar</button>${renueva ? '<button type="button" class="btn sm ghost" data-renovar title="El enlace anterior deja de servir">Renovar</button>' : ''}</div>`
        : `<button type="button" class="btn sm" data-crear>Crear el enlace .json de ${esc(nom)}</button>`;
      const inp = el.querySelector('input');
      const c = el.querySelector('[data-copiar]');
      if (c) c.onclick = async () => {
        try { await navigator.clipboard.writeText(inp.value); } catch { inp.select(); document.execCommand('copy'); }
        toast('Enlace copiado. Pégalo en Illustrator.');
      };
      const cr = el.querySelector('[data-crear]');
      if (cr) cr.onclick = async () => { cr.disabled = true; try { dibujar(await api(`/trabajos/${tid}/enlace`, { method: 'POST' })); } catch (x) { toast(x.message, true); cr.disabled = false; } };
      const rn = el.querySelector('[data-renovar]');
      if (rn) rn.onclick = async () => {
        if (!confirm('El enlace anterior dejará de servir: quien lo tenga conectado en Illustrator tendrá que pegar el nuevo. ¿Renovarlo?')) return;
        try { dibujar(await api(`/trabajos/${tid}/enlace`, { method: 'POST', body: { renovar: true } })); toast('Enlace renovado.'); } catch (x) { toast(x.message, true); }
      };
    };
    try { dibujar(await api(`/trabajos/${tid}/enlace`)); } catch (x) { el.innerHTML = `<span class="xs muted">${esc(x.message)}</span>`; }
  }
}
function toast(msg, error = false) {
  const t = document.createElement('div'); t.className = 'toast' + (error ? ' err' : ''); t.textContent = msg;
  document.body.appendChild(t); setTimeout(() => t.remove(), 4200);
}
const go = h => { location.hash = h; };
const fecha = (ts, hora = false) => !ts ? '' : new Date(ts * 1000).toLocaleString('es-CO', hora
  ? { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' } : { day: '2-digit', month: 'short', year: 'numeric' });
const $ = id => document.getElementById(id);

// Título de sección: el mismo en todos los clientes.
const tit = (kick, h1) => `<div class="cab-sec"><div><div class="kick">${kick}</div><h1 class="t">${h1}</h1></div></div>`;


// Campo de contraseña con ojo para verla u ocultarla.
const OJO = '<svg viewBox="0 0 24 24"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/><path class="raya" d="M4 4l16 16"/></svg>';
const campoClave = (id, etiqueta, auto, name = '') => `<div class="field"><label for="${id}">${etiqueta}</label><div class="clave-caja"><input type="password" id="${id}" ${name ? `name="${name}"` : ''} autocomplete="${auto}"><button type="button" class="ojo" data-ojo="${id}" aria-label="Mostrar u ocultar la contraseña" title="Mostrar u ocultar">${OJO}</button></div></div>`;
function enlazarOjos(raiz = document) {
  raiz.querySelectorAll('[data-ojo]').forEach(b => b.onclick = () => { const i = $(b.dataset.ojo), ver = i.type === 'password'; i.type = ver ? 'text' : 'password'; b.classList.toggle('on', ver); i.focus(); });
}

// Lo que app.js le presta a los módulos que se cargan aparte (plan.js): así no dependen del orden de carga ni repiten código.
// Esqueleto para una zona que se llena después de dibujar la pantalla: aparece recién a los 400 ms (lo retrasa el CSS), así no parpadea.
const ESQ_LINEA = '<div class="esq-linea" role="status" aria-label="Cargando"><i class="esq-c"></i><i class="esq-c"></i><i class="esq-c"></i></div>';
const ctxModulo = () => ({ api, toast, esc, shell, tit, vacio: estadoVacio, esqLinea: ESQ_LINEA, $, go, fecha, I, MESES, acc: ACC, yo: () => yo, cliente: () => clienteActual(), elegirCliente, pedirBlob, campoClave, enlazarOjos, enlaceJsonHtml, pintarEnlaces, poll: (fn, ms) => { clearInterval(timer); timer = setInterval(fn, ms); }, parar: () => clearInterval(timer) });

// ----------------------------------------------------------------- tema y cliente
let clienteSlug = '';
// Además de cada cliente hay un perfil aparte, «Administración», con lo que vale para toda la plataforma. Solo lo ve quien administra.
const ADMIN = '__admin';
const enAdmin = () => !!yo && yo.admin && clienteSlug === ADMIN;
const clienteActual = () => clienteSlug === ADMIN ? null : (yo.clientes || []).find(c => c.slug === clienteSlug) || (yo.clientes || [])[0] || null;
// Clientes que tienen ajustes propios (el detalle de cada apartado vive en config.js).
const CLIENTES_CON_AJUSTES = ['tarjeta', 'jumbo', 'metro', 'easy'];
function elegirCliente(slug) {
  clienteSlug = slug; try { sessionStorage.setItem('pp_cliente', slug); } catch {}
}
function aplicarTema(c) {
  const r = document.documentElement.style;
  r.setProperty('--primario', c ? c.primario : '#007AFF'); r.setProperty('--secundario', c ? c.secundario : '#5856D6');
  const m = document.querySelector('meta[name=theme-color]'); if (m) m.content = c ? c.primario : '#007AFF';
  document.title = (c ? c.nombre + ' · ' : '') + 'Plataforma Ogilvy';
}
const OGILVY = '/assets/ogilvy/logo-ogilvy-black.png', OGILVY_B = '/assets/ogilvy/logo-ogilvy-white.png';
// Cada módulo, a qué pantalla lleva y con qué marca queda resaltado en el menú.
const ACTIVO_DE = { generar: 'inicio', reportes: 'reportes', historial: 'historial', biblioteca: 'matrices', creativo: 'creativo' };
const MODULO_DE = { inicio: 'generar', reportes: 'reportes', historial: 'historial', matrices: 'biblioteca', creativo: 'creativo' };
// Pantallas que pertenecen al cliente Tarjeta Cencosud: al entrar a ellas, el cliente activo pasa a ser ese.
const CLIENTE_DE_VISTA = 'tarjeta';
const puedeGenerar = () => (yo.clientes || []).some(c => c.slug === CLIENTE_DE_VISTA && c.modulos.some(m => m.id === 'generar'));
const porcentaje = p => Math.round((p || 0) * 100) + ' %';   // el avance de una tarea larga, siempre con número además de la barra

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
  plan: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9 12h6M9 16h4"/>',
  plantillas: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M12 11v6M9 14.5l3 3 3-3"/>',
  dashboard: '<rect x="3" y="3" width="8" height="10" rx="2"/><rect x="13" y="3" width="8" height="6" rx="2"/><rect x="13" y="11" width="8" height="10" rx="2"/><rect x="3" y="15" width="8" height="6" rx="2"/>',
  clientes: '<path d="M4 21V8l8-5 8 5v13"/><path d="M9 21v-6h6v6M8 11h.01M12 11h.01M16 11h.01"/>',
  licencias: '<circle cx="8" cy="15" r="4.5"/><path d="M11.2 11.8L20 3M16 7l3 3M13.5 9.5l2.5 2.5"/>',
  // iconos de los estados vacíos
  vacio: '<path d="M3 13l3-8h12l3 8v6H3z"/><path d="M3 13h5l1 3h6l1-3h5"/>',
  buscar: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  subir: '<path d="M12 16V4M7.5 8.5L12 4l4.5 4.5"/><path d="M5 20h14"/>',
  candado: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>',
  respaldo: '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
};
const ico = k => `<svg class="ic" viewBox="0 0 24 24">${IC[k] || IC.inicio}</svg>`;

// Estado vacío que guía (reglas de UX, 50-Recursos/Reglas de UX para plataformas, checklist): icono, título, una frase y el botón con el siguiente paso.
// titulo y texto son HTML ya escapado por quien llama. accion: { texto, href } navega; { texto, clic: '#id' } lleva a ese elemento y lo pulsa
// (si es un campo de archivo, abre el selector); { texto, ir: '#id' } solo lleva allí y le da el foco; { texto, id } deja el botón con ese id para que la pantalla le ponga su acción.
// chico: para vacíos dentro de un panel o una tabla. accion puede ser una lista: la primera es el botón principal y las demás, secundarias (opciones a la vista).
const estadoVacio = ({ icono = 'vacio', titulo, texto = '', accion = null, chico = false, margen = '', etiqueta = '' }) => {
  const boton = (a, i) => { const c = i ? 'btn ghost' : 'btn p'; return a.href ? `<a class="${c}" href="${esc(a.href)}">${a.texto}</a>`
    : `<button type="button" class="${c}"${a.id ? ` id="${esc(a.id)}"` : ''}${a.clic ? ` data-vacio-clic="${esc(a.clic)}"` : ''}${a.ir ? ` data-vacio-ir="${esc(a.ir)}"` : ''}>${a.texto}</button>`; };
  const b = [].concat(accion || []).map(boton).join('');
  return `<div class="vacio vacio-guia${chico ? ' chico' : ''}"${margen ? ` style="margin-top:${margen}"` : ''}><div class="vacio-ic" aria-hidden="true">${ico(icono)}</div>
    ${etiqueta ? `<span class="tag rev">${etiqueta}</span>` : ''}<h2>${titulo}</h2>${texto ? `<p>${texto}</p>` : ''}${b ? `<div class="vacio-acc">${b}</div>` : ''}</div>`;
};
document.addEventListener('click', ev => {
  const b = ev.target.closest && ev.target.closest('[data-vacio-clic],[data-vacio-ir]');
  if (!b) return;
  const a = document.querySelector(b.dataset.vacioClic || b.dataset.vacioIr);
  if (!a) return;
  a.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  if (b.dataset.vacioClic) a.click(); else a.focus({ preventScroll: true });
});
const logoCliente = c => c && c.logo ? `<img src="${esc(c.logo)}" alt="${esc(c.nombre)}">` : `<span class="sin-logo">${esc(c ? c.nombre : 'Ogilvy')}</span>`;
function shell(contenido, activo = '') {
  const cli = clienteActual(), admin = enAdmin(), muchos = (yo.clientes || []).length > 1 || yo.admin;
  aplicarTema(cli);
  if (admin) document.title = 'Administración · Plataforma Ogilvy';
  const ini = ((yo.nombre || '?').match(/\p{L}+/gu) || ['?']).slice(0, 2).map(w => w[0]).join('').toUpperCase();
  const it = (h, t, k, extra = '', icono = k) => `<a class="it ${activo === k ? 'on' : ''}" href="${h}">${ico(icono)}<span>${t}</span>${extra}</a>`;
  // módulos del cliente, agrupados
  let nav = '';
  if (admin) {
    nav += `<div class="grupo">Administración</div>${it('#/', 'Dashboard', 'dashboard')}${it('#/usuarios', 'Usuarios', 'usuarios')}${it('#/clientes', 'Clientes', 'clientes')}${it('#/licencias', 'Licencias', 'licencias')}${it('#/actividad', 'Actividad', 'actividad')}`
      + `<div class="grupo">Ajustes</div>${it('#/configuracion', 'Configuración general', 'config')}`;
  } else if (cli) {
    nav += `<div class="grupo">${esc(cli.nombre)}</div>${it('#/', 'Inicio', 'inicio')}`;
    const grupos = {};
    cli.modulos.forEach(m => (grupos[m.grupo] = grupos[m.grupo] || []).push(m));
    Object.entries(grupos).forEach(([g, ms]) => {
      nav += `<div class="grupo">${esc(g)}</div>`;
      ms.forEach(m => {
        if (m.id === 'generar') {
          nav += `<button class="it" data-campana>${ico('mas')}<span>Nueva campaña</span></button>${it('#/ppt', 'PPT de ofertas', 'ppt', '', 'plan')}`;
        } else nav += it(m.vista, esc(m.nombre), ACTIVO_DE[m.id] || ('m-' + m.id), m.listo ? '' : '<span class="dev">En proceso</span>', m.icono);
      });
    });
    // los ajustes propios del cliente van dentro de su espacio, solo para quien administra
    if (yo.admin && CLIENTES_CON_AJUSTES.includes(cli.slug)) nav += `<div class="grupo">Ajustes</div>${it('#/ajustes/' + cli.slug, 'Configuración', 'ajustes-' + cli.slug, '', 'config')}`;
  }
  $app.innerHTML = `
  <div class="app">
    <aside class="side">
      <div class="marca">
        ${muchos ? `<button class="logo-cli" id="cambiaCli" aria-haspopup="true">${admin ? '<span class="sin-logo">Administración</span>' : logoCliente(cli)}<span class="cambia">⌄</span></button>` : `<div class="logo-cli">${logoCliente(cli)}</div>`}
        <div class="menu-clientes hide" id="menuCli">${(yo.clientes || []).map(c => `<button data-cli="${esc(c.slug)}"><i style="background:${esc(c.primario)}"></i>${c.logo ? `<img src="${esc(c.logo)}" alt="">` : ''}<span>${esc(c.nombre)}</span></button>`).join('')}${yo.admin ? `<button data-cli="${ADMIN}" class="${admin ? 'admin-on' : ''}"><i style="background:#1C1C1E"></i><span>Administración</span></button>` : ''}</div>
      </div>
      <nav>${nav || '<div class="grupo">Sin módulos</div>'}</nav>
      <div class="yo"><div class="ava">${esc(ini)}</div><button class="quien" id="miCuenta" title="Mi cuenta"><b>${esc(yo.nombre)}</b><span>${esc(yo.cargo || ROL[yo.rol] || 'Usuario')}</span></button><button class="salir" id="salir">Salir</button></div>
      <div class="ogilvy"><span>Plataforma</span><img src="${OGILVY}" alt="Ogilvy"></div>
    </aside>
    <div class="content"><main>${contenido}</main></div>
  </div>`;
  $('salir').onclick = async () => { await api('/logout', { method: 'POST' }).catch(() => {}); TOKEN.set(''); yo = null; aplicarTema(null); go('#/login'); };
  $('miCuenta').onclick = abrirCuenta;
  const cc = $('cambiaCli');
  if (cc) {
    cc.onclick = e => { e.stopPropagation(); $('menuCli').classList.toggle('hide'); };
    document.addEventListener('click', () => { const m = $('menuCli'); if (m) m.classList.add('hide'); }, { once: true });
    document.querySelectorAll('[data-cli]').forEach(b => b.onclick = () => { elegirCliente(b.dataset.cli); go('#/'); route(); });
  }
  document.querySelectorAll('[data-campana]').forEach(b => b.onclick = nuevaCampana);
}


// Mi cuenta: mis datos y cambiar mi contraseña.
function abrirCuenta() {
  document.getElementById('dlgCuenta')?.remove();
  const d = document.createElement('dialog'); d.id = 'dlgCuenta';
  d.innerHTML = `<h3>Mi cuenta</h3>
    <div class="persona"><b>${esc(yo.nombre)}</b><div class="xs muted">@${esc(yo.usuario)}${yo.cargo ? ' · ' + esc(yo.cargo) : ''}${yo.correo ? ' · ' + esc(yo.correo) : ''}</div>
    <div class="xs muted" style="margin-top:4px">${yo.admin ? 'Administración' : (yo.clientes || []).map(c => esc(c.nombre)).join(', ') || 'Sin clientes'}</div></div>
    <h3 style="font-size:15px;margin:18px 0 8px">Cambiar mi contraseña</h3>
    ${campoClave('ca', 'Contraseña actual', 'current-password')}${campoClave('cn', 'Nueva contraseña', 'new-password')}${campoClave('cr', 'Repite la nueva', 'new-password')}
    <div class="err" id="cerr"></div><div class="botones"><button class="btn ghost" id="cno">Cerrar</button><button class="btn p" id="csi">Guardar contraseña</button></div>`;
  document.body.appendChild(d); enlazarOjos(d);
  $('cno').onclick = () => d.close(); d.addEventListener('close', () => d.remove());
  $('csi').onclick = async () => {
    $('cerr').textContent = '';
    if ($('cn').value !== $('cr').value) { $('cerr').textContent = 'Las contraseñas nuevas no coinciden.'; return; }
    try { const r = await api('/cambiar-clave', { method: 'POST', body: { actual: $('ca').value, nueva: $('cn').value } }); if (r.token) TOKEN.set(r.token); d.close(); toast('Contraseña actualizada.'); }
    catch (x) { $('cerr').textContent = x.message; }
  };
  d.showModal();
}

// ----------------------------------------------------------------- ingreso
// Pantalla dividida: a la izquierda el formulario (campos de pastilla y botón negro); a la derecha un panel con una chica que escribe
// (animación hecha en Firefly, sin fondo, en assets/login/), tarjetas y retratos que flotan y un carrusel de tres frases.
// «Solicitar acceso» cambia solo el lado del formulario. El panel es decorativo: nada de lo que hay en él hace falta para entrar.
const LG = '/assets/login/';
const LG_CHICA = { src: LG + 'escribiendo.mp4', w: 560, h: 762 };
// Video con transparencia: un MP4 normal (H.264) con el color arriba y el alfa en grises abajo; un canvas WebGL los junta en cada cuadro.
// Así corre igual en Chrome, Safari y Firefox, sin depender de WebM ni de HEVC con alfa. Si no hay WebGL se queda el cuadro fijo (el póster).
class VideoAlfa {
  constructor(canvas, { src, w, h }) {
    this.canvas = canvas; canvas.width = w; canvas.height = h;
    const gl = this.gl = canvas.getContext('webgl', { premultipliedAlpha: true, alpha: true, antialias: false });
    if (!gl) return;
    const v = this.video = document.createElement('video');
    Object.assign(v, { muted: true, defaultMuted: true, playsInline: true, loop: true, preload: 'auto', src });
    v.setAttribute('playsinline', ''); v.setAttribute('muted', ''); v.style.cssText = 'position:absolute;width:1px;height:1px;opacity:0;pointer-events:none;left:-9999px';
    document.body.appendChild(v);
    const sh = (tipo, fuente) => { const s = gl.createShader(tipo); gl.shaderSource(s, fuente); gl.compileShader(s); return s; };
    const pr = this.prog = gl.createProgram();
    gl.attachShader(pr, sh(gl.VERTEX_SHADER, 'attribute vec2 p; varying vec2 uv; void main(){ uv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5); gl_Position = vec4(p, 0.0, 1.0); }'));
    gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, `precision mediump float; uniform sampler2D t; uniform float h; varying vec2 uv;
      void main(){ float e = 0.5 / h; float vc = clamp(uv.y * 0.5, e, 0.5 - e); float va = clamp(0.5 + uv.y * 0.5, 0.5 + e, 1.0 - e);
        vec3 c = texture2D(t, vec2(uv.x, vc)).rgb; float a = texture2D(t, vec2(uv.x, va)).r; gl_FragColor = vec4(c * a, a); }`));
    gl.linkProgram(pr); gl.useProgram(pr);
    this.buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, this.buf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.tex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, this.tex);
    for (const [k, val] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, val);
    gl.uniform1f(gl.getUniformLocation(pr, 'h'), h * 2); gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0);
    this.vivo = true; this.listo = false; this.enMarcha = false;
    v.addEventListener('loadeddata', () => this.pintar());
  }
  pintar() {
    if (!this.vivo || this.video.readyState < 2) return;
    if (!this.canvas.isConnected) return this.destruir();          // la vista ya se cambió: se sueltan el video y el contexto
    const gl = this.gl; gl.bindTexture(gl.TEXTURE_2D, this.tex);
    try { gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, this.video); } catch { this.destruir(); return; }
    gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (!this.listo) { this.listo = true; this.alListo && this.alListo(); }
  }
  _bucle = () => {
    if (!this.vivo || !this.enMarcha) return;
    this.pintar();
    if (this.vivo) this.video.requestVideoFrameCallback ? this.video.requestVideoFrameCallback(this._bucle) : requestAnimationFrame(this._bucle);
  };
  jugar() {
    if (!this.vivo || this.enMarcha) return;
    this.enMarcha = true; const p = this.video.play(); this._bucle();
    if (p && p.catch) p.catch(() => { this.enMarcha = false; });   // p. ej. ahorro de batería en el iPhone: se queda el póster
  }
  pausar() { this.enMarcha = false; if (this.video) this.video.pause(); }
  destruir() {
    if (!this.vivo) return; this.vivo = false; this.enMarcha = false; this.video.pause(); this.video.removeAttribute('src'); this.video.load(); this.video.remove();
    const gl = this.gl; gl.deleteTexture(this.tex); gl.deleteBuffer(this.buf); gl.deleteProgram(this.prog); gl.getExtension('WEBGL_lose_context')?.loseContext();
  }
}
const CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
const LG_SLIDES = [
  { k: 'plan', av: '12', frase: 'Del Excel del cliente al <b>plan listo para revisar</b>.',
    tarjeta: `<b>Plan de medios</b><span>Armando las piezas</span><i class="lg-anillo" aria-hidden="true"><svg viewBox="0 0 44 44"><circle class="pista" cx="22" cy="22" r="18"/><circle class="prog" cx="22" cy="22" r="18" pathLength="100"/></svg><em>0%</em></i>` },
  { k: 'plantillas', av: '32', frase: 'Baja la <b>plantilla</b> correcta y sube el Excel tal cual.',
    tarjeta: `<b>Plantillas</b><ul>${['Electro', 'Food', 'Calendario del mes'].map(t => `<li>${t}${CHECK}</li>`).join('')}</ul>` },
  { k: 'bitacora', av: '41', frase: 'Aprende de lo que apruebas y <b>olvida lo que quitas</b>.',
    tarjeta: `<b>Bitácora de aprendizaje</b><div class="lg-tonos"><span>Familiar y cálido</span><span>Directo, de oferta</span><span class="quita">Serio e informativo</span></div>` },
];
const panelIngreso = () => `
  <aside class="lg-der" aria-label="Lo que hace la plataforma">
    <img class="lg-marca-m" src="${OGILVY}" alt="Ogilvy" height="24">
    <div class="lg-lienzo"><div class="lg-escena" data-k="plan" data-av="12">
      <span class="lg-disco" aria-hidden="true"></span>
      <div class="lg-chica"><img class="lg-poster" src="${LG}escribiendo-poster.webp" alt="" width="${LG_CHICA.w}" height="${LG_CHICA.h}" fetchpriority="high"><canvas class="lg-video" aria-hidden="true"></canvas>
        <span class="lg-teclea" aria-hidden="true"><i></i><i></i><i></i></span></div>
      ${[1, 2, 3, 4].map(n => `<img class="lg-av a${n}" src="${LG}av-${n}.webp" alt="" width="96" height="96">`).join('')}
      ${LG_SLIDES.map((s, i) => `<div class="lg-tarjeta${i ? '' : ' on'}" data-k="${s.k}" aria-hidden="${i ? 'true' : 'false'}">${s.tarjeta}</div>`).join('')}
    </div></div>
    <div class="lg-pie">
      <div class="lg-frases">${LG_SLIDES.map((s, i) => `<p${i ? '' : ' class="on"'}>${s.frase}</p>`).join('')}</div>
      <div class="lg-puntos" role="group" aria-label="Elegir frase">${LG_SLIDES.map((s, i) => `<button type="button"${i ? '' : ' class="on" aria-current="true"'} aria-label="Frase ${i + 1} de ${LG_SLIDES.length}"></button>`).join('')}</div>
    </div>
  </aside>`;
// Carrusel: cambia cada 6,5 s, se detiene con el mouse o el teclado encima y con la pestaña oculta, y no corre si la persona pidió menos movimiento.
function montarPanel() {
  const raiz = document.querySelector('.lg-der'); if (!raiz) return;
  const escena = raiz.querySelector('.lg-escena'), tj = [...raiz.querySelectorAll('.lg-tarjeta')], fr = [...raiz.querySelectorAll('.lg-frases p')], pt = [...raiz.querySelectorAll('.lg-puntos button')];
  const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches, pct = raiz.querySelector('.lg-anillo em');
  let i = 0, reloj = 0, cuenta = 0;
  const contar = () => {
    cancelAnimationFrame(cuenta); if (!pct) return;
    if (quieto) { pct.textContent = '100%'; raiz.querySelector('.lg-anillo .prog').style.strokeDashoffset = 0; return; }
    const t0 = performance.now() + 500, paso = t => { const p = Math.min(1, Math.max(0, (t - t0) / 2600)); pct.textContent = Math.round(100 * (1 - Math.pow(1 - p, 3))) + '%'; if (p < 1) cuenta = requestAnimationFrame(paso); };
    pct.textContent = '0%'; cuenta = requestAnimationFrame(paso);
  };
  const ir = n => {
    i = (n + LG_SLIDES.length) % LG_SLIDES.length; escena.dataset.k = LG_SLIDES[i].k; escena.dataset.av = LG_SLIDES[i].av;
    tj.forEach((el, k) => { el.classList.toggle('on', k === i); el.setAttribute('aria-hidden', k === i ? 'false' : 'true'); });
    fr.forEach((el, k) => el.classList.toggle('on', k === i));
    pt.forEach((el, k) => { el.classList.toggle('on', k === i); k === i ? el.setAttribute('aria-current', 'true') : el.removeAttribute('aria-current'); });
    if (LG_SLIDES[i].k === 'plan') contar();
  };
  const parar = () => { clearInterval(reloj); reloj = 0; raiz.classList.add('pausa'); };
  const seguir = () => { if (quieto || reloj) return; raiz.classList.remove('pausa'); reloj = setInterval(() => { if (!raiz.isConnected) { parar(); cancelAnimationFrame(cuenta); return; } if (!document.hidden) ir(i + 1); }, 6500); };
  pt.forEach((b, k) => b.onclick = () => { ir(k); parar(); seguir(); });
  raiz.addEventListener('mouseenter', parar); raiz.addEventListener('mouseleave', seguir);
  raiz.addEventListener('focusin', parar); raiz.addEventListener('focusout', seguir);
  if (quieto) raiz.classList.add('quieto');
  else {
    const chica = raiz.querySelector('.lg-chica'), v = new VideoAlfa(chica.querySelector('.lg-video'), LG_CHICA);
    if (v.vivo) {
      v.alListo = () => { chica.classList.add('viva'); setTimeout(() => chica.classList.add('sin-poster'), 500); };
      v.jugar(); document.addEventListener('visibilitychange', () => { if (!v.vivo) return; document.hidden ? v.pausar() : v.jugar(); });
    }
  }
  contar(); seguir();
}
// Campo de pastilla: la etiqueta existe (para lectores de pantalla) pero se ve como texto de ayuda dentro del campo.
const pild = (id, etiqueta, o = {}) => `<div class="lg-campo"><label class="lg-vo" for="${id}">${etiqueta}</label>
  <input id="${id}" type="${o.clave ? 'password' : o.tipo || 'text'}" placeholder="${esc(o.pista || etiqueta)}"${o.auto ? ` autocomplete="${o.auto}"` : ''}${o.name ? ` name="${o.name}"` : ''}${o.extra ? ' ' + o.extra : ''}>
  ${o.clave ? `<button type="button" class="lg-ojo" data-ojo="${id}" aria-label="Mostrar u ocultar la contraseña" title="Mostrar u ocultar">${OJO}</button>` : ''}</div>`;
const shellIngreso = izq => { const m = document.querySelector('meta[name=theme-color]'); if (m) m.content = '#FFFFFF'; return `<div class="lg"><main class="lg-izq">
  <header class="lg-marca"><img src="${OGILVY}" alt="Ogilvy" height="28"></header>
  <div class="lg-centro">${izq}</div>
  <footer class="lg-legal">Acceso solo para personas autorizadas por Ogilvy.</footer></main>${panelIngreso()}</div>`; };
const enGrande = () => matchMedia('(min-width: 861px)').matches;
function vistaLogin() {
  aplicarTema(null);
  $app.innerHTML = shellIngreso(`
    <section class="lg-vista" id="vEntrar" aria-labelledby="tEntrar">
      <h1 id="tEntrar">Hola de nuevo</h1>
      <p class="lg-lead">Entra a la Plataforma Ogilvy y sigue donde te quedaste.</p>
      <form id="f" autocomplete="on" novalidate>
        ${pild('u', 'Usuario', { auto: 'username', name: 'username', extra: 'autocapitalize="none" spellcheck="false"' })}
        ${pild('c', 'Contraseña', { clave: true, auto: 'current-password' })}
        <div class="lg-fila"><button type="button" class="lg-lnk" id="olvide" aria-expanded="false" aria-controls="olvideTxt">¿Olvidaste tu contraseña?</button></div>
        <p class="lg-nota" id="olvideTxt" hidden>Pídele un enlace nuevo a la administración. Con él creas una contraseña nueva.</p>
        <p class="lg-err" id="e" role="alert"></p>
        <button class="lg-boton" type="submit" id="b">Ingresar</button>
      </form>
      <div class="lg-o"><span>¿Primera vez por aquí?</span></div>
      <button class="lg-boton ghost" type="button" id="irPedir">Solicitar acceso</button>
    </section>
    <section class="lg-vista" id="vPedir" aria-labelledby="tPedir" hidden>
      <div id="sForm">
        <h1 id="tPedir">Solicita acceso</h1>
        <p class="lg-lead">Cuéntanos quién eres y qué necesitas. Una persona administradora te responde.</p>
        <form id="fs" autocomplete="off" novalidate>
          ${pild('sn', 'Nombre', { auto: 'name' })}
          ${pild('sc', 'Correo', { tipo: 'email', auto: 'email' })}
          ${pild('sk', 'Cliente o módulo', { pista: 'Cliente o módulo, por ejemplo Tarjeta Cencosud' })}
          <p class="lg-err" id="se" role="alert"></p>
          <button class="lg-boton" type="submit" id="sb">Enviar solicitud</button>
        </form>
      </div>
      <div class="lg-hecho" id="sOk" hidden><span class="lg-ok">${CHECK}</span><h1>Solicitud enviada</h1><p class="lg-lead">Te avisarán por correo cuando tu acceso esté listo.</p></div>
      <div class="lg-o"><span>¿Ya tienes cuenta?</span></div>
      <button class="lg-boton ghost" type="button" id="irEntrar">Volver a ingresar</button>
    </section>`);
  enlazarOjos(); montarPanel();
  const mostrar = cual => {
    if (cual === 'p' && !$('sOk').hidden) { $('sOk').hidden = true; $('sForm').hidden = false; $('sb').disabled = false; ['sn', 'sc', 'sk'].forEach(id => $(id).value = ''); }   // otra solicitud: el formulario vuelve limpio
    $('vEntrar').hidden = cual !== 'e'; $('vPedir').hidden = cual !== 'p'; if (enGrande()) setTimeout(() => $(cual === 'e' ? 'u' : 'sn').focus(), 60);
  };
  $('irPedir').onclick = () => mostrar('p'); $('irEntrar').onclick = () => mostrar('e');
  $('olvide').onclick = () => { const t = $('olvideTxt'), abre = t.hidden; t.hidden = !abre; $('olvide').setAttribute('aria-expanded', String(abre)); };
  if (enGrande()) $('u').focus();
  $('f').onsubmit = async ev => {
    ev.preventDefault(); const b = $('b'), e = $('e'); e.textContent = '';
    const falta = !$('u').value.trim() ? 'u' : !$('c').value ? 'c' : '';
    if (falta) { e.textContent = falta === 'u' ? 'Escribe tu usuario.' : 'Escribe tu contraseña.'; $(falta).focus(); return; }
    b.disabled = true; b.classList.add('carga'); b.setAttribute('aria-busy', 'true');
    try { yo = await api('/login', { method: 'POST', body: { usuario: $('u').value, clave: $('c').value } }); TOKEN.set(yo.token); delete yo.token; iniciarSesion(); go(yo.debe_cambiar ? '#/cambiar' : '#/'); route(); }
    catch (x) { e.textContent = x.message; b.disabled = false; b.classList.remove('carga'); b.removeAttribute('aria-busy'); $('c').value = ''; $('c').focus(); }
  };
  $('fs').onsubmit = async ev => {
    ev.preventDefault(); const b = $('sb'); $('se').textContent = '';
    if (!$('sn').value.trim() || !$('sc').value.trim()) { $('se').textContent = 'Escribe tu nombre y tu correo.'; $($('sn').value.trim() ? 'sc' : 'sn').focus(); return; }
    b.disabled = true; b.classList.add('carga');
    try { await api('/solicitud', { method: 'POST', body: { nombre: $('sn').value, correo: $('sc').value, cliente: $('sk').value } }); $('sForm').hidden = true; $('sOk').hidden = false; b.classList.remove('carga'); }
    catch (x) { $('se').textContent = x.message; b.disabled = false; b.classList.remove('carga'); }
  };
}
// Crear la contraseña con el enlace que te pasó la administración. No hace falta tener sesión: el enlace es la llave, y sirve una vez.
async function vistaInvitacion(token) {
  aplicarTema(null);
  let info;
  try { info = await api('/invitacion/ver', { method: 'POST', body: { token } }); }
  catch (x) {
    $app.innerHTML = shellIngreso(`<section class="lg-vista" aria-labelledby="tNo"><h1 id="tNo">Este enlace no sirve</h1><p class="lg-lead">${esc(x.message)}</p><button class="lg-boton" type="button" id="aIngreso">Ir al ingreso</button></section>`);
    montarPanel(); $('aIngreso').onclick = () => { location.hash = '#/'; route(); };
    return;
  }
  $app.innerHTML = shellIngreso(`
    <section class="lg-vista" aria-labelledby="tCrea">
      <h1 id="tCrea">Crea tu contraseña</h1>
      <p class="lg-lead">Hola ${esc(info.nombre)}. Tu usuario es <b>${esc(info.usuario)}</b>. De ${info.clave_min} caracteres o más, con mayúsculas, minúsculas y un número.</p>
      <form id="f" novalidate>
        ${pild('n', 'Tu contraseña', { clave: true, auto: 'new-password' })}
        ${pild('r', 'Repítela', { clave: true, auto: 'new-password' })}
        <p class="lg-err" id="e" role="alert"></p><button class="lg-boton" type="submit" id="b">Guardar y entrar</button>
      </form>
    </section>`);
  enlazarOjos(); montarPanel();
  if (enGrande()) $('n').focus();
  $('f').onsubmit = async ev => {
    ev.preventDefault(); $('e').textContent = '';
    if (!$('n').value) { $('e').textContent = 'Escribe la contraseña que vas a usar.'; $('n').focus(); return; }
    if ($('n').value !== $('r').value) { $('e').textContent = 'Las contraseñas no coinciden.'; return; }
    $('b').disabled = true; $('b').classList.add('carga');
    try { yo = await api('/invitacion/aceptar', { method: 'POST', body: { token, clave: $('n').value } }); TOKEN.set(yo.token); delete yo.token; iniciarSesion(); location.hash = '#/'; route(); }
    catch (x) { $('e').textContent = x.message; $('b').disabled = false; $('b').classList.remove('carga'); }
  };
}
function vistaCambiar() {
  aplicarTema(null);
  $app.innerHTML = shellIngreso(`
    <section class="lg-vista" aria-labelledby="tCambia">
      <h1 id="tCambia">Cambia tu contraseña</h1>
      <p class="lg-lead">Es tu primer ingreso o una persona administradora la restableció. Con mayúsculas, minúsculas y un número.</p>
      <form id="f" novalidate>
        ${pild('a', 'Contraseña actual', { clave: true, auto: 'current-password' })}
        ${pild('n', 'Nueva contraseña', { clave: true, auto: 'new-password' })}
        ${pild('r', 'Repítela', { clave: true, auto: 'new-password' })}
        <p class="lg-err" id="e" role="alert"></p><button class="lg-boton" type="submit" id="b">Guardar y continuar</button>
      </form>
    </section>`);
  enlazarOjos(); montarPanel();
  if (enGrande()) $('a').focus();
  $('f').onsubmit = async ev => {
    ev.preventDefault(); $('e').textContent = '';
    if (!$('a').value || !$('n').value) { $('e').textContent = 'Escribe tu contraseña actual y la nueva.'; $($('a').value ? 'n' : 'a').focus(); return; }
    if ($('n').value !== $('r').value) { $('e').textContent = 'Las contraseñas nuevas no coinciden.'; return; }
    $('b').disabled = true; $('b').classList.add('carga');
    try { const rc = await api('/cambiar-clave', { method: 'POST', body: { actual: $('a').value, nueva: $('n').value } }); if (rc.token) TOKEN.set(rc.token); yo.debe_cambiar = false; go('#/'); route(); }
    catch (x) { $('e').textContent = x.message; $('b').disabled = false; $('b').classList.remove('carga'); }
  };
}
// Al iniciar sesión se recuerda el último cliente usado, si la persona todavía lo tiene.
function iniciarSesion() {
  let g = ''; try { g = sessionStorage.getItem('pp_cliente') || ''; } catch {}
  const mios = (yo.clientes || []).map(c => c.slug);
  clienteSlug = mios.includes(g) || (yo.admin && g === ADMIN) ? g : (mios[0] || (yo.admin ? ADMIN : ''));
}

// ------------------------------------------------------------------ inicio
const ESTADO = { borrador: 'Sin generar', cruzando: 'Generando', revision: 'Por verificar', exportada: 'Descargable', error: 'Con error' };
const estadoCadena = t => !t ? '—' : t.estado === 'borrador' ? (t.capturas ? 'Sin generar' : 'Sin cargar') : (ESTADO[t.estado] || t.estado);
async function vistaInicio() {
  GRUPO = null;
  const gs = await api('/campanas');
  shell(`
    ${tit('Equipo de Cuentas', 'Hola, <em>' + esc((yo.nombre || '').split(/[ (]/)[0]) + '</em>')}
    <button class="cadena camp-nueva rise" id="nuevaCampana" type="button" aria-label="Empezar una campaña nueva">
      <div class="logos-dos"><img class="logo-cadena" src="/assets/tc/logo-jumbo.png" alt="Jumbo Cencosud"><img class="logo-cadena" src="/assets/tc/logo-metro.png" alt="Metro Cencosud"></div>
      <div class="go">Nueva campaña →</div></button>
    <ol class="pasos"><li>Sube capturas y PDF</li><li>Elige la matriz</li><li>Baja el Excel y la PPT</li></ol>
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin:46px 0 12px"><h2 class="s" style="margin:0">Últimas campañas</h2><a href="#/historial" class="sm" style="font-weight:700;color:var(--red-ink)">Ver todo el historial →</a></div>
    ${gs.length ? `<div class="t-scroll"><table class="t apila"><tr><th>Cuándo</th><th>Jumbo</th><th>Metro</th><th>Quién</th><th></th></tr>
      ${gs.slice(0, 6).map(g => `<tr><td class="xs"><b>${fecha(g.creada_en, true)}</b></td><td data-l="Jumbo">${esc(estadoCadena(g.jumbo))}</td><td data-l="Metro">${esc(estadoCadena(g.metro))}</td><td data-l="Quién">${esc(g.autor || '')}</td>
        <td class="der" style="white-space:nowrap"><a class="btn sm ghost" href="#/campana/${g.id}">Abrir</a></td></tr>`).join('')}</table></div>`
      : estadoVacio({ icono: 'plan', titulo: 'Todavía no hay campañas', texto: 'Aquí aparecen las campañas que armes, con el estado de Jumbo y de Metro.', accion: { texto: 'Nueva campaña', clic: '#nuevaCampana' }, chico: true })}`, 'inicio');
  $('nuevaCampana').onclick = nuevaCampana;
}
async function nuevaCampana() {
  try { const r = await api('/campanas', { method: 'POST' }); go('#/campana/' + r.id); } catch (x) { toast(x.message, true); }
}

// ------------------------------------------------------------- generación
let J = null, biblio = [], cambiando = false, qBib = '';
let GRUPO = null;      // la campaña (Jumbo y Metro juntas) que está abierta; null cuando se trabaja una generación suelta
const NOMC = { jumbo: 'Jumbo', metro: 'Metro' };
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

const cab = (sub, prop = 'subir') => tit(GRUPO ? `Campaña · ${esc(NOMC[J.cadena] || J.cadena)}` : `${esc(J.cadena)} · generación`, sub, prop);
function zona(id, titulo, ayuda, accept) {
  return `<label class="zona chica" id="${id}"><strong>${titulo}</strong><span class="sm muted">${ayuda}</span><input type="file" multiple${accept ? ` accept="${accept}"` : ''}></label>`;
}
function conectar(id, subir) {
  const z = $(id); if (!z) return; const inp = z.querySelector('input');
  inp.onchange = () => subir([...inp.files]);
  ['dragenter', 'dragover'].forEach(e => z.addEventListener(e, ev => { ev.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(e => z.addEventListener(e, ev => { ev.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', ev => subir([...ev.dataTransfer.files]));
}
async function subir(ruta, files) {
  if (await subirA(J.id, ruta, files)) { J = await api('/trabajos/' + J.id); pantallaPreparar(); }
}
// Sube capturas o el .zip a una generación y cuenta lo que llegó. Devuelve false si no hubo nada que repintar.
async function subirA(tid, ruta, files) {
  if (!files.length) return false;
  const fd = new FormData(); files.forEach(f => fd.append('archivos', f));
  toast('Subiendo ' + files.length + (files.length > 1 ? ' archivos…' : ' archivo…'));
  try {
    const r = await api(`/trabajos/${tid}/${ruta}`, { method: 'POST', form: fd });
    (r.errores || []).forEach(e => toast(`${e.archivo}: ${e.error}`, true));
    // Siempre se dice qué se recibió, también cuando fue nada: antes un .zip sin imágenes se perdía en silencio.
    const caps = (r.creadas || []).length, pdfs = (r.cargados || []).reduce((t, x) => t + (x.paginas || 0), 0);
    const aPdf = (r.redirigidos || []).filter(x => x.paso === 'pdf').reduce((t, x) => t + (x.paginas || 0), 0);
    const aCap = (r.redirigidos || []).filter(x => x.paso === 'capturas').reduce((t, x) => t + (x.capturas || 0), 0);
    const conv = (r.creadas || []).filter(x => x.convertida).length;
    if (caps) toast(`${caps} captura${caps > 1 ? 's' : ''} recibida${caps > 1 ? 's' : ''}${conv ? ` (${conv} convertida${conv > 1 ? 's' : ''} a imagen PNG)` : ''}.`);
    if (pdfs) toast(`${pdfs} página${pdfs > 1 ? 's' : ''} en PDF recibida${pdfs > 1 ? 's' : ''}.`);
    if (aPdf) toast(`Eso eran PDF: lo puse en el paso 2 (${aPdf} página${aPdf > 1 ? 's' : ''}).`);
    if (aCap) toast(`Eso eran imágenes: las puse en el paso 1 (${aCap}).`);
    if (!caps && !pdfs && !aPdf && !aCap && !(r.errores || []).length) toast('No encontré nada que guardar en lo que subiste.', true);
    return true;
  } catch (x) { toast(x.message, true); return false; }
}

// Por el nombre de los PDF (y su fecha) la plataforma sabe qué matriz corresponde; si no es la elegida, lo dice y deja cambiarla con un clic.
const bannerSugerida = t => t.sugerida && t.matriz_id !== t.sugerida.id
  ? `<div class="aviso" style="margin:0 0 12px"><b>Por tus PDF (${esc(t.sugerida.motivo)}) parece que la matriz es:</b><br>${esc(t.sugerida.nombre)}
      <div style="margin-top:8px"><button type="button" class="btn sm p" data-m="${t.sugerida.id}" data-c="${esc(t.cadena)}">Usar esta matriz</button></div></div>` : '';
function selectorMatriz(t = J, bib = biblio, q = qBib, pref = '') {
  const k = q.trim().toLowerCase();
  const lista = bib.filter(m => !k || (m.nombre + ' ' + (m.hoja || '') + ' ' + m.vigencias.join(' ')).toLowerCase().includes(k));
  if (!bib.length) {
    const veBiblioteca = (yo.clientes || []).some(c => c.slug === CLIENTE_DE_VISTA && c.modulos.some(m => m.id === 'biblioteca'));
    return estadoVacio({ icono: 'matrices', titulo: 'Todavía no hay matrices de esta cadena', texto: veBiblioteca ? 'Sube la matriz aprobada a la biblioteca y vuelve aquí.' : 'La biblioteca la llena el equipo de Catálogos. Pídeles que suban la matriz de esta cadena.',
      accion: veBiblioteca ? { texto: 'Ir a Matrices aprobadas', href: '#/matrices' } : null, chico: true });
  }
  const porAnio = {};
  lista.forEach(m => { ((porAnio[m.anio] ||= {})[m.mes] ||= []).push(m); });
  const anios = Object.keys(porAnio).sort((a, b) => b - a);
  return `${bannerSugerida(t)}<input type="search" id="${pref}qb" placeholder="Buscar matriz" value="${esc(q)}" style="margin-bottom:10px">
    <div class="acc">${anios.map((a, ia) => Object.keys(porAnio[a]).sort((x, y) => y - x).map((mes, im) => {
      const it = porAnio[a][mes];
      return `<details ${(ia === 0 && im === 0) || k ? 'open' : ''}><summary><span>${MESES[mes - 1]} ${a}</span><span class="muted xs">${it.length} ${it.length > 1 ? 'matrices' : 'matriz'}</span></summary>
        ${it.map(m => `<div class="item ${t.matriz_id === m.id ? 'sel' : ''}" data-m="${m.id}" data-c="${esc(t.cadena)}"><span class="radio"></span>
          <div><div class="nm">${esc(m.nombre)}</div><div class="meta">${m.filas} filas · vigencia ${esc(m.vigencias.slice(0, 2).join(' · ') || 'sin vigencia')}${m.libro ? ' · del libro «' + esc(m.libro) + '»' : ''}</div></div></div>`).join('')}</details>`;
    }).join('')).join('') || estadoVacio({ icono: 'buscar', titulo: 'No encontré matrices con eso', texto: 'Prueba con otra palabra: el nombre, el mes o la vigencia.', chico: true })}</div>`;
}

// Los tres pasos de una cadena (capturas, .zip y matriz). Los usan la generación de siempre y la campaña de Jumbo y Metro juntas.
function bloquesPrep(t, pref, bib, q, cambiandoMatriz) {
  const nCap = t.capturas.filter(c => !c.duplicada_de).length, dups = t.capturas.length - nCap;
  const okCap = nCap > 0, okZip = t.paginas_pdf > 0, okMat = !!t.matriz;
  const pickMatriz = !okMat || cambiandoMatriz;
  return `<div class="bloque rise"><div class="top"><span class="n">01</span><h2>Capturas</h2>${okCap ? `<span class="tag ok listo">${I.check}${nCap}</span>` : ''}</div>
      ${zona(pref + 'z-cap', 'Arrastra las capturas', 'imágenes o un .zip', '')}
      ${okCap ? `<div class="thumbs">${t.capturas.slice(0, 30).map(c => `<span class="${c.duplicada_de ? 'dup' : ''}"><img data-api-src="/api/trabajos/${t.id}/capturas/${c.id}/imagen" title="${esc(c.nombre)}" alt=""></span>`).join('')}</div>
        ${dups ? `<p class="xs" style="margin-top:8px;color:var(--red-ink)">${dups} duplicada${dups > 1 ? 's' : ''}: se cuentan una sola vez.</p>` : ''}` : ''}</div>
    <div class="bloque rise"><div class="top"><span class="n">02</span><h2>Páginas en PDF (.zip)</h2>${okZip ? `<span class="tag ok listo">${I.check}${t.paginas_pdf} páginas</span>` : ''}</div>
      ${zona(pref + 'z-zip', 'Arrastra el .zip de ' + esc(t.cadena === 'jumbo' ? 'Jumbo' : 'Metro'), 'el del correo', '')}</div>
    <div class="bloque rise"><div class="top"><span class="n">03</span><h2>Matriz</h2>${okMat ? `<span class="tag ok listo">${I.check}elegida</span>` : ''}</div>
      ${okMat && !pickMatriz ? `<div class="sel-matriz"><div><div class="cap">${MESES[t.matriz.mes - 1]} ${t.matriz.anio}</div><b>${esc(t.matriz.nombre)}</b></div>
        <button class="btn sm ghost" id="${pref}cambiar" style="margin-left:auto">Cambiar</button></div>${bannerSugerida(t)}` : selectorMatriz(t, bib, q, pref)}</div>`;
}

function pantallaPreparar() {
  const nCap = J.capturas.filter(c => !c.duplicada_de).length;
  const okCap = nCap > 0, okZip = J.paginas_pdf > 0, okMat = !!J.matriz;
  const falta = [!okCap && 'las capturas', !okZip && 'el .zip', !okMat && 'la matriz'].filter(Boolean);
  shell(`${cab('Genera tu <b>matriz</b>', 'subir')}
    <p class="muted" style="margin:10px 0 24px">Tres pasos y listo. La plataforma solo te pregunta lo que no sepa.</p>
    ${bloquesPrep(J, '', biblio, qBib, cambiando)}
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
      <p class="sm muted" id="pm"><span class="spin"></span>&nbsp; ${esc(J.mensaje || 'Iniciando…')} · ${porcentaje(J.progreso)}</p>
      <p class="xs muted" style="margin-top:22px">Todo se lee dentro de este equipo. Puedes dejar esta pantalla abierta.</p></div>`, 'inicio');
  clearInterval(timer);
  timer = setInterval(async () => {
    try {
      const e = await api(`/trabajos/${J.id}/estado`);
      if ($('pb')) $('pb').style.width = (e.progreso * 100) + '%';
      if ($('pm')) $('pm').innerHTML = `<span class="spin"></span>&nbsp; ${esc(e.mensaje)} · ${porcentaje(e.progreso)}`;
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
    $('res').innerHTML = f.map(r => `<div data-n="${esc(r.nomenclatura)}"><b class="num xs">${esc(r.nomenclatura)} · PÁG. ${esc(r.pagina)}</b><br>${esc(r.producto)}</div>`).join('') || '<div class="muted">Ninguna fila coincide. Prueba con otra palabra o con la nomenclatura.</div>';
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
  if (!/generar|campana/.test(location.hash) || !$('si') || ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
  if (e.key === 'Enter' && !$('si').disabled) { e.preventDefault(); $('si').click(); }
  if (e.key === 'ArrowRight') { qi = Math.min(cola.length - 1, qi + 1); pantallaVerificar(); }
});

// -------- listo y descarga
function pantallaListo() {
  if (GRUPO) return seguirCampana();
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
      <div class="botones" style="margin-top:6px"><button class="btn p" id="desc" ${ok ? '' : 'disabled'}>Descargar matriz</button><a class="btn" href="#/">Generar otra</a>${ok && ['jumbo', 'metro'].includes(J.cadena) ? `<a class="btn" href="#/ppt?g=${J.id}" title="Arma la PPT con los bocetos y los textos de estas dinámicas">Armar la PPT</a>` : ''}</div>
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

// ------------------------------------------------------------- campaña (Jumbo y Metro juntas)
// Una campaña junta dos generaciones de siempre (una por cadena) en un solo flujo: se cargan las dos, se generan a la vez, se verifica lo
// dudoso de cada una y al final salen un Excel por cadena y la primera PPT con las dos juntas, para el Equipo Creativo.
const CAD = ['jumbo', 'metro'];
let CP = { jumbo: null, metro: null, bib: { jumbo: [], metro: [] }, q: { jumbo: '', metro: '' }, cambiando: { jumbo: false, metro: false }, reabierta: { jumbo: false, metro: false } };
const hechaCad = c => !!CP[c] && !CP.reabierta[c] && ['revision', 'exportada'].includes(CP[c].estado);
const llenaCad = c => !!CP[c] && (CP[c].capturas.length > 0 || CP[c].paginas_pdf > 0 || !!CP[c].matriz);
const completaCad = c => !!CP[c] && CP[c].capturas.some(x => !x.duplicada_de) && CP[c].paginas_pdf > 0 && !!CP[c].matriz;
async function cargarCampana() {
  for (const c of CAD) CP[c] = GRUPO[c + '_id'] ? await api('/trabajos/' + GRUPO[c + '_id']) : null;
}
async function vistaCampana(gid) {
  clearInterval(timer);
  GRUPO = await api('/campanas/' + gid);
  CP.cambiando = { jumbo: false, metro: false }; CP.reabierta = { jumbo: false, metro: false };
  await cargarCampana();
  if (CAD.some(c => CP[c] && CP[c].estado === 'cruzando')) return progresoCampana();
  const sinGenerar = CAD.filter(c => CP[c] && CP[c].estado === 'borrador' && llenaCad(c));
  if (sinGenerar.length || !CAD.some(hechaCad)) {
    for (const c of CAD) if (CP[c] && CP[c].estado === 'borrador') CP.bib[c] = await api('/biblioteca?cadena=' + c);
    return prepararCampana();
  }
  return seguirCampana();
}
async function refrescarCadena(c) { CP[c] = await api('/trabajos/' + GRUPO[c + '_id']); }

function columnaCad(c) {
  const t = CP[c], logo = `/assets/tc/logo-${c}.png`;
  const cab = `<div class="cad-cab"><img class="logo-cadena" src="${logo}" alt="${NOMC[c]} Cencosud"><h2>${NOMC[c]}</h2></div>`;
  if (!t) return `<section class="cad-col">${cab}<p class="sm muted">Esta cadena ya no está disponible en esta campaña.</p></section>`;
  if (hechaCad(c)) {
    const n = t.capturas.filter(x => !x.duplicada_de).length;
    return `<section class="cad-col">${cab}<div class="bloque"><div class="top"><span class="tag ok listo">${I.check}Ya generada</span></div><p class="sm muted" style="margin-top:8px">${n} captura${n === 1 ? '' : 's'} leída${n === 1 ? '' : 's'}. Sigue más abajo, en el cierre de la campaña.</p></div></section>`;
  }
  const ok = completaCad(c), vacia = !llenaCad(c);
  return `<section class="cad-col" data-cad="${c}">${cab}
    <p class="xs muted" style="margin:-4px 0 12px">${vacia ? 'Puedes dejarla vacía.' : ok ? 'Lista para generar.' : 'Faltan pasos.'}</p>
    ${bloquesPrep(t, c + '-', CP.bib[c], CP.q[c], CP.cambiando[c])}</section>`;
}
function prepararCampana() {
  const llenas = CAD.filter(llenaCad).filter(c => !hechaCad(c));
  const parciales = llenas.filter(c => !completaCad(c));
  const listas = llenas.filter(completaCad);
  const falta = c => [!CP[c].capturas.some(x => !x.duplicada_de) && 'las capturas', !(CP[c].paginas_pdf > 0) && 'el .zip', !CP[c].matriz && 'la matriz'].filter(Boolean);
  const nada = !listas.length && !parciales.length;
  const msg = parciales.length ? parciales.map(c => `${NOMC[c]}: falta ${falta(c).join(', ')}`).join(' · ') + '.' : nada ? 'Carga al menos una cadena.' : 'Todo listo.';
  shell(`${tit('Equipo de Cuentas · campaña', 'Sube <b>Jumbo y Metro</b>', 'subir')}
    <p class="muted" style="margin:10px 0 24px">Cada cadena con sus capturas, su .zip y su matriz.</p>
    <div class="dos-cadenas">${CAD.map(columnaCad).join('')}</div>
    <div class="gen"><button class="btn p" id="genCampana" ${parciales.length || nada ? 'disabled' : ''}>Generar ${listas.length > 1 ? 'Jumbo y Metro' : listas.length ? NOMC[listas[0]] : 'campaña'}</button>
      <span class="sm muted">${esc(msg)}</span></div>`, 'inicio');
  for (const c of CAD) {
    if (hechaCad(c)) continue;
    const alRefrescar = async () => { await refrescarCadena(c); prepararCampana(); };
    conectar(c + '-z-cap', async f => { if (await subirA(CP[c].id, 'capturas', f)) alRefrescar(); });
    conectar(c + '-z-zip', async f => { if (await subirA(CP[c].id, 'pdf', f)) alRefrescar(); });
    document.querySelectorAll(`[data-m][data-c="${c}"]`).forEach(d => d.onclick = async () => {
      try { await api(`/trabajos/${CP[c].id}/matriz`, { method: 'PUT', body: { matriz_id: +d.dataset.m } }); CP.cambiando[c] = false; alRefrescar(); }
      catch (x) { toast(x.message, true); }
    });
    const q = $(c + '-qb');
    if (q) q.oninput = () => { CP.q[c] = q.value; const pos = q.selectionStart; prepararCampana(); const n = $(c + '-qb'); n.focus(); n.setSelectionRange(pos, pos); };
    const cb = $(c + '-cambiar'); if (cb) cb.onclick = () => { CP.cambiando[c] = true; prepararCampana(); };
  }
  $('genCampana').onclick = async e => {
    e.target.disabled = true;
    try { for (const c of listas) await api(`/trabajos/${CP[c].id}/generar`, { method: 'POST' }); await cargarCampana(); progresoCampana(); }
    catch (x) { toast(x.message, true); e.target.disabled = false; }
  };
}

function progresoCampana() {
  const activas = () => CAD.filter(c => CP[c] && CP[c].estado === 'cruzando');
  const fila = c => `<div style="margin-bottom:22px"><div class="cad-cab" style="margin-bottom:10px"><img class="logo-cadena" src="/assets/tc/logo-${c}.png" alt=""><h2>${NOMC[c]}</h2></div>
    <div class="barra" style="margin:0 0 10px;height:10px"><i id="pb-${c}" style="width:${(CP[c].progreso || 0) * 100}%"></i></div>
    <p class="sm muted" id="pm-${c}"><span class="spin"></span>&nbsp; ${esc(CP[c].mensaje || 'Iniciando…')} · ${porcentaje(CP[c].progreso)}</p></div>`;
  shell(`${tit('Equipo de Cuentas · campaña', 'Leyendo tus <b>dinámicas</b>', 'reloj')}
    <div class="rise" style="max-width:640px;margin:34px 0">${activas().map(fila).join('')}
      <p class="xs muted" style="margin-top:6px">Todo se lee dentro de este equipo. Puedes dejar esta pantalla abierta.</p></div>`, 'inicio');
  clearInterval(timer);
  timer = setInterval(async () => {
    try {
      for (const c of activas()) {
        const e = await api(`/trabajos/${CP[c].id}/estado`);
        if ($('pb-' + c)) $('pb-' + c).style.width = (e.progreso * 100) + '%';
        if ($('pm-' + c)) $('pm-' + c).innerHTML = `<span class="spin"></span>&nbsp; ${esc(e.mensaje)} · ${porcentaje(e.progreso)}`;
        if (e.estado !== 'cruzando') { await refrescarCadena(c); if (e.estado === 'error') toast(`${NOMC[c]}: ${e.mensaje}`, true); }
      }
      if (!activas().length) { clearInterval(timer); vistaCampana(GRUPO.id); }
    } catch { clearInterval(timer); }
  }, 1200);
}

// Verifica, una cadena tras otra, lo que la plataforma no pudo confirmar sola; cuando no queda nada, el cierre de la campaña.
async function seguirCampana() {
  clearInterval(timer);
  for (const c of CAD) {
    if (!hechaCad(c)) continue;
    J = CP[c]; caps = await api(`/trabajos/${J.id}/capturas`);
    cola = caps.filter(x => !x.duplicada_de && x.estado === 'pendiente').map(x => x.id); qi = 0; soloUna = false;
    if (cola.length) return pantallaVerificar();
  }
  return listoCampana();
}

async function listoCampana() {
  clearInterval(timer);
  GRUPO = await api('/campanas/' + GRUPO.id);
  await cargarCampana();
  const datos = {};
  for (const c of CAD) {
    if (!hechaCad(c)) { datos[c] = null; continue; }
    const cs = (await api(`/trabajos/${CP[c].id}/capturas`)).filter(x => !x.duplicada_de);
    const ok = cs.filter(x => x.estado === 'confirmada').length;
    datos[c] = { cs, ok, sin: cs.filter(x => x.estado === 'sin_cruce').length, pend: cs.filter(x => x.estado === 'pendiente').length, auto: cs.filter(x => x.estado === 'confirmada' && x.decision?.auto).length };
  }
  const hay = CAD.filter(c => datos[c]);
  const total = hay.reduce((t, c) => t + datos[c].ok, 0);
  const ppt = GRUPO.ppt || [], exacto = ppt.find(p => p.exacto);
  const tarjeta = c => {
    const d = datos[c];
    if (!d) return `<section class="cad-res vacia"><div class="cad-cab"><img class="logo-cadena" src="/assets/tc/logo-${c}.png" alt=""><h2>${NOMC[c]}</h2></div>
      <p class="sm muted">No se cargó esta vez.</p><button class="btn sm" type="button" data-cargar="${c}">Cargar ${NOMC[c]}</button></section>`;
    const sug = CP[c].sugerida && CP[c].matriz_id !== CP[c].sugerida.id ? CP[c].sugerida : null;
    const nada = d.ok === 0 && d.cs.length > 0;
    const aviso = nada ? `<div class="aviso warn" style="margin-bottom:10px"><b>Ninguna captura coincidió con la matriz elegida.</b> ${sug ? `Por tus PDF (${esc(sug.motivo)}) parece que corresponde <b>${esc(sug.nombre)}</b>.` : 'Revisa que sea la matriz de esta semana y del mismo tipo de pieza (volante, octavilla, folleto…).'}</div>`
      : sug ? `<div class="aviso" style="margin-bottom:10px"><b>Ojo:</b> por tus PDF (${esc(sug.motivo)}) parece que la matriz es <b>${esc(sug.nombre)}</b>, y elegiste otra.</div>` : '';
    return `<section class="cad-res"><div class="cad-cab"><img class="logo-cadena" src="/assets/tc/logo-${c}.png" alt=""><h2>${NOMC[c]}</h2></div>
      ${aviso}<div class="num-g">${d.ok} dinámica${d.ok === 1 ? '' : 's'}</div>
      <p class="sm muted">${d.auto} las reconoció la plataforma sola${d.ok - d.auto ? ` · ${d.ok - d.auto} las verificaste tú` : ''}${d.sin ? ` · <b>${d.sin}</b> sin cruce` : ''}${d.pend ? ` · <b>${d.pend}</b> sin revisar` : ''}.</p>
      ${d.pend ? `<div class="aviso">Quedan ${d.pend} sin verificar: irán a la hoja «Sin cruce» del Excel.<br><button class="btn sm" data-pend="${c}" style="margin-top:8px">Verificarlas ahora</button></div>` : ''}
      <div class="botones" style="margin-top:10px"><button class="btn p" data-excel-c="${c}" ${d.ok ? '' : 'disabled'}>Descargar Excel de ${NOMC[c]}</button></div>
      ${enlaceJsonHtml(CP[c].id, NOMC[c])}
      <div class="botones" style="margin-top:10px">${sug ? `<button class="btn p sm" type="button" data-regenerar="${c}:${sug.id}">Usar esa matriz y volver a generar</button>` : ''}<button class="btn ghost sm" type="button" data-cambiar-matriz="${c}">Cambiar la matriz y volver a generar</button></div>
      <details style="margin-top:14px"><summary class="sm" style="cursor:pointer"><b>Revisar una dinámica</b></summary>
        <div class="thumbs" style="margin-top:12px">${d.cs.map(x => `<span data-rev="${c}:${x.id}" style="cursor:pointer;position:relative"><img data-api-src="/api/trabajos/${CP[c].id}/capturas/${x.id}/imagen" title="${esc(x.nombre)}" style="${x.estado !== 'confirmada' ? 'outline:2px solid var(--red)' : ''}"></span>`).join('')}</div></details></section>`;
  };
  shell(`${tit('Equipo de Cuentas · campaña', 'Tu campaña está <b>lista</b>', 'check')}
    <div class="dos-cadenas rise" style="margin-top:22px">${CAD.map(tarjeta).join('')}</div>
    <div class="listo-g rise" style="margin-top:22px;max-width:none">
      <div class="kick">Primera PPT · para el Equipo Creativo</div>
      <p class="sm muted" style="margin:6px 0 14px">${total ? `La PPT junta las ${total} dinámicas de ${hay.map(c => NOMC[c]).join(' y ')}, con la portada, los legales y los bocetos de historia y post. El Equipo Creativo le pone el look de fondo.` : 'Cuando haya dinámicas confirmadas podrás armar la PPT.'}</p>
      <div class="botones">${exacto ? `<a class="btn p" href="#/ppt/${exacto.id}">Abrir la PPT armada</a><button class="btn" id="armarPptC" ${total ? '' : 'disabled'}>Armar otra</button>`
        : `<button class="btn p" id="armarPptC" ${total ? '' : 'disabled'}>Armar la PPT de ${hay.length === 2 ? 'Jumbo y Metro' : hay.length ? NOMC[hay[0]] : 'la campaña'}</button>`}
        <a class="btn" href="#/">Nueva campaña</a></div>
      <p class="xs muted" id="dmsgC" style="margin-top:12px"></p></div>`, 'inicio');
  pintarEnlaces();
  document.querySelectorAll('[data-excel-c]').forEach(b => b.onclick = async () => {
    const c = b.dataset.excelC, txt = b.textContent; b.disabled = true; $('dmsgC').innerHTML = '<span class="spin"></span> Armando el Excel de ' + NOMC[c] + '…';
    try { const r = await api(`/trabajos/${CP[c].id}/exportar`, { method: 'POST' }); $('dmsgC').textContent = 'Descargando ' + r.archivo;
      await descargar('/api/descargas/' + encodeURIComponent(r.archivo)); b.textContent = 'Descargar de nuevo'; }
    catch (x) { $('dmsgC').textContent = ''; toast(x.message, true); b.textContent = txt; }
    b.disabled = false;
  });
  document.querySelectorAll('[data-pend]').forEach(b => b.onclick = async () => {
    const c = b.dataset.pend; J = CP[c]; caps = await api(`/trabajos/${J.id}/capturas`);
    cola = caps.filter(x => !x.duplicada_de && x.estado === 'pendiente').map(x => x.id); qi = 0; soloUna = false; pantallaVerificar();
  });
  document.querySelectorAll('[data-rev]').forEach(d => d.onclick = async () => {
    const [c, id] = d.dataset.rev.split(':'); J = CP[c]; caps = await api(`/trabajos/${J.id}/capturas`);
    cola = [+id]; qi = 0; soloUna = true; pantallaVerificar();
  });
  // volver a leer una cadena con otra matriz: se conservan las capturas y los PDF; lo verificado a mano se pierde, y se avisa antes
  const seguroRehacer = c => !(datos[c] && datos[c].cs.some(x => x.estado === 'confirmada' && !(x.decision && x.decision.auto))) || confirm('Se volverá a leer esta cadena y se pierden las verificaciones que hiciste a mano. ¿Seguir?');
  document.querySelectorAll('[data-regenerar]').forEach(b => b.onclick = async () => {
    const [c, mid] = b.dataset.regenerar.split(':');
    if (!seguroRehacer(c)) return;
    b.disabled = true;
    try { await api(`/trabajos/${CP[c].id}/matriz`, { method: 'PUT', body: { matriz_id: +mid } }); await api(`/trabajos/${CP[c].id}/generar`, { method: 'POST' }); await cargarCampana(); progresoCampana(); }
    catch (x) { toast(x.message, true); b.disabled = false; }
  });
  document.querySelectorAll('[data-cambiar-matriz]').forEach(b => b.onclick = async () => {
    const c = b.dataset.cambiarMatriz;
    if (!seguroRehacer(c)) return;
    CP.reabierta[c] = true; CP.cambiando[c] = true; CP.bib[c] = await api('/biblioteca?cadena=' + c); prepararCampana();
  });
  document.querySelectorAll('[data-cargar]').forEach(b => b.onclick = async () => {
    const c = b.dataset.cargar; CP.bib[c] = await api('/biblioteca?cadena=' + c); prepararCampana();
  });
  const armar = $('armarPptC');
  if (armar) armar.onclick = async () => {
    armar.disabled = true; armar.textContent = 'Armando la PPT…';
    try {
      const ids = hay.map(c => CP[c].id);
      const r = await api('/plan/tarjeta', { method: 'POST', body: { campana_id: ids[0], otra_id: ids[1] || null } });
      go('#/ppt/' + r.id);
    } catch (x) { toast(x.message, true); armar.disabled = false; armar.textContent = 'Armar la PPT'; }
  };
}

// ------------------------------------------------------------- matrices
// ----------------------------------------------------------------- historial
const dur = s => s == null ? '—' : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')} s`;
const H = { q: '', cadena: '', estado: '', usuario: '', rango: 'todo', n: 50 };
async function vistaHistorial() {
  const qs = () => `q=${encodeURIComponent(H.q)}&cadena=${H.cadena}&estado=${H.estado}&usuario=${encodeURIComponent(H.usuario)}&rango=${H.rango}&limite=${H.n}`;
  const d = await api('/historial?' + qs());
  const fila = t => `<tr><td class="xs" style="white-space:nowrap">${fecha(t.creada_en, true)}</td>
    <td data-l="Cadena"><span class="tag ${t.cadena === 'jumbo' ? 'ok' : 'gris'}">${esc(t.cadena)}</span></td>
    <td data-l="Matriz">${t.matriz_id ? esc((t.nombre || '').replace(/^[^·]+· /, '')) : '<span class="muted">sin elegir</span>'}</td>
    <td data-l="Quién">${esc(t.autor)}</td>
    <td data-l="Dinámicas"><b>${t.capturas}</b>${t.capturas ? `<div class="xs muted">${t.auto} solas · ${t.verificadas} verif. · ${t.sin_cruce} sin cruce</div>` : ''}</td>
    <td class="xs" data-l="Cruce">${dur(t.duracion)}</td><td data-l="Estado">${esc(ESTADO[t.estado] || t.estado)}</td>
    <td class="der" style="white-space:nowrap">${t.archivo_export ? `<a class="btn sm ghost" href="/api/descargas/${encodeURIComponent(t.archivo_export)}">Descargar</a> ` : ''}<a class="btn sm ghost" href="#/generar/${t.id}">Abrir</a></td></tr>`;
  const opt = (v, t, sel) => `<option value="${v}" ${sel === v ? 'selected' : ''}>${t}</option>`;
  shell(`${tit('Seguimiento', '<b>Historial</b> de generaciones', 'reloj')}
    <p class="muted" style="margin:12px 0 20px;max-width:46em">Lo que se ha generado y quién lo hizo.</p>
    <div class="filtros">
      <div style="min-width:240px"><label class="cap">Buscar por matriz</label><input type="search" id="hq" value="${esc(H.q)}" placeholder="Ej. Octavilla"></div>
      <div><label class="cap">Cadena</label><select id="hc">${opt('', 'Todas', H.cadena)}${opt('jumbo', 'Jumbo', H.cadena)}${opt('metro', 'Metro', H.cadena)}</select></div>
      <div><label class="cap">Estado</label><select id="he">${opt('', 'Todos', H.estado)}${Object.entries(ESTADO).map(([k, v]) => opt(k, v, H.estado)).join('')}</select></div>
      <div><label class="cap">Usuario</label><select id="hu">${opt('', 'Todos', H.usuario)}${d.usuarios.map(x => opt(x, x, H.usuario)).join('')}</select></div>
      <div><label class="cap">Período</label><select id="hr">${opt('todo', 'Todo', H.rango)}${opt('mes', 'Este mes', H.rango)}${opt('90', 'Últimos 90 días', H.rango)}${opt('anio', 'Este año', H.rango)}</select></div></div>
    <p class="sm muted" style="margin-bottom:10px"><b>${d.total}</b> ${d.total === 1 ? 'generación' : 'generaciones'}${d.total > d.items.length ? ` · mostrando ${d.items.length}` : ''}</p>
    ${d.items.length ? `<div class="t-scroll"><table class="t apila"><tr><th>Cuándo</th><th>Cadena</th><th>Matriz</th><th>Quién</th><th>Dinámicas</th><th>Cruce</th><th>Estado</th><th></th></tr>${d.items.map(fila).join('')}</table></div>
      ${d.total > d.items.length ? '<div style="margin-top:16px"><button class="btn" id="mas">Mostrar más</button></div>' : ''}`
      : (H.q || H.cadena || H.estado || H.usuario || H.rango !== 'todo')
        ? estadoVacio({ icono: 'buscar', titulo: 'No hay generaciones con esos filtros', texto: 'Prueba con otra palabra o quita los filtros.', accion: { texto: 'Quitar los filtros', id: 'hLimpiar' }, chico: true })
        : estadoVacio({ icono: 'historial', titulo: 'Todavía no hay generaciones', texto: 'Cuando alguien arme una campaña, queda aquí con quién la hizo y en qué estado va.', accion: puedeGenerar() ? { texto: 'Nueva campaña', clic: '[data-campana]' } : null, chico: true })}`, 'historial');
  const lim = $('hLimpiar'); if (lim) lim.onclick = () => { Object.assign(H, { q: '', cadena: '', estado: '', usuario: '', rango: 'todo', n: 50 }); vistaHistorial(); };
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
    <p class="muted" style="margin:12px 0 20px;max-width:46em">Cómo se usa la plataforma y cuánto trabajo se evita.</p>
    <div class="filtros" style="align-items:center">
      <div class="tabs">${[['mes', 'Este mes'], ['90', '90 días'], ['anio', 'Este año'], ['todo', 'Todo']].map(([v, t]) => `<button data-r="${v}" class="${R.rango === v ? 'on' : ''}">${t}</button>`).join('')}</div>
      <div class="tabs">${[['', 'Todas'], ['jumbo', 'Jumbo'], ['metro', 'Metro']].map(([v, t]) => `<button data-c="${v}" class="${R.cadena === v ? 'on' : ''}">${t}</button>`).join('')}</div></div>
    ${vacio ? estadoVacio({ icono: 'reportes', titulo: 'Todavía no hay generaciones terminadas', texto: R.rango !== 'todo' || R.cadena ? 'No hay nada en este período o en esta cadena. Amplía el filtro para ver más.' : 'Las cifras aparecen cuando se termina la primera campaña.',
      accion: R.rango !== 'todo' ? { texto: 'Ver todo el tiempo', clic: '[data-r="todo"]' } : R.cadena ? { texto: 'Ver las dos cadenas', clic: '[data-c=""]' } : puedeGenerar() ? { texto: 'Nueva campaña', clic: '[data-campana]' } : null, chico: true, margen: '20px' }) : ''}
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
// Casillas de acceso: un bloque por cliente y, dentro, sus módulos.
function casillasAcceso(clientes, marcado = {}, prefijo = 'ac') {
  return `<div class="acc-grid">${clientes.filter(c => c.activo !== false).map(c => {
    const mods = c.modulos.map(m => (typeof m === 'string' ? { id: m, ...(MODS[m] || { nombre: m }), nombre: nomMod(c, m) } : m));
    const sel = marcado[c.slug] || [];
    return `<div class="acc-cli" data-slug="${esc(c.slug)}"><label class="cab"><input type="checkbox" data-todo="${esc(c.slug)}" ${!mods.length ? 'disabled' : ''} ${mods.length && mods.every(m => sel.includes(m.id)) ? 'checked' : ''}><i style="background:${esc(c.primario)}"></i>${esc(c.nombre)}</label>
      ${!mods.length ? '<div class="acc-mods"><span class="dev" style="font-size:12px">En proceso: todavía no tiene módulos para asignar.</span></div>' : ''}
      <div class="acc-mods">${mods.map(m => `<label><input type="checkbox" data-mod="${esc(c.slug)}:${esc(m.id)}" ${sel.includes(m.id) ? 'checked' : ''}>${esc(m.nombre)}${m.listo === false ? ' <span class="dev">(en proceso)</span>' : ''}</label>`).join('')}</div></div>`;
  }).join('')}</div>`;
}
function leerAcceso(raiz) {
  const out = {};
  raiz.querySelectorAll('[data-mod]:checked').forEach(i => { const [c, m] = i.dataset.mod.split(':'); (out[c] = out[c] || []).push(m); });
  return out;
}
function enlazarTodo(raiz) {
  raiz.querySelectorAll('[data-todo]').forEach(t => t.onchange = () =>
    raiz.querySelectorAll(`[data-mod^="${t.dataset.todo}:"]`).forEach(i => i.checked = t.checked));
}
let MODS = {};
// Nombre de un módulo dentro de un cliente: el servidor puede darle uno propio (Jumbo: «Dinámicas FDS»); si no, el del catálogo.
const nomMod = (c, id) => ((c && c.nombres_modulos) || {})[id] || (MODS[id] || {}).nombre || id;
// Copiar al portapapeles. Fuera de https el navegador no deja usar la API, así que se cae al método de siempre.
async function copiar(texto, campo) {
  try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(texto); return true; } } catch {}
  try { campo.focus(); campo.select(); return document.execCommand('copy'); } catch { return false; }
}
// El enlace para pasarle a la persona: al abrirlo crea su contraseña y entra directo. Solo se ve ahora; si se pierde, se hace otro.
function mostrarEnlace(u, inv, aviso) {
  document.getElementById('dlgEnlace')?.remove();
  const url = location.origin + location.pathname + '#/invitacion/' + inv.token;
  const vence = new Date(inv.vence_en * 1000).toLocaleDateString('es-CO', { day: 'numeric', month: 'long' });
  const msg = `Hola ${u.nombre}, ya tienes acceso a la Plataforma Ogilvy. Tu usuario es ${u.usuario}. Entra a este enlace para crear tu contraseña: ${url}\n(El enlace sirve una sola vez y vence el ${vence}.)`;
  const d = document.createElement('dialog'); d.id = 'dlgEnlace';
  d.innerHTML = `<h3>Enlace para ${esc(u.nombre)}</h3>
    <p class="sm muted" style="margin-bottom:14px">Pásaselo a la persona. Al abrirlo crea su propia contraseña y entra directo. Sirve <b>una sola vez</b> y vence el ${vence}. Aquí solo se ve ahora: si se pierde, haces otro con «Nuevo enlace».</p>
    <div class="field"><label for="enUrl">Enlace</label><div class="enlace-caja"><input type="text" id="enUrl" readonly value="${esc(url)}"><button type="button" class="btn sm k" id="enCopiar">Copiar enlace</button></div></div>
    <details class="enlace-msg"><summary class="enlace">O copia un mensaje listo para enviar</summary><textarea id="enMsg" rows="5" readonly>${esc(msg)}</textarea>
      <button type="button" class="btn sm ghost" id="enCopiarMsg" style="margin-top:8px">Copiar mensaje</button></details>
    <div class="botones"><button class="btn p" id="enListo">Listo</button></div>`;
  document.body.appendChild(d);
  const hecho = async (txt, campo, ok) => toast((await copiar(txt, campo)) ? ok : 'No pude copiar solo: selecciona el texto y cópialo.', false);
  $('enCopiar').onclick = () => hecho(url, $('enUrl'), 'Enlace copiado.');
  $('enCopiarMsg').onclick = () => hecho(msg, $('enMsg'), 'Mensaje copiado.');
  $('enUrl').onfocus = e => e.target.select();
  $('enListo').onclick = () => d.close();
  d.addEventListener('close', () => { d.remove(); if (aviso) toast(aviso); vistaUsuarios(); });
  d.showModal(); $('enCopiar').focus();
}
async function vistaUsuarios() {
  const [us, cls, mods, sol] = await Promise.all([api('/usuarios'), api('/clientes'), api('/modulos'), api('/solicitudes')]);
  MODS = Object.fromEntries(mods.map(m => [m.id, m]));
  const cl = cls.map(c => ({ ...c, modulos: c.modulos.map(id => ({ id, ...(MODS[id] || { nombre: id }), nombre: nomMod(c, id) })) }));
  const nuevas = sol.filter(x => x.estado === 'nueva');
  const resumen = u => u.rol === 'admin' ? '<span class="tag ok">Administración</span>' :
    Object.entries(u.acceso || {}).map(([sl, ms]) => { const c = cl.find(k => k.slug === sl); return c ? `<div class="xs"><b>${esc(c.nombre)}</b> · ${ms.map(m => esc(nomMod(c, m))).join(', ')}</div>` : ''; }).join('') || '<span class="muted xs">Sin acceso</span>';
  shell(`${tit('Administración', '<b>Usuarios</b>')}
    ${nuevas.length ? `<div class="panel" style="margin-top:20px"><h2>Solicitudes de acceso <span class="pill-n">${nuevas.length}</span></h2>
      ${nuevas.map(x => `<div class="sol"><b>${esc(x.nombre)}</b> · <span class="muted">${esc(x.correo)}</span>${x.cliente ? ` · pide <b>${esc(x.cliente)}</b>` : ''}
        <div style="margin-top:6px"><button class="btn sm" data-prellenar="${x.id}">Crear su usuario</button> <button class="btn sm ghost" data-atendida="${x.id}">Marcar atendida</button></div></div>`).join('')}</div>` : ''}
    <div class="dos usr" style="margin-top:26px"><div class="panel"><h2>Crear usuario</h2>
      <p class="sm muted" style="margin-bottom:14px">Elige a qué clientes y módulos entra. Quien administra ve todo. Al crearlo te doy un enlace para pasárselo: con él, la persona crea su propia contraseña.</p>
      <div class="field"><label>Usuario</label><input type="text" id="nu" autocomplete="off"></div><div class="field"><label>Nombre</label><input type="text" id="nn"></div>
      <div class="field"><label>Cargo</label><input type="text" id="ng" placeholder="Por ejemplo, Analista de datos"></div>
      <div class="field"><label>Correo</label><input type="email" id="nm" autocomplete="off"></div>
      <label class="check" style="margin-bottom:12px"><input type="checkbox" id="nadmin"><span><b>Persona administradora</b><br><span class="sm muted">Crea usuarios y clientes, y ve todo.</span></span></label>
      <div id="nacc">${casillasAcceso(cl, {})}</div>
      <div class="err" id="ne"></div><button class="btn p" id="crear">Crear usuario</button></div>
    <div><table class="t"><tr><th>Usuario</th><th>Acceso</th><th>Último ingreso</th><th></th></tr>
      ${us.map(u => `<tr><td><b>${esc(u.usuario)}</b>${u.activo ? '' : ' <span class="tag gris">inactivo</span>'}${u.invitacion ? (u.invitacion.vencida ? ' <span class="tag rev" title="Haz uno nuevo con «Nuevo enlace»">Enlace vencido</span>' : ' <span class="tag azul" title="Todavía no abrió su enlace">Falta crear su contraseña</span>') : ''}<br><span class="xs muted">${esc(u.nombre)}${u.cargo ? ' · ' + esc(u.cargo) : ''}</span>${u.correo ? `<br><span class="xs muted">${esc(u.correo)}</span>` : ''}</td><td>${resumen(u)}</td><td class="xs">${fecha(u.ultimo_ingreso, true) || '—'}</td>
        <td style="white-space:nowrap"><button class="btn sm ghost" data-ed="${u.id}">Editar</button> <button class="btn sm ghost" data-rs="${u.id}" title="Para quien olvidó su contraseña o cuyo enlace venció">Nuevo enlace</button> <button class="btn sm ghost" data-ac="${u.id}" data-v="${u.activo ? 0 : 1}">${u.activo ? 'Desactivar' : 'Activar'}</button> <button class="btn sm ghost" data-del="${u.id}" title="Eliminar">Eliminar</button></td></tr>`).join('')}</table></div></div>
    <dialog id="dlgAcc"><h3 id="dlgT">Editar persona</h3>
      <div class="field"><label>Nombre</label><input type="text" id="dn"></div>
      <div class="field"><label>Cargo</label><input type="text" id="dg"></div>
      <div class="field"><label>Correo</label><input type="email" id="dm"></div>
      <label class="check" style="margin-bottom:12px"><input type="checkbox" id="dadmin"><span><b>Persona administradora</b></span></label><div id="dacc"></div><div class="err" id="de"></div>
      <div class="botones"><button class="btn ghost" id="dno">Cancelar</button><button class="btn p" id="dsi">Guardar</button></div></dialog>`, 'usuarios');
  enlazarTodo($('nacc')); enlazarOjos();
  $('nadmin').onchange = () => $('nacc').classList.toggle('hide', $('nadmin').checked);
  $('crear').onclick = async () => {
    try {
      const adm = $('nadmin').checked;
      const r = await api('/usuarios', { method: 'POST', body: { usuario: $('nu').value, nombre: $('nn').value, cargo: $('ng').value, correo: $('nm').value, rol: adm ? 'admin' : 'usuario', acceso: adm ? null : leerAcceso($('nacc')) } });
      mostrarEnlace({ nombre: $('nn').value.trim(), usuario: $('nu').value.trim().toLowerCase() }, r.invitacion, 'Usuario creado.');
    } catch (x) { $('ne').textContent = x.message; }
  };
  document.querySelectorAll('[data-prellenar]').forEach(b => b.onclick = () => {
    const x = sol.find(k => k.id === +b.dataset.prellenar); $('nn').value = x.nombre; $('nm').value = x.correo || ''; $('nu').value = (x.correo.split('@')[0] || '').toLowerCase().replace(/[^a-z0-9._-]/g, ''); $('nu').focus();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
  document.querySelectorAll('[data-atendida]').forEach(b => b.onclick = async () => { await api(`/solicitudes/${b.dataset.atendida}/atendida`, { method: 'POST' }); vistaUsuarios(); });
  document.querySelectorAll('[data-ed]').forEach(b => b.onclick = () => {
    const u = us.find(k => k.id === +b.dataset.ed), d = $('dlgAcc');
    $('dlgT').textContent = 'Editar a ' + u.usuario; $('dn').value = u.nombre; $('dg').value = u.cargo || ''; $('dm').value = u.correo || ''; $('dadmin').checked = u.rol === 'admin'; $('de').textContent = '';
    $('dacc').innerHTML = casillasAcceso(cl, u.acceso || {}); enlazarTodo($('dacc')); $('dacc').classList.toggle('hide', u.rol === 'admin');
    $('dadmin').onchange = () => $('dacc').classList.toggle('hide', $('dadmin').checked);
    $('dno').onclick = () => d.close();
    $('dsi').onclick = async () => {
      try { await api(`/usuarios/${u.id}`, { method: 'PUT', body: { nombre: $('dn').value, cargo: $('dg').value, correo: $('dm').value, rol: $('dadmin').checked ? 'admin' : 'usuario', acceso: leerAcceso($('dacc')) } }); d.close(); toast('Cambios guardados.'); vistaUsuarios(); }
      catch (x) { $('de').textContent = x.message; }
    };
    d.showModal();
  });
  document.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    const u = us.find(k => k.id === +b.dataset.del);
    if (!confirm(`¿Eliminar a ${u.nombre} (${u.usuario})? Su historial queda en Actividad, pero la cuenta se borra. Si solo quieres que no entre, usa Desactivar.`)) return;
    try { await api(`/usuarios/${u.id}`, { method: 'DELETE' }); toast('Usuario eliminado.'); vistaUsuarios(); } catch (x) { toast(x.message, true); }
  });
  document.querySelectorAll('[data-rs]').forEach(b => b.onclick = async () => {
    const u = us.find(k => k.id === +b.dataset.rs);
    if (!confirm(`Se crea un enlace para que ${u.nombre} elija una contraseña nueva. Su contraseña de ahora deja de servir desde este momento. ¿Continuar?`)) return;
    try { const r = await api(`/usuarios/${u.id}/invitacion`, { method: 'POST' }); mostrarEnlace(u, r.invitacion); } catch (x) { toast(x.message, true); }
  });
  document.querySelectorAll('[data-ac]').forEach(b => b.onclick = async () => {
    try { await api(`/usuarios/${b.dataset.ac}/activo`, { method: 'POST', body: { activo: b.dataset.v === '1' } }); vistaUsuarios(); } catch (x) { toast(x.message, true); }
  });
}

// Clientes: nombre, logo, colores y módulos. Cada cliente se ve con los suyos en toda la plataforma.
async function vistaClientes() {
  const [cls, mods] = await Promise.all([api('/clientes'), api('/modulos')]);
  MODS = Object.fromEntries(mods.map(m => [m.id, m]));
  const fila = c => `<div class="cli-fila"><div class="lg">${c.logo ? `<img src="${esc(c.logo)}" alt="">` : '<span class="muted xs">sin logo</span>'}</div>
    <div class="grow"><b>${esc(c.nombre)}</b>${c.activo ? '' : ' <span class="tag gris">inactivo</span>'}<div class="xs muted">${c.modulos.map(m => esc(nomMod(c, m))).join(' · ') || 'Sin módulos'}</div></div>
    <div class="sw"><i style="background:${esc(c.primario)}"></i><i style="background:${esc(c.secundario)}"></i></div><button class="btn sm ghost" data-ec="${c.id}">Editar</button></div>`;
  shell(`${tit('Administración', '<b>Clientes</b>')}
    <div class="panel" style="margin-top:20px;max-width:900px"><div style="display:flex;justify-content:space-between;align-items:center"><h2>Clientes de la plataforma</h2><button class="btn p sm" id="nuevoCli">Nuevo cliente</button></div>
      <p class="sm muted" style="margin:4px 0 8px">Cada cliente tiene su logo, sus colores y sus módulos. La plataforma se ve igual para todos; cambia lo del cliente.</p>${cls.map(fila).join('')}</div>
    <dialog id="dlgCli"><h3 id="cT">Cliente</h3>
      <div class="field"><label>Nombre</label><input type="text" id="cn"></div>
      <div class="field"><label>Colores</label><div class="colores"><label class="xs muted">Principal <input type="color" id="c1"></label><label class="xs muted">Secundario <input type="color" id="c2"></label></div></div>
      <div class="field"><label>Logo (PNG, JPG o WebP, hasta 400 KB)</label><input type="file" id="cl" accept="image/png,image/jpeg,image/webp"></div>
      <div class="field"><label>Módulos activos</label><div class="acc-mods" style="margin:0" id="cm">${mods.map(m => `<label><input type="checkbox" data-cm="${esc(m.id)}">${esc(m.nombre)}${m.listo ? '' : ' <span class="dev">(en proceso)</span>'}</label>`).join('')}</div></div>
      <label class="check" id="cact" style="margin-bottom:8px"><input type="checkbox" id="ca"><span>Cliente activo</span></label>
      <div class="err" id="ce"></div><div class="botones"><button class="btn ghost" id="cno">Cancelar</button><button class="btn p" id="csi">Guardar</button></div></dialog>`, 'clientes');
  const d = $('dlgCli'); let editando = null;
  function abrir(c) {
    editando = c; $('cT').textContent = c ? 'Editar ' + c.nombre : 'Nuevo cliente'; $('ce').textContent = ''; $('cl').value = '';
    $('cn').value = c ? c.nombre : ''; $('c1').value = c ? c.primario : '#007AFF'; $('c2').value = c ? c.secundario : '#5856D6'; $('ca').checked = c ? c.activo : true;
    $('cact').classList.toggle('hide', !c);
    document.querySelectorAll('[data-cm]').forEach(i => i.checked = !!c && c.modulos.includes(i.dataset.cm));
    d.showModal();
  }
  $('nuevoCli').onclick = () => abrir(null);
  document.querySelectorAll('[data-ec]').forEach(b => b.onclick = () => abrir(cls.find(k => k.id === +b.dataset.ec)));
  $('cno').onclick = () => d.close();
  $('csi').onclick = async () => {
    const cuerpo = { nombre: $('cn').value, primario: $('c1').value, secundario: $('c2').value, activo: $('ca').checked, modulos: [...document.querySelectorAll('[data-cm]:checked')].map(i => i.dataset.cm) };
    try {
      let id = editando && editando.id;
      if (editando) await api('/clientes/' + id, { method: 'PUT', body: cuerpo }); else id = (await api('/clientes', { method: 'POST', body: cuerpo })).id;
      const f = $('cl').files[0];
      if (f) { const fd = new FormData(); fd.append('archivo', f); await api(`/clientes/${id}/logo`, { method: 'POST', form: fd }); }
      d.close(); toast('Cliente guardado.'); yo = await api('/yo'); iniciarSesion(); vistaClientes();
    } catch (x) { $('ce').textContent = x.message; }
  };
}

// Inicio de cualquier cliente que no sea Tarjeta Cencosud: sus módulos como tarjetas.
function vistaClienteInicio() {
  const c = clienteActual();
  if (!c) return shell(`${tit('Inicio', 'Todavía no tienes <b>accesos</b>')}${estadoVacio({ icono: 'candado', titulo: 'Pide acceso', texto: 'Una persona administradora te asigna los clientes y módulos que puedes ver. Cuando lo haga, entra de nuevo y aparecen aquí.', margen: '20px' })}`, 'inicio');
  shell(`${tit(esc(c.nombre), 'Hola, <b>' + esc((yo.nombre || '').split(/[ (]/)[0]) + '</b>')}
    ${!c.modulos.length ? estadoVacio({ icono: 'historial', etiqueta: 'En proceso', titulo: `${esc(c.nombre)} está en proceso`, texto: 'Todavía se está definiendo cómo va a funcionar aquí. Cuando esté listo, sus módulos aparecerán en este lugar.', margen: '20px' }) : ''}
    <div class="mods" style="margin-top:18px">${c.modulos.map(m => `<a class="mod rise" href="${m.vista}"><span class="ic"><svg viewBox="0 0 24 24">${IC[m.icono] || IC.inicio}</svg></span><b>${esc(m.nombre)}</b>${m.listo ? '<span class="d">Abrir</span>' : '<span class="dev">En proceso</span>'}</a>`).join('')}</div>`, 'inicio');
}
function vistaModuloEnDesarrollo(id) {
  const c = clienteActual(), m = c && c.modulos.find(x => x.id === id);
  if (!m) return go('#/');
  shell(`${tit(esc(c.nombre), '<b>' + esc(m.nombre) + '</b>')}${estadoVacio({ icono: 'historial', etiqueta: 'En proceso', titulo: 'Este módulo viene en camino', texto: `Ya está reservado para ${esc(c.nombre)}. Cuando esté listo aparecerá aquí, sin que tengas que hacer nada.`, accion: { texto: 'Volver al inicio', href: '#/' }, margen: '20px' })}`, 'm-' + id);
}


// ---------------------------------------------------------------- actividad
const ACC = { respaldo_manual: 'Hizo un respaldo', respaldo_descargado: 'Descargó un respaldo', editar_usuario: 'Editó a una persona', eliminar_usuario: 'Eliminó a una persona', crear_cliente: 'Creó un cliente', editar_cliente: 'Editó un cliente', logo_cliente: 'Cambió el logo de un cliente', cambiar_acceso: 'Cambió el acceso de una persona', solicitud_acceso: 'Pidió acceso', solicitud_atendida: 'Atendió una solicitud de acceso', login: 'Inició sesión', login_fallido: 'Intento fallido de ingreso', cambio_clave: 'Cambió su contraseña', iniciar_generacion: 'Empezó una generación',
  subir_capturas: 'Subió capturas', subir_zip: 'Subió el .zip de PDF', elegir_matriz: 'Eligió una matriz', generar: 'Generó la matriz', verificar_dinamica: 'Verificó una dinámica',
  generar_excel: 'Armó el Excel', descargar: 'Descargó', biblioteca_subir: 'Subió una matriz a la biblioteca', biblioteca_editar: 'Editó una matriz', biblioteca_reemplazar: 'Reemplazó una matriz',
  biblioteca_quitar: 'Quitó una matriz', crear_usuario: 'Creó un usuario', invitacion_creada: 'Creó un enlace para crear una contraseña', invitacion_aceptada: 'Creó su contraseña con un enlace', restablecer_clave: 'Restableció una contraseña', activar_usuario: 'Activó un usuario', desactivar_usuario: 'Desactivó un usuario',
  licencia_crear: 'Creó una licencia', licencia_editar: 'Editó una licencia', licencia_regenerar: 'Generó una clave nueva para una licencia', licencia_eliminar: 'Eliminó una licencia',
  configuracion: 'Cambió la configuración', retencion_manual: 'Borró archivos antiguos', retencion_automatica: 'Borrado automático de archivos', exportar_actividad: 'Exportó la actividad',
  plan_subir: 'Subió un plan de medios', plan_tipo_hoja: 'Cambió el tipo de una hoja del plan', plan_fechas: 'Cambió las fechas del calendario del plan', plan_generar: 'Generó los copys del plan', plan_editar: 'Editó un copy del plan', plan_regenerar: 'Pidió otra propuesta de un copy', plan_mailing: 'Sumó un mailing a un cuadro de materiales', plan_compaginada: 'Subió la compaginada a un cuadro de materiales', plan_compaginada_quitada: 'Quitó la compaginada de un cuadro de materiales', plan_restaurar: 'Volvió a una versión anterior de un copy', plan_excel: 'Armó el Excel del plan', plan_opciones_copy: 'Definió cuántas opciones de copy por categoría', plan_opcion: 'Eligió una opción de copy', plan_ajustar: 'Ajustó un texto con IA', plan_diagramacion: 'Cambió la diagramación de un boceto', plan_aprobar: 'Dio el check a un plan', plan_tarjeta_crear: 'Armó una PPT de ofertas de Tarjeta', iniciar_campana: 'Inició una campaña de Jumbo y Metro', creativo_look: 'Subió el look de una PPT', creativo_look_quitado: 'Quitó el look de una PPT', creativo_arte: 'Subió PNG finales de una PPT', creativo_arte_quitado: 'Quitó un PNG final', creativo_armado: 'Ajustó cómo se arma la PPT del cliente', enlace_json_creado: 'Creó un enlace .json para Illustrator', enlace_json_renovado: 'Renovó un enlace .json', enlace_json_quitado: 'Quitó un enlace .json', plan_aprobar_quitado: 'Quitó el check de un plan', plan_referencia: 'Adjuntó material de referencia a un plan', plan_referencia_quitada: 'Quitó material de referencia de un plan',
  plan_bitacora_quitar: 'Quitó algo de la bitácora de aprendizaje', plan_bitacora_poner: 'Volvió a poner algo en la bitácora de aprendizaje',
  plan_estilo: 'Cambió el tono o las instrucciones de un plan', plan_ocultar: 'Ocultó una pieza de un plan', biblioteca_libro: 'Subió un libro de matrices', cuadro_subir: 'Subió una pauta para el cuadro de materiales', puntos_kv: 'Eligió el KV (o «Sin KV») de un cuadro de materiales',
  plan_backup_manual: 'Pasó Excel del plan al backup', plan_backup_automatico: 'Pasó Excel del plan al backup (automático)' };
const GRUPOS = [['', 'Todas'], ['login', 'Ingresos'], ['subir', 'Subidas'], ['generar', 'Generaciones'], ['descargar', 'Descargas'], ['biblioteca', 'Biblioteca'], ['verificar', 'Verificaciones'], ['licencia', 'Licencias'], ['configuracion', 'Configuración']];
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
    <p class="muted" style="margin:12px 0 20px;max-width:46em">Quién hizo qué, y cuándo.</p>
    <div class="filtros"><div><label class="cap">Usuario</label><select id="fu"><option value="">Todos</option>${us.map(u => `<option value="${esc(u.usuario)}">${esc(u.usuario)}</option>`).join('')}</select></div>
      <div><label class="cap">Tipo</label><select id="fa">${GRUPOS.map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select></div>
      <a class="btn sm" id="csv" href="#">Exportar a CSV</a></div><table class="t" id="tabla"></table>`, 'actividad');
  $('fu').onchange = e => { fu = e.target.value; pintar(); }; $('fa').onchange = e => { fa = e.target.value; pintar(); };
  pintar();
}

// ------------------------------------------------------------------ rutas
// Si una pantalla tarda más de 400 ms en llegar (umbral de Doherty), su esqueleto se dibuja encima de la anterior; si llega antes, nunca se ve.
const ESQ = '<div class="esq" role="status" aria-label="Cargando la pantalla"><i class="esq-t"></i><i class="esq-s"></i><i class="esq-c"></i><i class="esq-c"></i><i class="esq-c"></i></div>';
let rutaN = 0;
function esqueleto() {
  if (document.querySelector('.esq')) return;
  const c = document.querySelector('.content');
  if (c) c.insertAdjacentHTML('beforeend', ESQ);
  else if (!$app.firstElementChild && TOKEN.get()) $app.innerHTML = `<div class="app" data-esq><aside class="side"></aside><div class="content">${ESQ}</div></div>`;
}
async function route() {
  const mia = ++rutaN, t = setTimeout(esqueleto, 400);
  try { await rutear(); }
  finally { clearTimeout(t); if (mia === rutaN) { document.querySelectorAll('.esq').forEach(e => e.remove()); document.querySelector('.app[data-esq]')?.remove(); } }
}
async function rutear() {
  clearInterval(timer);
  const h = location.hash || '#/';
  try {
    const inv = h.match(/^#\/invitacion\/([\w-]{20,})/);
    if (inv) return vistaInvitacion(inv[1]);
    if (!yo) { try { yo = await api('/yo'); iniciarSesion(); } catch { yo = null; } }
    if (!yo) return vistaLogin();
    if (yo.debe_cambiar) return vistaCambiar();
    if (h.startsWith('#/login') || h.startsWith('#/cambiar')) return go('#/');
    const tengo = m => (yo.clientes || []).some(c => c.slug === CLIENTE_DE_VISTA && c.modulos.some(x => x.id === m));
    const enTarjeta = () => { if (clienteSlug !== CLIENTE_DE_VISTA) elegirCliente(CLIENTE_DE_VISTA); };
    // perfil Administración (solo quien administra): al entrar a sus pantallas el perfil activo pasa a ser ese
    const enAdministracion = () => { if (clienteSlug !== ADMIN) elegirCliente(ADMIN); };
    if (h.startsWith('#/dashboard')) { if (!yo.admin) return go('#/'); enAdministracion(); return (await import('./dashboard.js' + V)).montar(ctxModulo()); }
    if (h.startsWith('#/usuarios')) { if (!yo.admin) return go('#/'); enAdministracion(); return vistaUsuarios(); }
    if (h.startsWith('#/clientes')) { if (!yo.admin) return go('#/'); enAdministracion(); return vistaClientes(); }
    if (h.startsWith('#/licencias')) { if (!yo.admin) return go('#/'); enAdministracion(); return (await import('./licencias.js' + V)).montar(ctxModulo()); }
    if (h.startsWith('#/actividad')) { if (!yo.admin) return go('#/'); enAdministracion(); return vistaActividad(); }
    if (h.startsWith('#/configuracion')) { if (!yo.admin) return go('#/'); enAdministracion(); return (await import('./config.js' + V)).montarGeneral(ctxModulo(), h); }
    // ajustes propios de un cliente, dentro de su espacio
    const aj = h.match(/^#\/ajustes\/([\w-]+)/);
    if (aj) {
      const cl = (yo.clientes || []).find(c => c.slug === aj[1]);
      if (!yo.admin || !cl || !CLIENTES_CON_AJUSTES.includes(cl.slug)) return go('#/');
      if (clienteSlug !== cl.slug) elegirCliente(cl.slug);
      return (await import('./config.js' + V)).montarCliente(ctxModulo(), h, cl);
    }
    // módulos del cliente Tarjeta Cencosud
    if (h.startsWith('#/matrices')) { if (!tengo('biblioteca')) return go('#/'); enTarjeta(); return (await import('./matrices.js' + V)).montar(ctxModulo()); }
    if (h.startsWith('#/reportes')) { if (!tengo('reportes')) return go('#/'); enTarjeta(); return vistaReportes(); }
    if (h.startsWith('#/historial')) { if (!tengo('historial')) return go('#/'); enTarjeta(); return vistaHistorial(); }
    const m = h.match(/^#\/generar\/(\d+)/);
    if (m) { if (!tengo('generar')) return go('#/'); enTarjeta(); GRUPO = null; cambiando = false; qBib = ''; elegida = {}; return vistaGenerar(+m[1]); }
    const camp = h.match(/^#\/campana\/(\d+)/);
    if (camp) { if (!tengo('generar')) return go('#/'); enTarjeta(); elegida = {}; return vistaCampana(+camp[1]); }
    if (h.startsWith('#/creativo')) { if (!tengo('creativo')) return go('#/'); enTarjeta(); return (await import('./creativo.js' + V)).montar(ctxModulo(), h); }
    if (h.startsWith('#/cuadro')) {
      // el cuadro de materiales es del cliente Puntos
      if (!(yo.clientes || []).some(c => c.slug === 'puntos' && c.modulos.some(x => x.id === 'cuadro_materiales'))) return go('#/');
      if (clienteSlug !== 'puntos') elegirCliente('puntos');
      return (await import('./puntos.js' + V)).montar(ctxModulo(), h);
    }
    if (h.startsWith('#/plantillas')) {
      // las plantillas de Excel son de la marca que las tenga: se queda en el cliente activo si las tiene; si no, el primero que las tenga
      const conPlantillas = (yo.clientes || []).filter(c => c.modulos.some(x => x.id === 'plantillas'));
      if (!conPlantillas.length) return go('#/');
      if (!conPlantillas.some(c => c.slug === clienteSlug)) elegirCliente(conPlantillas[0].slug);
      return (await import('./plantillas.js' + V)).montar(ctxModulo());
    }
    if (h.startsWith('#/ppt')) { if (!tengo('generar')) return go('#/'); enTarjeta(); return (await import('./plan.js' + V)).montar(ctxModulo(), h); }
    if (h.startsWith('#/ml')) {
      // los mailings de Easy: el motor del cuadro de materiales, solo la pieza del mail, desde el Word de la solicitud
      const conMail = (yo.clientes || []).filter(c => c.modulos.some(x => x.vista === '#/ml'));
      if (!conMail.length) return go('#/');
      if (!conMail.some(c => c.slug === clienteSlug)) elegirCliente(conMail[0].slug);
      return (await import('./plan.js' + V)).montar(ctxModulo(), h);
    }
    if (h.startsWith('#/cm') || h.startsWith('#/m/cuadro_jumbo')) {
      // el cuadro de materiales de Jumbo y de Easy: el motor del plan de medios con su propio módulo (el enlace viejo «En proceso» lleva aquí)
      const conCuadro = (yo.clientes || []).filter(c => c.modulos.some(x => x.vista === '#/cm'));
      if (!conCuadro.length) return go('#/');
      if (h.startsWith('#/m/')) return go('#/cm');
      if (!conCuadro.some(c => c.slug === clienteSlug)) elegirCliente(conCuadro[0].slug);
      return (await import('./plan.js' + V)).montar(ctxModulo(), h);
    }
    if (h.startsWith('#/plan')) {
      // el plan de medios es de Jumbo y de Metro: se queda en el cliente activo si lo tiene; si no, el primero que lo tenga
      const conPlan = (yo.clientes || []).filter(c => c.modulos.some(x => x.id === 'plan_medios'));
      if (!conPlan.length) return go('#/');
      if (!conPlan.some(c => c.slug === clienteSlug)) elegirCliente(conPlan[0].slug);
      return (await import('./plan.js' + V)).montar(ctxModulo(), h);
    }
    const mm = h.match(/^#\/m\/(\w+)/);
    if (mm) return vistaModuloEnDesarrollo(mm[1]);
    // inicio: el de Administración es el Dashboard; el de Tarjeta Cencosud tiene su selector de cadena; los demás muestran sus módulos
    if (enAdmin()) return (await import('./dashboard.js' + V)).montar(ctxModulo());
    const c = clienteActual();
    if (c && c.slug === CLIENTE_DE_VISTA && c.modulos.some(x => x.id === 'generar')) return vistaInicio();
    return vistaClienteInicio();
  } catch (x) { if (x.message !== 'Inicia sesión.') toast(x.message, true); }
}
addEventListener('hashchange', route);
route();
