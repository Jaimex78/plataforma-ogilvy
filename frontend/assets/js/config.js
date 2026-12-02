// Configuración · interfaz. Se carga solo al entrar a #/configuracion (general, perfil Administración) o #/ajustes/<cliente>
// (ajustes propios de cada cliente). Cada apartado es una pantalla; la entrada muestra los apartados como tarjetas.
// Recibe de app.js lo que necesita (api, shell, toast...) para no repetir código.
const V = new URL(import.meta.url).search;   // versión de esta publicación: así plan.js nunca queda viejo en la caché
let X = null;

const ICONOS = {
  seguridad: '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  respaldos: '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
  sistema: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  verificacion: '<path d="M4 12l5 5 11-11"/><path d="M4 5h6M4 19h6"/>',
  texto: '<path d="M5 6V4h14v2M12 4v16M9 20h6"/>',
  columnas: '<path d="M4 4h4v16H4zM10 4h4v16h-4zM16 4h4v16h-4z"/>',
  retencion: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>',
  ia: '<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
  aprendizaje: '<path d="M12 3a6 6 0 00-3.5 10.9V17h7v-3.1A6 6 0 0012 3z"/><path d="M9.5 20.5h5"/>',
  backup: '<path d="M3 8l9-5 9 5v1H3z"/><path d="M5 9v10h14V9"/><path d="M9 13h6"/>',
};

const listaRespaldos = items => items.length ? `<table class="t"><tr><th>Respaldo</th><th>Cuándo</th><th>Tamaño</th><th></th></tr>${items.map(r => `<tr><td class="xs">${X.esc(r.nombre)}</td><td class="xs">${X.fecha(r.ts, true)}</td><td class="xs">${r.mb} MB</td><td><a class="btn sm ghost" href="/api/respaldos/${encodeURIComponent(r.nombre)}">Descargar</a></td></tr>`).join('')}</table>` : X.vacio({ icono: 'respaldo', titulo: 'Todavía no hay respaldos', texto: 'Haz el primero con «Respaldar ahora».', accion: { texto: 'Respaldar ahora', clic: '#respaldar' }, chico: true });

const N = (A, d, k, t, ayuda) => `<div><label>${t}</label><input type="text" class="num-in" data-k="${k}" value="${A[k]}"><small>${ayuda} (${d.limites[k][0]} a ${d.limites[k][1]})</small></div>`;
const guardar = async cambios => { try { await X.api('/configuracion', { method: 'PUT', body: cambios }); X.toast('Guardado.'); } catch (x) { X.toast(x.message, true); } };
const GRUPOS = { seg: ['sesion_horas', 'intentos_max', 'bloqueo_min', 'clave_min'], ver: ['umbral_seguro', 'margen_seguro'], ret: ['retencion_dias'], resp: ['respaldo_auto_horas', 'respaldos_max'] };
function enlazarGrupos(raiz) {
  raiz.querySelectorAll('[data-g]').forEach(b => b.onclick = () => {
    guardar(Object.fromEntries(GRUPOS[b.dataset.g].map(k => [k, raiz.querySelector(`[data-k="${k}"]`).value.replace(',', '.')])));
  });
}

// ---------------------------------------------------------------- apartados (cada uno devuelve su html y cómo se enlaza)
async function secSeguridad() {
  const d = await X.api('/configuracion'), A = d.ajustes;
  return { html: `<div class="panel"><h2>Seguridad</h2><p class="sm muted">Cuánto dura una sesión, cuándo se bloquea una cuenta y qué contraseñas se aceptan. Vale para todos los clientes.</p>
      <div class="fila-inputs">${N(A, d, 'sesion_horas', 'Horas de sesión', 'Pasado este tiempo se vuelve a iniciar sesión')}${N(A, d, 'intentos_max', 'Intentos fallidos', 'Antes de bloquear la cuenta')}${N(A, d, 'bloqueo_min', 'Minutos de bloqueo', 'Cuánto dura')}${N(A, d, 'clave_min', 'Largo mínimo de contraseña', 'Caracteres')}</div>
      <button class="btn k" data-g="seg">Guardar seguridad</button></div>`, bind: enlazarGrupos };
}

