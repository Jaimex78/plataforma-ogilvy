// Equipo Creativo · PPT con el look. Se carga solo al entrar a #/creativo (import dinámico desde app.js).
// Creativo toma la PPT que Cuentas ya aprobó, copia el enlace .json de cada cadena para Illustrator y sube los PNG finales de cada dinámica: con
// ellos la plataforma arma la PPT para el cliente. Aparte, el «look»: un fondo para las cajas, por si quieren volver a verlas así.
let X = null;       // contexto de app.js
let D = null;       // la PPT abierta
let TAB = 'cliente';        // 'cliente' (los PNG finales y la PPT del cliente) o 'look' (el fondo de las cajas)
let SIN_ASIGNAR = [];       // lo último que se subió y la plataforma no supo a qué dinámica o formato pertenece
const ACTIVO = 'm-creativo';
const cadena = c => (c || '').charAt(0).toUpperCase() + (c || '').slice(1);
const detalleCadenas = p => p.generaciones.map(g => `${cadena(g.cadena)} ${g.dinamicas}`).join(' · ');
const FORMATOS = [['historia', 'Historia', '1080x1920'], ['post', 'Post', '1080x1080']];

export function montar(ctx, h) {
  X = ctx;
  const m = h.match(/^#\/creativo\/(\d+)/);
  return m ? vistaPpt(+m[1]) : vistaLista();
}

async function vistaLista() {
  const items = await X.api('/creativo');
  X.shell(`${X.tit('Equipo Creativo', 'PNG finales y <b>PPT del cliente</b>')}
    <ol class="pasos"><li>Abre una PPT aprobada</li><li>Copia el enlace .json</li><li>Sube los PNG finales</li><li>Descarga la PPT del cliente</li></ol>
    ${items.length ? `<div class="t-scroll"><table class="t apila"><tr><th>Aprobada</th><th>PPT</th><th>Dinámicas</th><th>PNG finales</th><th></th></tr>
      ${items.map(p => `<tr><td class="xs">${X.fecha(p.aprobado.en, true)}<div class="muted">${X.esc(p.aprobado.por || '')}</div></td><td><b>${X.esc(p.nombre)}</b>${p.aprobado.vigente ? '' : ' <span class="tag rev">Cuentas cambió algo</span>'}</td>
        <td data-l="Dinámicas">${X.esc(detalleCadenas(p))}</td><td data-l="PNG finales">${p.con_arte ? `<span class="tag ok">${p.con_arte} de ${p.dinamicas}</span>` : '<span class="tag gris">Sin subir</span>'}</td>
        <td class="der" style="white-space:nowrap"><a class="btn sm" href="#/creativo/${p.id}">Abrir y subir PNG</a></td></tr>`).join('')}</table></div>`
      : X.vacio({ icono: 'plan', titulo: 'Todavía no hay PPT aprobadas', texto: 'Cuando el Equipo de Cuentas le dé el check a una, aparece aquí para que subas los PNG finales.', chico: true })}`, ACTIVO);
}

async function vistaPpt(id) {
  D = await X.api('/creativo/' + id);
  SIN_ASIGNAR = [];
  TAB = D.piezas.some(z => z.arte.historia || z.arte.post) || !(D.look || D.piezas.some(z => z.propio)) ? 'cliente' : TAB;
  pintar();
}

const pintarConScroll = () => { const y = scrollY; pintar(); scrollTo(0, y); };
const tituloPieza = z => z.tipo === 'tarjeta_portada' ? 'Portada de la campaña' : z.titulo;

// ---------------------------------------------------------------- la pantalla
function pintar() {
  const a = D.aprobado;
  X.shell(`<a class="sm volver" href="#/creativo">← Todas las PPT</a>
    <div style="margin-top:12px">${X.tit('Equipo Creativo · PNG finales y PPT', X.esc(D.nombre))}</div>
    <div class="guia"><h2>1 · La PPT de Cuentas</h2>
      <p>${X.esc(a.por || 'Cuentas')} le dio el check (${X.fecha(a.en, true)}). Trae ${D.dinamicas} dinámica${D.dinamicas === 1 ? '' : 's'} (${X.esc(detalleCadenas(D))}), con la portada, los legales y los bocetos de historia y de post.</p>
      ${a.vigente ? '' : '<div class="aviso warn" style="margin-top:12px">Cuentas cambió algo después del check. Revisa que tus PNG sigan al día con lo que cambió.</div>'}
      <div class="guia-bot"><a class="btn" id="bajarCuentas" href="/api/creativo/${D.id}/ppt?con_look=0&formatos=historia,post">Descargar la PPT de Cuentas, sin look</a></div></div>
    <div class="guia" style="margin-top:18px"><h2>2 · Los datos para Illustrator</h2>
      <p>Un enlace .json por cadena con los mismos datos del Excel (nomenclatura, producto, descuentos, vigencia, legales y los textos de la pieza). Se actualiza solo si Cuentas corrige algo. Cópialo y conéctalo en Illustrator.</p>
      <div class="enlaces-json">${D.generaciones.map(g => X.enlaceJsonHtml(g.id, cadena(g.cadena))).join('')}</div></div>
    <div class="tabs" style="margin:22px 0 4px"><button data-tab="cliente" class="${TAB === 'cliente' ? 'on' : ''}">PNG finales y PPT del cliente</button>
      <button data-tab="look" class="${TAB === 'look' ? 'on' : ''}">Look de las cajas</button></div>
    ${TAB === 'cliente' ? tabCliente() : tabLook()}`, ACTIVO);
  enlazar();
  if (TAB === 'look' && D.cajas && !D.cajas.listo) vigilar();
}

// ---------------------------------------------------------------- PNG finales y PPT del cliente
const ARTE_OPC = [['portada', 'Portada de la PPT'], ['legales', 'Láminas de legales'], ['divisores', 'Separador de cada cadena'], ['gracias', 'Lámina de cierre'], ['pie', 'Nomenclatura debajo de cada pieza']];

function slot(z, f, etiqueta, medida) {
  const info = z.arte[f];
  return info
    ? `<div class="arte-slot ${f}"><img data-api-src="/api/creativo/${D.id}/piezas/${z.id}/arte/${f}?ancho=${f === 'historia' ? 140 : 180}&v=${Math.round(info.ts * 1000)}" alt="${etiqueta} de ${X.esc(tituloPieza(z))}" title="${X.esc(info.nombre)}">
        <div class="acc"><label class="enlace-chico" style="cursor:pointer">Cambiar<input type="file" hidden accept="image/png,image/jpeg,image/webp" data-arte="${z.id}:${f}"></label>
          <button type="button" class="enlace-chico" data-quitar-arte="${z.id}:${f}">Quitar</button></div></div>`
    : `<label class="arte-slot vacio ${f}" title="${etiqueta} ${medida}"><span>+</span><small>${etiqueta}</small><input type="file" hidden accept="image/png,image/jpeg,image/webp" data-arte="${z.id}:${f}"></label>`;
}

function fila(z, i, total, cad) {
  const excl = D.armado.excluidas.includes(z.id);
  const sube = cad ? `<button type="button" class="mover" data-sube="${cad}:${z.id}" aria-label="Subir" ${i === 0 ? 'disabled' : ''}>↑</button><button type="button" class="mover" data-baja="${cad}:${z.id}" aria-label="Bajar" ${i === total - 1 ? 'disabled' : ''}>↓</button>` : '<span></span><span></span>';
  const falta = !z.arte.historia && !z.arte.post;
  return `<div class="arte-fila ${excl ? 'fuera' : ''}"><div class="orden">${sube}</div>
    <label class="incluir"><input type="checkbox" data-incluir="${z.id}" ${excl ? '' : 'checked'}><span>${excl ? 'No entra' : 'Entra'}</span></label>
    <div class="nom"><b>${X.esc(tituloPieza(z))}</b>${z.nomenclatura ? `<div class="xs muted">${X.esc(z.nomenclatura)}</div>` : ''}${falta && !excl ? '<div class="xs" style="color:var(--naranja-ink)">Sin PNG: no entra a la PPT</div>' : ''}</div>
    ${FORMATOS.map(([f, et, med]) => slot(z, f, et, med)).join('')}</div>`;
}

function tabCliente() {
  const ar = D.armado;
  const portada = D.piezas.find(z => z.tipo === 'tarjeta_portada');
  const porCadena = c => ar.orden[c].map(id => D.piezas.find(z => z.id === id)).filter(Boolean);
  const hay = D.piezas.some(z => z.arte.historia || z.arte.post);
  const con = D.piezas.filter(z => z.tipo === 'tarjeta' && (z.arte.historia || z.arte.post)).length;
  return `<div class="guia" style="margin-top:12px"><h2>3 · Sube los PNG finales</h2>
      <p>Arrastra aquí el arte final de cada dinámica (PNG o JPG). La plataforma asigna cada archivo por su nomenclatura (por ejemplo <b>FAJ-MIJ-260831-066_historia.png</b>) y por su medida: vertical es historia y cuadrado es post. La portada, con «portada» en el nombre. Lo que no sepa asignar te lo dice abajo y lo subes en su lugar.</p>
      <label class="zona chica" id="zArte"><strong>Arrastra aquí los PNG finales</strong><span class="sm muted">Se suben de a pocos; puedes soltar todos juntos. Hasta 25 MB cada uno.</span>
        <input type="file" multiple accept="image/png,image/jpeg,image/webp"></label>
      ${SIN_ASIGNAR.length ? `<div class="aviso warn" style="margin-top:12px"><b>${SIN_ASIGNAR.length} archivo${SIN_ASIGNAR.length === 1 ? '' : 's'} sin asignar:</b><ul style="margin:6px 0 0 18px">${SIN_ASIGNAR.map(s => `<li>${X.esc(s.archivo)}: ${X.esc(s.motivo)}</li>`).join('')}</ul></div>` : ''}</div>
    <div class="guia" style="margin-top:18px"><h2>4 · Arma la PPT para el cliente</h2>
      <p>Aquí decides qué dinámicas entran, en qué orden y cómo se reparten. La PPT lleva solo el arte final: sin capturas, sin bocetos y sin notas. Las dinámicas que no tienen PNG no entran.</p>
      <div class="opc-armado">${ARTE_OPC.map(([k, t]) => `<label><input type="checkbox" data-opc="${k}" ${ar[k] ? 'checked' : ''}> ${t}</label>`).join('')}
        <label>Piezas por lámina <select data-sel="por_lamina">${[1, 2, 3, 4].map(n => `<option value="${n}" ${ar.por_lamina === n ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
        <label>Distribución <select data-sel="distribucion"><option value="por_formato" ${ar.distribucion === 'por_formato' ? 'selected' : ''}>Historias y posts por separado</option><option value="por_dinamica" ${ar.distribucion === 'por_dinamica' ? 'selected' : ''}>Historia y post de cada dinámica juntos</option></select></label></div>
      ${portada ? `<h3 class="hoja-t">Portada de la campaña</h3><div class="arte-lista">${fila(portada, 0, 1, null)}</div>` : ''}
      ${D.generaciones.map(g => { const ps = porCadena(g.cadena); return ps.length ? `<h3 class="hoja-t">${cadena(g.cadena)}</h3><div class="arte-lista">${ps.map((z, i) => fila(z, i, ps.length, g.cadena)).join('')}</div>` : ''; }).join('')}
      <div class="guia-bot" style="margin-top:16px">${hay ? '<a class="btn p" id="bajarCliente" href="/api/creativo/' + D.id + '/ppt-cliente">Descargar la PPT para el cliente</a>' : '<button class="btn p" disabled>Descargar la PPT para el cliente</button>'}</div>
      <p class="xs muted" style="margin-top:10px">${hay ? `${con} de ${D.dinamicas} dinámicas con PNG.` : 'Primero sube al menos un PNG.'} Después de descargarla puedes mover o ajustar lo que quieras en PowerPoint.</p></div>`;
}

// ---------------------------------------------------------------- look de las cajas (guardado)
const version = z => Math.round(((D.look ? D.look.ts : 0) + (z.propio ? z.propio.ts : 0)) * 1000);

function tarjetaPieza(z) {
  const nombre = tituloPieza(z);
  return `<div class="caja-pz" data-z="${z.id}">
    <img data-api-src="/api/creativo/${D.id}/piezas/${z.id}/wireframe.png?formato=historia&ancho=320&v=${version(z)}" alt="Caja de historia: ${X.esc(nombre)}">
    <div class="tit">${X.esc(nombre)}</div>
    <div class="sub">${z.propio ? `Fondo propio: ${X.esc(z.propio.nombre)}` : D.look ? 'Con el fondo general' : 'Sin fondo todavía'}</div>
    <div class="acc"><label class="btn sm ghost" style="cursor:pointer">${z.propio ? 'Cambiar su fondo' : 'Fondo propio'}<input type="file" hidden accept="image/png,image/jpeg,image/webp" data-pz="${z.id}"></label>
      ${z.propio ? `<button type="button" class="btn sm ghost" data-quitar-pz="${z.id}">Quitar</button>` : ''}</div></div>`;
}

function tabLook() {
  const look = D.look, vigente = D.aprobado && D.aprobado.vigente;
  const v = look ? Math.round(look.ts * 1000) : 0;
  const hayFondos = !!look || D.piezas.some(z => z.propio);
  const preparando = D.cajas && !D.cajas.listo;
  return `<div class="guia" style="margin-top:12px"><h2>El fondo de las cajas</h2>
      <p>Si quieres ver las cajas de la PPT de Cuentas con un fondo detrás, súbelo aquí (PNG o JPG): la plataforma lo acomoda a la historia (1080x1920) y al post (1080x1080). Con <b>una imagen</b> sirve para las dos cajas; con <b>dos</b>, la vertical es la historia y la otra el post. Sirve para todas las dinámicas; si una necesita otro fondo, súbelo en su caja. Esto queda guardado por si quieres volver a ello; la PPT para el cliente se arma con tus PNG finales.</p>
      <label class="zona chica" id="zLook"><strong>${look ? 'Cambiar el fondo general' : 'Arrastra aquí el fondo'}</strong><span class="sm muted">PNG o JPG, hasta 25 MB. Puedes subir una o dos imágenes.</span>
        <input type="file" multiple accept="image/png,image/jpeg,image/webp"></label>
      ${look ? `<div class="look-fondos"><figure><img data-api-src="/api/creativo/${D.id}/look/historia?v=${v}" alt="Fondo de la historia"><figcaption>Historia</figcaption></figure>
          <figure><img data-api-src="/api/creativo/${D.id}/look/post?v=${v}" alt="Fondo del post"><figcaption>Post</figcaption></figure></div>
        <p class="xs muted" style="margin-top:10px">Subido por ${X.esc(look.por || '')} el ${X.fecha(look.ts, true)} · ${X.esc((look.nombres || []).join(', '))}</p>
        <div class="guia-bot"><button class="btn ghost" id="quitarLook">Quitar el fondo general</button></div>` : ''}</div>
    <div class="guia" style="margin-top:18px"><h2>Cómo queda cada caja</h2>
      ${preparando ? `<div class="aviso" id="prepara" style="margin-bottom:12px"><span class="spin"></span>&nbsp; Preparando las cajas: <b id="preparaN">${D.cajas.hechas} de ${D.cajas.total}</b>. En un momento quedan listas para ver y descargar.</div>` : ''}
      <p>Así se ve la historia de cada dinámica con su fondo. Cada caja puede tener su propio fondo.</p>
      <div class="cajas">${D.piezas.map(tarjetaPieza).join('')}</div></div>
    <div class="guia" style="margin-top:18px"><h2>Descarga la PPT con el look</h2>
      <p>La PPT es la de Cuentas, sin cambios; solo las cajas llevan el fondo. Los textos y los elementos quedan adelante, como objetos editables en PowerPoint.</p>
      <div class="guia-bot"><select id="lookFormatos" aria-label="Qué piezas lleva la PPT"><option value="historia,post">Historias y posts</option><option value="historia">Solo historias (1080x1920)</option><option value="post">Solo posts (1080x1080)</option></select>
        ${hayFondos && vigente && !preparando ? `<a class="btn p" id="bajarLook" href="/api/creativo/${D.id}/ppt?formatos=historia,post">Descargar PPT con el look</a>` : '<button class="btn p" disabled>Descargar PPT con el look</button>'}</div>
      ${hayFondos ? (preparando ? '<p class="xs muted" style="margin-top:10px">Se habilita cuando terminen de prepararse las cajas.</p>' : '') : '<p class="xs muted" style="margin-top:10px">Primero sube un fondo.</p>'}</div>`;
}

// Mientras se dibujan las cajas en el servidor (una vez, de a una) se mira cada par de segundos cómo van; al terminar se repinta la pantalla.
function vigilar() {
  X.poll(async () => {
    try {
      D = await X.api('/creativo/' + D.id);
      const n = X.$('preparaN');
      if (n && D.cajas) n.textContent = `${D.cajas.hechas} de ${D.cajas.total}`;
      if (!D.cajas || D.cajas.listo) { X.parar(); pintarConScroll(); }
    } catch (e) { X.parar(); X.toast(e.message, true); }
  }, 2000);
}

// ---------------------------------------------------------------- eventos
function zonaArchivos(id, subir) {
  const z = X.$(id); if (!z) return;
  const inp = z.querySelector('input');
  inp.onchange = () => subir([...inp.files]);
  ['dragover', 'dragenter'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', e => subir([...e.dataTransfer.files]));
}

async function guardarArmado(cambio) {
  try { D = await X.api(`/creativo/${D.id}/armado`, { method: 'PUT', body: cambio }); pintarConScroll(); }
  catch (e) { X.toast(e.message, true); }
}

function enlazar() {
  X.pintarEnlaces();
  document.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => { TAB = b.dataset.tab; X.parar(); pintar(); });
  if (TAB === 'cliente') enlazarCliente(); else enlazarLook();
}

function enlazarCliente() {
  // varios PNG a la vez: se mandan de a seis, para no cargar el servidor
  zonaArchivos('zArte', async fs => {
    if (!fs.length) return;
    const z = X.$('zArte'); z.classList.add('sobre');
    const sin = [], asignados = [];
    try {
      for (let i = 0; i < fs.length; i += 6) {
        z.querySelector('strong').textContent = `Subiendo ${Math.min(i + 6, fs.length)} de ${fs.length}…`;
        const fd = new FormData(); fs.slice(i, i + 6).forEach(f => fd.append('archivos', f));
        const r = await X.api(`/creativo/${D.id}/arte`, { method: 'POST', form: fd });
        asignados.push(...r.asignados); sin.push(...r.sin_asignar); D = r.detalle;
      }
      SIN_ASIGNAR = sin;
      X.toast(`${asignados.length} PNG asignado${asignados.length === 1 ? '' : 's'}${sin.length ? ` y ${sin.length} sin asignar` : ''}.`, !asignados.length);
    } catch (e) { X.toast(e.message, true); }
    pintarConScroll();
  });
  document.querySelectorAll('[data-arte]').forEach(i => i.onchange = async () => {
    const f = i.files[0]; if (!f) return;
    const [zid, fm] = i.dataset.arte.split(':');
    try { const fd = new FormData(); fd.append('archivo', f); D = await X.api(`/creativo/${D.id}/piezas/${zid}/arte/${fm}`, { method: 'POST', form: fd }); X.toast('Listo.'); pintarConScroll(); }
    catch (e) { X.toast(e.message, true); i.value = ''; }
  });
  document.querySelectorAll('[data-quitar-arte]').forEach(b => b.onclick = async () => {
    const [zid, fm] = b.dataset.quitarArte.split(':');
    try { D = await X.api(`/creativo/${D.id}/piezas/${zid}/arte/${fm}`, { method: 'DELETE' }); pintarConScroll(); } catch (e) { X.toast(e.message, true); }
  });
  document.querySelectorAll('[data-opc]').forEach(i => i.onchange = () => guardarArmado({ [i.dataset.opc]: i.checked }));
  document.querySelectorAll('[data-sel]').forEach(s => s.onchange = () => guardarArmado({ [s.dataset.sel]: s.dataset.sel === 'por_lamina' ? +s.value : s.value }));
  document.querySelectorAll('[data-incluir]').forEach(i => i.onchange = () => {
    const id = +i.dataset.incluir, fuera = new Set(D.armado.excluidas);
    if (i.checked) fuera.delete(id); else fuera.add(id);
    guardarArmado({ excluidas: [...fuera] });
  });
  const mover = (attr, delta) => document.querySelectorAll(`[${attr}]`).forEach(b => b.onclick = () => {
    const [cad, id] = b.getAttribute(attr).split(':'); const lista = [...D.armado.orden[cad]], i = lista.indexOf(+id), j = i + delta;
    if (j < 0 || j >= lista.length) return;
    [lista[i], lista[j]] = [lista[j], lista[i]];
    guardarArmado({ orden: { ...D.armado.orden, [cad]: lista } });
  });
  mover('data-sube', -1); mover('data-baja', 1);
}

function enlazarLook() {
  const z = X.$('zLook'), inp = z.querySelector('input');
  zonaArchivos('zLook', async fs => {
    if (!fs.length) return;
    z.classList.add('sobre'); z.querySelector('strong').textContent = 'Subiendo el fondo…';
    try {
      const fd = new FormData(); fs.forEach(f => fd.append('archivos', f));
      D = await X.api(`/creativo/${D.id}/look`, { method: 'POST', form: fd });
      X.toast('Listo: el fondo quedó puesto en las cajas.'); pintar();
    } catch (e) { X.toast(e.message, true); z.classList.remove('sobre'); z.querySelector('strong').textContent = D.look ? 'Cambiar el fondo general' : 'Arrastra aquí el fondo'; inp.value = ''; }
  });
  const q = X.$('quitarLook');
  if (q) q.onclick = async () => {
    try { D = await X.api(`/creativo/${D.id}/look`, { method: 'DELETE' }); X.toast('Fondo general quitado.'); pintar(); } catch (e) { X.toast(e.message, true); }
  };
  document.querySelectorAll('[data-pz]').forEach(i => i.onchange = async () => {
    const f = i.files[0]; if (!f) return;
    try {
      const fd = new FormData(); fd.append('archivo', f);
      D = await X.api(`/creativo/${D.id}/piezas/${i.dataset.pz}/look`, { method: 'POST', form: fd });
      X.toast('Listo: esa dinámica tiene su propio fondo.'); pintar();
    } catch (e) { X.toast(e.message, true); i.value = ''; }
  });
  document.querySelectorAll('[data-quitar-pz]').forEach(b => b.onclick = async () => {
    try { D = await X.api(`/creativo/${D.id}/piezas/${b.dataset.quitarPz}/look`, { method: 'DELETE' }); X.toast('Fondo propio quitado.'); pintar(); } catch (e) { X.toast(e.message, true); }
  });
  const fmt = X.$('lookFormatos');
  fmt.onchange = () => {
    const l = X.$('bajarLook'); if (l) l.setAttribute('href', `/api/creativo/${D.id}/ppt?formatos=${fmt.value}`);
  };
}