async function secRespaldos() {
  const d = await X.api('/configuracion'), resp = await X.api('/respaldos'), A = d.ajustes;
  return { html: `<div class="panel"><h2>Respaldos de la base</h2><p class="sm muted">Copia de la base de datos de toda la plataforma (personas, generaciones, biblioteca, planes y ajustes). Las capturas, los PDF y los Excel no entran: viven en carpetas aparte.</p>
      <div class="fila-inputs">${N(A, d, 'respaldo_auto_horas', 'Respaldo automático cada (horas)', 'Se hace solo. 0 lo apaga')}${N(A, d, 'respaldos_max', 'Respaldos a conservar', 'Los más viejos se borran solos')}</div>
      <button class="btn k" data-g="resp">Guardar respaldos</button> <button class="btn" id="respaldar">Respaldar ahora</button>
      <div id="listaResp" style="margin-top:14px">${listaRespaldos(resp.items)}</div></div>`,
    bind: raiz => {
      enlazarGrupos(raiz);
      X.$('respaldar').onclick = async () => { try { await X.api('/respaldos', { method: 'POST' }); const r = await X.api('/respaldos'); X.$('listaResp').innerHTML = listaRespaldos(r.items); X.toast('Respaldo hecho.'); } catch (x) { X.toast(x.message, true); } };
    } };
}

async function secSistema() {
  const sis = await X.api('/sistema');
  return { html: `<div class="panel"><h2>Sistema</h2><table class="t" style="margin-top:10px"><tr><th>Dato</th><th>Valor</th></tr>
      <tr><td>Usuarios · generaciones · capturas · matrices</td><td>${sis.conteos.usuario} · ${sis.conteos.campana} · ${sis.conteos.captura} · ${sis.conteos.biblioteca}</td></tr>
      <tr><td>Espacio usado: cargas · Excel · biblioteca</td><td>${sis.uploads_mb} MB · ${sis.exports_mb} MB · ${sis.biblioteca_mb} MB</td></tr>
      <tr><td>Disco libre</td><td>${sis.disco_libre_gb} GB</td></tr>
      <tr><td>Lectura de capturas (OCR local)</td><td>${sis.ocr ? 'Disponible' : '<b>No disponible</b>: el cruce usa solo el PDF y la matriz'}</td></tr>
      <tr><td>Sesión</td><td>Por token en la pestaña, sin cookies</td></tr></table></div>`, bind: () => {} };
}

async function secVerificacion() {
  const d = await X.api('/configuracion'), A = d.ajustes;
  return { html: `<div class="panel"><h2>Verificación</h2><p class="sm muted">Cuánta seguridad exige la plataforma para confirmar sola una dinámica. Más alto = te pregunta más veces.</p>
      <div class="fila-inputs">${N(A, d, 'umbral_seguro', 'Umbral de seguridad', 'Puntaje mínimo')}${N(A, d, 'margen_seguro', 'Ventaja sobre la segunda opción', 'Diferencia mínima')}</div>
      <button class="btn k" data-g="ver">Guardar verificación</button></div>`, bind: enlazarGrupos };
}

async function secTexto() {
  const A = (await X.api('/configuracion')).ajustes;
  return { html: `<div class="panel"><h2>Texto de la dinámica</h2><p class="sm muted" style="margin-bottom:12px">La columna <b>descripcion_folleto</b> arma la dinámica completa, por ejemplo «40% Tarjeta Cencosud En pollo fresco y congelado». Aquí cambias cómo se nombra el medio de pago.</p>
      <div class="field" style="max-width:340px"><label>Nombre del medio de pago</label><input type="text" id="etq" value="${X.esc(A.etiqueta_medio)}" maxlength="40"></div>
      <button class="btn k" id="gtmc">Guardar texto</button></div>`,
    bind: () => { X.$('gtmc').onclick = () => guardar({ etiqueta_medio: X.$('etq').value }); } };
}

async function secColumnas() {
  const d = await X.api('/configuracion'), A = d.ajustes;
  const cols = { jumbo: [...A.columnas_jumbo], metro: [...A.columnas_metro] };
  const colPanel = ch => `<div><h2 class="s" style="text-transform:capitalize">${ch}</h2><div id="cl-${ch}"></div>
    <div style="display:flex;gap:8px;margin-top:10px"><select id="ad-${ch}" style="flex:1"></select><button class="btn sm" id="ag-${ch}">Agregar</button></div>
    <button class="btn sm ghost" id="rs-${ch}" style="margin-top:8px">Restablecer a lo definido</button></div>`;
  return { html: `<div class="panel"><h2>Columnas del Excel</h2><p class="sm muted" style="margin-bottom:14px">Lo que recibe el equipo de Tarjeta en cada cadena. Ordena con las flechas.</p>
      <div class="cols">${colPanel('jumbo')}${colPanel('metro')}</div>
      <button class="btn k" id="gcols" style="margin-top:18px">Guardar columnas</button></div>`,
    bind: () => {
      const pintarCols = ch => {
        X.$('cl-' + ch).innerHTML = cols[ch].map((c, i) => `<div class="colitem"><span>${X.esc(d.columnas_disponibles[c] || c)}</span>
          <button data-u="${ch}:${i}" ${i === 0 ? 'disabled' : ''}>▲</button><button data-d="${ch}:${i}" ${i === cols[ch].length - 1 ? 'disabled' : ''}>▼</button><button data-x="${ch}:${i}">✕</button></div>`).join('');
        const libres = Object.keys(d.columnas_disponibles).filter(c => !cols[ch].includes(c));
        X.$('ad-' + ch).innerHTML = libres.map(c => `<option value="${c}">${X.esc(d.columnas_disponibles[c])}</option>`).join('');
        document.querySelectorAll(`[data-u^="${ch}:"]`).forEach(b => b.onclick = () => { const i = +b.dataset.u.split(':')[1]; [cols[ch][i - 1], cols[ch][i]] = [cols[ch][i], cols[ch][i - 1]]; pintarCols(ch); });
        document.querySelectorAll(`[data-d^="${ch}:"]`).forEach(b => b.onclick = () => { const i = +b.dataset.d.split(':')[1]; [cols[ch][i + 1], cols[ch][i]] = [cols[ch][i], cols[ch][i + 1]]; pintarCols(ch); });
        document.querySelectorAll(`[data-x^="${ch}:"]`).forEach(b => b.onclick = () => { cols[ch].splice(+b.dataset.x.split(':')[1], 1); pintarCols(ch); });
      };
      ['jumbo', 'metro'].forEach(ch => {
        pintarCols(ch);
        X.$('ag-' + ch).onclick = () => { const v = X.$('ad-' + ch).value; if (v) { cols[ch].push(v); pintarCols(ch); } };
        X.$('rs-' + ch).onclick = () => { cols[ch] = [...d.defecto[ch]]; pintarCols(ch); };
      });
      X.$('gcols').onclick = () => guardar({ columnas_jumbo: cols.jumbo, columnas_metro: cols.metro });
    } };
}

async function secRetencion() {
  const d = await X.api('/configuracion'), A = d.ajustes;
  return { html: `<div class="panel"><h2>Retención de archivos</h2><p class="sm muted">Borra del disco las capturas, PDF y Excel de las generaciones de Tarjeta Cencosud con más de cierto tiempo. 0 = no borrar nunca.</p>
      <div class="fila-inputs">${N(A, d, 'retencion_dias', 'Días a conservar', 'Después se borran')}</div>
      <button class="btn k" data-g="ret">Guardar retención</button> <button class="btn" id="purgar">Borrar ahora lo antiguo</button></div>`,
    bind: raiz => {
      enlazarGrupos(raiz);
      X.$('purgar').onclick = async () => {
        if (!confirm('Se borrarán del disco los archivos de las generaciones con más días que los indicados. ¿Continuar?')) return;
        try { const r = await X.api('/configuracion/purgar', { method: 'POST' }); X.toast(`Borradas ${r.generaciones} generaciones y ${r.excels} Excel.`); } catch (x) { X.toast(x.message, true); }
      };
    } };
}

// Los apartados del plan de medios (Jumbo y Metro) viven en plan.js (junto al módulo al que pertenecen).
const secIA = cli => async () => ({ html: '<div id="cfgIA"></div>', bind: raiz => import('./plan.js' + V).then(m => m.panelIA(X, raiz.querySelector('#cfgIA'), cli)) });
const secAprendizaje = cli => async () => ({ html: '<div id="cfgAp"></div>', bind: raiz => import('./plan.js' + V).then(m => m.panelAprendizaje(X, raiz.querySelector('#cfgAp'), cli)) });
const secBackupPlan = async () => ({ html: '<div id="cfgBk"></div>', bind: raiz => import('./plan.js' + V).then(m => m.panelBackup(X, raiz.querySelector('#cfgBk'))) });

// ---------------------------------------------------------------- registro: qué apartados tiene cada configuración
const GENERAL = {
  kick: 'Administración', titulo: 'Configuración <b>general</b>', activo: 'config', base: '#/configuracion', volver: 'Configuración general',
  intro: 'Lo que vale para toda la plataforma y todos los clientes. Lo propio de cada cliente está en su espacio, en «Configuración».',
  apartados: [
    { id: 'seguridad', titulo: 'Seguridad', desc: 'Sesión, bloqueo de cuentas y largo de contraseñas.', icono: 'seguridad', render: secSeguridad },
    { id: 'respaldos', titulo: 'Respaldos de la base', desc: 'Copia automática de personas, generaciones, planes y ajustes.', icono: 'respaldos', render: secRespaldos },
    { id: 'sistema', titulo: 'Sistema', desc: 'Espacio usado, disco libre y estado de la lectura de capturas.', icono: 'sistema', render: secSistema },
  ],
};
const DE_CLIENTE = {
  tarjeta: [
    { id: 'verificacion', titulo: 'Verificación', desc: 'Cuánta seguridad exige para confirmar sola una dinámica.', icono: 'verificacion', render: secVerificacion },
    { id: 'texto', titulo: 'Texto de la dinámica', desc: 'Cómo se nombra el medio de pago en la descripción armada.', icono: 'texto', render: secTexto },
    { id: 'columnas', titulo: 'Columnas del Excel', desc: 'Lo que recibe el equipo en Jumbo y en Metro, y en qué orden.', icono: 'columnas', render: secColumnas },
    { id: 'retencion', titulo: 'Retención de archivos', desc: 'Cuánto se conservan las capturas, los PDF y los Excel.', icono: 'retencion', render: secRetencion },
  ],
  jumbo: dePlanDeMedios('jumbo', 'Jumbo'),
  metro: dePlanDeMedios('metro', 'Metro'),
  easy: dePlanDeMedios('easy', 'Easy').slice(0, 1),      // Easy solo tiene cuadro de materiales: su guía de voz para la IA
};

function dePlanDeMedios(cli, nombre) {
  return [
    { id: 'ia', titulo: 'IA para los copys', desc: `Llave de OpenAI, modelo y guía de voz de ${nombre}.`, icono: 'ia', render: secIA(cli),
      estado: async () => { const d = await X.api('/ia?consultar=false&cliente=' + cli); return d.configurada ? ['ok', 'Llave guardada'] : ['rev', 'Sin llave: copys de muestra']; } },
    { id: 'aprendizaje', titulo: 'Lo que ha aprendido el plan', desc: 'Diagramaciones y copys que el cliente ha dejado; se puede borrar.', icono: 'aprendizaje', render: secAprendizaje(cli),
      estado: async () => { const d = await X.api('/plan-aprendizaje?cliente=' + cli); const n = d.diagramaciones.length + Object.values(d.copys_aprobados).reduce((a, b) => a + b, 0); return ['', n ? 'Aprendiendo' : 'Sin datos todavía']; } },
    { id: 'backup', titulo: 'Backup de los Excel del plan', desc: 'A los cuántos días pasan a la carpeta de backup, sin borrarse.', icono: 'backup', render: secBackupPlan,
      estado: async () => { const d = await X.api('/plan-backup'); return ['', d.dias ? `A los ${d.dias} días` : 'Apagado']; } },
  ];
}

// ---------------------------------------------------------------- pantallas
function entrada(cfg) {
  X.shell(`${X.tit(cfg.kick, cfg.titulo)}
    <p class="muted" style="margin:-8px 0 8px;max-width:46em">${X.esc(cfg.intro)}</p>
    <div class="mods" style="margin-top:18px">${cfg.apartados.map(a => `<a class="mod rise" href="${cfg.base}/${a.id}"><span class="ic"><svg viewBox="0 0 24 24">${ICONOS[a.icono]}</svg></span>
      <b>${X.esc(a.titulo)}</b><span class="d">${X.esc(a.desc)}</span>${a.estado ? `<span class="tag gris" data-estado="${a.id}">…</span>` : ''}</a>`).join('')}</div>`, cfg.activo);
  cfg.apartados.filter(a => a.estado).forEach(async a => {   // el estado de cada tarjeta llega después, sin frenar la pantalla
    const el = document.querySelector(`[data-estado="${a.id}"]`);
    try { const [clase, texto] = await a.estado(); el.className = 'tag ' + (clase || 'gris'); el.textContent = texto; } catch { el?.remove(); }
  });
}

async function apartado(cfg, a) {
  let r;
  try { r = await a.render(); } catch (e) { X.toast(e.message, true); return X.go(cfg.base); }
  X.shell(`<a class="sm" href="${cfg.base}" style="font-weight:700;color:var(--primario-ink);text-decoration:none">← ${X.esc(cfg.volver)}</a>
    <div style="margin-top:14px">${X.tit(cfg.kick, '<b>' + X.esc(a.titulo) + '</b>')}</div><div id="apartado" style="margin-top:6px">${r.html}</div>`, cfg.activo);
  r.bind(X.$('apartado'));
}

function montar(cfg, id) {
  if (!id) return entrada(cfg);
  const a = cfg.apartados.find(x => x.id === id);
  return a ? apartado(cfg, a) : X.go(cfg.base);
}

// Configuración general (perfil Administración): #/configuracion[/apartado]
export function montarGeneral(ctx, h) {
  X = ctx;
  return montar(GENERAL, (h.match(/^#\/configuracion\/(\w+)/) || [])[1]);
}

// Ajustes propios de un cliente: #/ajustes/<cliente>[/apartado]
export function montarCliente(ctx, h, cliente) {
  X = ctx;
  const apartados = DE_CLIENTE[cliente.slug] || [];
  const cfg = { kick: cliente.nombre, titulo: 'Configuración', activo: 'ajustes-' + cliente.slug, base: '#/ajustes/' + cliente.slug,
    volver: 'Configuración de ' + cliente.nombre, intro: `Los ajustes propios de ${cliente.nombre}. Lo que vale para toda la plataforma está en el perfil Administración.`, apartados };
  const m = h.match(/^#\/ajustes\/[\w-]+\/(\w+)/);
  return montar(cfg, m && m[1]);
}

export const clientesConAjustes = () => Object.keys(DE_CLIENTE);
