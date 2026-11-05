// Puntos · cuadro de materiales. Se carga solo al entrar a #/cuadro (cliente Puntos).
// Entra el Excel del cliente, se pregunta si lleva KV (fondos limpios, en un .zip o en varias imágenes), se confirma a qué pieza va cada uno y salen la PPT con los wireframes y el .zip con las imágenes de los links.
const V = new URL(import.meta.url).search;   // ?v=<huella de los archivos>: cada despliegue cambia la dirección y nada queda viejo en la caché
let X = null;
const ACTIVO = 'm-cuadro_materiales';
const KV_MB = 25, ZIP_MB = 100;
const mb = b => (b / 1048576).toFixed(b < 10485760 ? 1 : 0).replace('.', ',') + ' MB';
const pl = (n, uno, otros) => `${n} ${n === 1 ? uno : otros}`;

export function montar(ctx, h) {
  X = ctx;
  const m = h.match(/^#\/cuadro\/(\d+)/);
  return m ? vistaCuadro(+m[1]) : vistaLista();
}

// ---------------------------------------------------------------- lista y subida
async function vistaLista() {
  const items = await X.api('/puntos/cuadros');
  X.shell(`${X.tit('Puntos', 'Cuadro de <b>materiales</b>')}
    <ol class="pasos"><li>Sube el Excel del cliente</li><li>Elige si lleva KV</li><li>Revisa las dinámicas</li><li>Baja la PPT y el .zip</li></ol>
    <label class="zona" id="zCuadro"><strong>Arrastra aquí el Excel del cliente</strong><span class="sm muted">o haz clic para elegirlo (.xlsx)</span><input type="file" accept=".xlsx"></label>
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin:40px 0 12px"><h2 class="s" style="margin:0">Cuadros anteriores</h2></div>
    ${items.length ? `<div class="t-scroll"><table class="t apila"><tr><th>Cuándo</th><th>Excel</th><th>Quién</th><th>Dinámicas</th><th>Imágenes</th><th>Estado</th><th></th></tr>
      ${items.map(c => `<tr><td class="xs">${X.fecha(c.creado_en, true)}</td><td><b>${X.esc(c.nombre)}</b>${c.estado === 'listo' ? `<div class="xs muted">${c.kv ? (c.solo_plantilla ? 'Con la plantilla' : 'Con KV') : 'Sin KV'}</div>` : ''}</td><td data-l="Quién">${X.esc(c.autor || '')}</td>
        <td data-l="Dinámicas">${c.resumen ? c.resumen.dinamicas : '—'}</td><td data-l="Imágenes">${c.resumen ? `${c.resumen.descargadas}${c.resumen.fallidas ? ` de ${c.resumen.imagenes}` : ''}` : '—'}</td>
        <td data-l="Estado">${c.estado === 'error' ? `<span class="tag no">Con error</span>` : c.estado === 'procesando' ? `<span class="tag rev">Armando</span>` : c.estado === 'kv' ? `<span class="tag rev">Falta el KV</span>` : c.estado === 'asignar' ? `<span class="tag rev">Falta asignar los KV</span>` : 'Listo'}</td>
        <td class="der" style="white-space:nowrap">${c.estado === 'listo' ? `<a class="btn sm ghost" href="/api/puntos/cuadros/${c.id}/ppt">PPT</a> <a class="btn sm ghost" href="/api/puntos/cuadros/${c.id}/zip">.zip</a> ` : ''}<a class="btn sm ghost" href="#/cuadro/${c.id}">Abrir</a></td></tr>`).join('')}</table></div>`
      : X.vacio({ icono: 'subir', titulo: 'Todavía no has subido ningún Excel', texto: 'Sube el Excel del cliente y la plataforma arma el cuadro de materiales, con la PPT de wireframes y el .zip de imágenes.', accion: { texto: 'Subir el Excel', clic: '#zCuadro' }, chico: true })}`, ACTIVO);
  const z = X.$('zCuadro'), inp = z.querySelector('input');
  const subir = async f => {
    if (!f) return;
    if (!/\.xlsx$/i.test(f.name)) return X.toast('Sube el Excel en formato .xlsx. Si es un .xls antiguo, ábrelo en Excel y guárdalo como .xlsx.', true);
    z.classList.add('sobre'); z.querySelector('strong').textContent = 'Leyendo el Excel…';
    try {
      const fd = new FormData(); fd.append('archivo', f);
      const r = await X.api('/puntos/cuadros', { method: 'POST', form: fd });
      X.go('#/cuadro/' + r.id);
    } catch (e) { X.toast(e.message, true); z.classList.remove('sobre'); z.querySelector('strong').textContent = 'Arrastra aquí el Excel del cliente'; inp.value = ''; }
  };
  inp.onchange = () => subir(inp.files[0]);
  ['dragover', 'dragenter'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', e => subir(e.dataTransfer.files[0]));
}

// ---------------------------------------------------------------- un cuadro
const imagen = (id, d, i) => i.ok
  ? `<figure class="cm-img"><img data-api-src="/api/puntos/cuadros/${id}/miniatura/${d.n}/${i.orden}" alt=""><figcaption><b>${i.orden}</b> ${X.esc(i.archivo.replace(/^\d+ /, ''))}</figcaption></figure>`
  : `<figure class="cm-img mal"><div class="cm-falla">No se pudo descargar</div><figcaption><b>${i.orden}</b> ${X.esc(i.error)}</figcaption></figure>`;

// Un aviso que repiten varios KV sale una sola vez, con los nombres juntos («Todos los KV: ...»).
function avisosAgrupados(kvs) {
  const grupos = {};
  kvs.forEach(k => k.avisos.forEach(a => (grupos[a] ||= []).push(k.nombre)));
  return Object.entries(grupos).map(([a, ns]) => `${ns.length === kvs.length && ns.length > 1 ? 'Todos los KV' : ns.length > 3 ? `${ns.slice(0, 2).join(', ')} y ${ns.length - 2} más` : ns.join(', ')}: ${a}`);
}

const minuscula = t => t.replace(/^./, m => m.toLowerCase());

// «con la plantilla Mi Promo» si todo el fondo es la plantilla; «con KV» si hay alguno de la persona; «sin KV» si no hay ninguno.
const etiquetaKV = c => !c.con_kv ? 'sin KV' : c.solo_plantilla ? 'con la plantilla Mi Promo' : 'con KV';

// «Portada, 01 a 06, Cierre»: tres números seguidos o más se juntan en un rango.
function sitios(l) {
  const num = x => /^\d+$/.test(x), out = [];
  for (let i = 0; i < l.length; i++) {
    let j = i;
    if (num(l[i])) while (j + 1 < l.length && num(l[j + 1]) && +l[j + 1] === +l[j] + 1) j++;
    if (j - i >= 2) { out.push(`${l[i]} a ${l[j]}`); i = j; } else out.push(l[i]);
  }
  return out.join(', ');
}

// Los KV que de verdad se usaron, cada uno con las piezas en que va.
function kvUsados(id, c) {
  if (!c.con_kv || !c.asignacion) return '';
  const donde = {};
  const poner = (kid, texto) => { if (kid != null) (donde[kid] ||= []).push(texto); };
  poner(c.asignacion.portada, 'Portada');
  Object.entries(c.asignacion.dinamicas).forEach(([n, kid]) => poner(kid, String(n).padStart(2, '0')));
  poner(c.asignacion.cierre, 'Cierre');
  const usados = [...(c.plantilla && donde[c.plantilla.id] ? [c.plantilla] : []), ...c.kvs.filter(k => donde[k.id])];     // la plantilla (id 0) también cuenta
  return `<div class="cm-kv-usados">${usados.map(k => `<div class="cm-kv-usado"><img data-api-src="/api/puntos/cuadros/${id}/kv/${k.id}" alt=""><div><b>${X.esc(k.nombre)}</b><div class="xs muted">${k.ancho} x ${k.alto} px · va en: ${sitios(donde[k.id])}</div></div></div>`).join('')}</div>
    ${avisosAgrupados(usados).map(a => `<div class="aviso warn">${X.esc(a)}</div>`).join('')}`;
}

function tarjeta(id, d) {
  const dto = d.porcentaje ? `${d.hasta ? 'Hasta ' : ''}${d.porcentaje}% dto` : 'Sin porcentaje';
  return `<article class="cm-din panel">
    <div class="cm-cab"><span class="cm-n">${String(d.n).padStart(2, '0')}</span><div><b>${X.esc(d.sector)}${d.seccion && d.seccion !== d.sector ? ' · ' + X.esc(d.seccion) : ''}</b>
      <div class="xs muted">${X.esc(d.vigencia)}</div></div><span class="tag ${d.porcentaje ? 'ok' : 'rev'}">${X.esc(dto)}</span></div>
    <p class="cm-prod">${X.esc(d.productos || d.descripcion)}</p>
    ${d.avisos.length ? `<div class="aviso warn">${d.avisos.map(a => X.esc(a)).join(' ')} <span class="xs muted">(fila ${d.fila} del Excel)</span></div>` : ''}
    <div class="cm-imgs">${d.imagenes.map(i => imagen(id, d, i)).join('') || '<span class="muted sm">Sin imágenes.</span>'}</div>
    <details class="cm-leg"><summary>Legales</summary><p class="xs muted">${X.esc(d.legales || 'Vacío en el Excel.')}</p></details>
  </article>`;
}

// ---------------------------------------------------------------- la pregunta del KV
const cabecera = c => `<a class="sm" href="#/cuadro" style="font-weight:700;color:var(--primario-ink);text-decoration:none">← Cuadros</a>
    <div style="margin-top:14px">${X.tit('Puntos', '<b>' + X.esc(c.nombre) + '</b>')}</div>`;

function vistaKV(c) {
  const l = c.lectura || { dinamicas: 0, imagenes: 0, mes: '' };
  X.shell(`${cabecera(c)}
    <p class="muted" style="margin:12px 0 18px">Leí ${pl(l.dinamicas, 'dinámica', 'dinámicas')} y ${pl(l.imagenes, 'link de imagen', 'links de imágenes')}${l.mes ? ' de ' + X.esc(l.mes) : ''}.</p>
    <div class="panel cm-kvq">
      <h2 style="margin:0 0 6px">¿Con qué KV armamos el cuadro?</h2>
      <p class="sm muted" style="margin:0 0 18px">El KV es el fondo que va detrás de cada bodegón de la PPT. El descuento, los productos, el podio y los textos los dibuja la plataforma encima.</p>
      ${c.plantilla ? `<section class="cm-plantilla" aria-labelledby="kvPlTit">
        <div class="cm-pl-vistas">
          <figure><img data-api-src="/api/puntos/plantilla/piezas" alt="La plantilla en una pieza"><figcaption>Piezas</figcaption></figure>
          <figure><img data-api-src="/api/puntos/plantilla/portada" alt="La plantilla en la portada"><figcaption>Portada</figcaption></figure>
        </div>
        <div class="cm-pl-texto">
          <span class="tag ok">Recomendada</span>
          <h3 id="kvPlTit">${X.esc(c.plantilla.nombre)}</h3>
          <p class="sm muted">El fondo limpio de Mi Promo, igual al de las piezas del equipo. Sirve para cualquier dinámica. El cierre lleva el fondo de siempre.</p>
          <div class="cm-pl-acciones"><button type="button" class="btn p" id="kvPlantilla">Usar la plantilla</button><a class="cm-pl-bajar" href="/api/puntos/plantillas">Bajar las plantillas (.zip)</a></div>
        </div>
      </section>
      <div class="cm-o"><span>o</span></div>` : ''}
      <h3 class="cm-kv-sub">Sube tus KV limpios</h3>
      <p class="sm muted" style="margin:0 0 6px">Si tienes un <b>KV limpio</b>, súbelo: solo el fondo, sin textos, descuento, productos ni podio. Lo ideal es de 1080 x 565 px.</p>
      <p class="sm muted" style="margin:0 0 16px">Puede ser un solo KV para todas las piezas, o uno por pieza en un .zip o en varias imágenes. Si un archivo se llama «Portada» o «Cierre», va a esa pieza. ${c.plantilla ? 'Las piezas que queden sin KV llevan la plantilla.' : 'Las piezas que queden sin KV llevan el fondo liso de siempre.'}</p>
      <label class="zona chica" id="zKV"><strong>Arrastra aquí los KV</strong><span class="sm muted">o haz clic para elegirlos (.zip o imágenes .jpg, .png, .webp)</span><input type="file" multiple accept=".zip,.jpg,.jpeg,.png,.webp,application/zip,image/jpeg,image/png,image/webp"></label>
      <ul class="cm-kv-lista" id="kvLista" hidden></ul>
      <div class="botones" style="margin-top:18px"><button type="button" class="btn p" id="kvCon" disabled>Subir los KV</button></div>
      <div class="cm-o"><span>o</span></div>
      <div class="cm-sin"><div><b>Sin KV</b><div class="sm muted">La PPT sale con el fondo liso de siempre.</div></div><button type="button" class="btn" id="kvSin">Armar sin KV</button></div>
    </div>`, ACTIVO);
  const z = X.$('zKV'), inp = z.querySelector('input'), lista = X.$('kvLista'), con = X.$('kvCon'), sin = X.$('kvSin'), plant = X.$('kvPlantilla');
  let archivos = [];
  const pintar = () => {
    lista.hidden = !archivos.length;
    lista.innerHTML = archivos.map((f, i) => `<li><span class="cm-kv-nom">${X.esc(f.name)}</span><span class="xs muted">${mb(f.size)}</span><button type="button" class="btn sm ghost" data-quitar="${i}">Quitar</button></li>`).join('');
    lista.querySelectorAll('[data-quitar]').forEach(b => b.onclick = () => { archivos.splice(+b.dataset.quitar, 1); pintar(); });
    con.disabled = !archivos.length;
    con.textContent = archivos.length > 1 ? `Subir los ${archivos.length} archivos` : 'Subir el KV';
  };
  const agregar = fs => {
    for (const f of [...fs]) {
      const zip = /\.zip$/i.test(f.name);
      if (!zip && !/\.(jpe?g|png|webp)$/i.test(f.name)) { X.toast(`«${f.name}» no sirve: sube un .zip o imágenes .jpg, .png o .webp.`, true); continue; }
      if (f.size > (zip ? ZIP_MB : KV_MB) * 1048576) { X.toast(`«${f.name}» pesa ${mb(f.size)}. El máximo es ${zip ? ZIP_MB : KV_MB} MB.`, true); continue; }
      if (!archivos.some(a => a.name === f.name && a.size === f.size)) archivos.push(f);
    }
    inp.value = ''; pintar();
  };
  const enviar = async (fd, alAcabar) => {
    con.disabled = sin.disabled = true;
    if (plant) plant.disabled = true;
    try { alAcabar(await X.api(`/puntos/cuadros/${c.id}/kv`, { method: 'POST', form: fd })); }
    catch (e) { X.toast(e.message, true); sin.disabled = false; con.disabled = !archivos.length; if (plant) plant.disabled = false; }
  };
  inp.onchange = () => agregar(inp.files);
  ['dragover', 'dragenter'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', e => agregar(e.dataTransfer.files));
  con.onclick = () => { const fd = new FormData(); archivos.forEach(f => fd.append('kv', f)); enviar(fd, r => vistaAsignar(r)); };
  sin.onclick = () => { const fd = new FormData(); fd.append('sin_kv', '1'); enviar(fd, () => vistaCuadro(c.id)); };
  if (plant) plant.onclick = () => { const fd = new FormData(); fd.append('plantilla', '1'); enviar(fd, () => vistaCuadro(c.id)); };
}

// ---------------------------------------------------------------- a qué pieza va cada KV
const etiquetaDe = d => `${String(d.n).padStart(2, '0')} · ${d.sector}${d.seccion && d.seccion !== d.sector ? ' · ' + d.seccion : ''}`;

function vistaAsignar(c) {
  const kvs = c.kvs, asg = c.asignacion || { portada: null, cierre: null, dinamicas: {} }, lista = (c.lectura && c.lectura.lista) || [];
  const avisos = [...(c.avisos_kv || []), ...avisosAgrupados(kvs)];
  const pla = c.plantilla;                                // la plantilla de la plataforma: un KV más (id 0), pero no vale para el cierre
  const opciones = (sel, clave) => `<option value="">Sin KV (fondo liso)</option>${pla && clave !== 'cierre' ? `<option value="${pla.id}"${sel === pla.id ? ' selected' : ''}>${X.esc(pla.nombre)}</option>` : ''}${kvs.map(k => `<option value="${k.id}"${sel === k.id ? ' selected' : ''}>${X.esc(k.nombre)}</option>`).join('')}`;
  const fila = (clave, nombre, detalle, sel) => `<tr><td><b>${X.esc(nombre)}</b>${detalle ? `<div class="xs muted">${X.esc(detalle)}</div>` : ''}</td>
    <td data-l="KV"><select data-destino="${clave}" aria-label="KV de ${X.esc(nombre)}">${opciones(sel, clave)}</select></td></tr>`;
  X.shell(`${cabecera(c)}
    <p class="muted" style="margin:12px 0 18px">${pl(kvs.length, 'KV subido', 'KV subidos')}. Revisa a qué pieza va cada uno y confirma.</p>
    ${avisos.length ? `<div class="aviso warn">${avisos.map(a => `<div>${X.esc(a)}</div>`).join('')}</div>` : ''}
    <div class="cm-kvs">${kvs.map(k => `<figure class="cm-img"><img data-api-src="/api/puntos/cuadros/${c.id}/kv/${k.id}" alt=""><figcaption><b>${k.id}</b> ${X.esc(k.nombre)} <span class="xs muted">${k.ancho} x ${k.alto}</span></figcaption></figure>`).join('')}
      ${pla ? `<figure class="cm-img cm-img-pl"><img data-api-src="/api/puntos/cuadros/${c.id}/kv/${pla.id}" alt=""><figcaption>${X.esc(pla.nombre)} <span class="xs muted">de la plataforma</span></figcaption></figure>` : ''}</div>
    <div class="panel cm-asig"><div class="t-scroll"><table class="t apila"><tr><th>Pieza</th><th>KV de fondo</th></tr>
      ${fila('portada', 'Portada', 'La portada con los productos de todos los links', asg.portada)}
      ${lista.map(d => fila(d.n, etiquetaDe(d), d.productos, asg.dinamicas[String(d.n)] ?? null)).join('')}
      ${fila('cierre', 'Cierre', 'No lleva productos: solo lleva KV si eliges uno', asg.cierre)}</table></div>
      <p class="xs muted" style="margin:12px 0 0">Un mismo KV puede ir en varias piezas. ${pla ? `La ${X.esc(minuscula(pla.nombre))} sirve para la portada y las dinámicas, no para el cierre. ` : ''}Lo que quede en «Sin KV» lleva el fondo liso de siempre.</p></div>
    <div class="botones" style="margin-top:6px"><button type="button" class="btn p" id="kvArmar">Armar el cuadro</button><button type="button" class="btn" id="kvCambiar">Cambiar los KV</button><button type="button" class="btn ghost" id="kvSin">Sin KV</button></div>`, ACTIVO);
  const botones = ['kvArmar', 'kvCambiar', 'kvSin'].map(x => X.$(x));
  const bloquear = f => async () => { botones.forEach(b => b.disabled = true); try { await f(); } catch (e) { X.toast(e.message, true); botones.forEach(b => b.disabled = false); } };
  X.$('kvArmar').onclick = bloquear(async () => {
    const v = clave => { const x = document.querySelector(`[data-destino="${clave}"]`).value; return x ? +x : null; };
    const dinamicas = Object.fromEntries(lista.map(d => [String(d.n), v(d.n)]));
    await X.api(`/puntos/cuadros/${c.id}/kv/asignar`, { method: 'POST', body: { portada: v('portada'), cierre: v('cierre'), dinamicas } });
    vistaCuadro(c.id);
  });
  X.$('kvCambiar').onclick = () => vistaKV(c);
  X.$('kvSin').onclick = bloquear(async () => { const fd = new FormData(); fd.append('sin_kv', '1'); await X.api(`/puntos/cuadros/${c.id}/kv`, { method: 'POST', form: fd }); vistaCuadro(c.id); });
}

// ---------------------------------------------------------------- un cuadro
async function vistaCuadro(id) {
  const c = await X.api('/puntos/cuadros/' + id);
  if (c.estado === 'kv') return vistaKV(c);
  if (c.estado === 'asignar') return vistaAsignar(c);
  if (c.estado === 'procesando') {
    X.shell(`<a class="sm" href="#/cuadro" style="font-weight:700;color:var(--primario-ink);text-decoration:none">← Cuadros</a>
      <div style="margin-top:14px">${X.tit('Puntos', '<b>' + X.esc(c.nombre) + '</b>')}</div>
      <div class="panel" style="margin-top:22px"><h2 id="cmMsg">${X.esc(c.mensaje || 'Armando…')}</h2>
        <div class="barra" style="margin:14px 0 4px;height:10px"><i id="cmBarra" style="width:${Math.round(c.progreso * 100)}%"></i></div>
        <p class="sm muted" style="margin:6px 0 0"><span id="cmPct">${Math.round(c.progreso * 100)} %</span> · Puedes dejar esta pantalla abierta o volver después: el cuadro sigue armándose.</p></div>`, ACTIVO);
    X.poll(async () => {
      try {
        const e = await X.api(`/puntos/cuadros/${id}/estado`);
        X.$('cmMsg').textContent = e.mensaje; X.$('cmBarra').style.width = Math.round(e.progreso * 100) + '%'; X.$('cmPct').textContent = Math.round(e.progreso * 100) + ' %';
        if (e.estado !== 'procesando') { X.parar(); vistaCuadro(id); }
      } catch { /* sigue intentando */ }
    }, 1200);
    return;
  }
  if (c.estado === 'error') {
    X.shell(`<a class="sm" href="#/cuadro" style="font-weight:700;color:var(--primario-ink);text-decoration:none">← Cuadros</a>
      <div style="margin-top:14px">${X.tit('Puntos', '<b>' + X.esc(c.nombre) + '</b>')}</div>
      <div class="aviso warn" style="margin-top:22px"><b>No se pudo armar.</b> ${X.esc(c.mensaje)}</div>`, ACTIVO);
    return;
  }
  const r = c.resumen;
  X.shell(`<a class="sm" href="#/cuadro" style="font-weight:700;color:var(--primario-ink);text-decoration:none">← Cuadros</a>
    <div style="margin-top:14px">${X.tit('Puntos', '<b>' + X.esc(c.nombre) + '</b>')}</div>
    <p class="muted" style="margin:12px 0 18px">${pl(r.dinamicas, 'dinámica', 'dinámicas')} · ${pl(r.descargadas, 'imagen descargada', 'imágenes descargadas')}${c.mes ? ' · ' + X.esc(c.mes) : ''} · ${etiquetaKV(c)}</p>
    ${kvUsados(id, c)}
    ${r.fallidas ? `<div class="aviso warn"><b>${pl(r.fallidas, 'imagen no se pudo descargar', 'imágenes no se pudieron descargar')}.</b> Están marcadas abajo con el motivo. El Excel no se modifica: pide el link correcto al cliente y vuelve a subirlo.</div>` : ''}
    <div class="botones" style="margin:6px 0 26px;gap:12px;flex-wrap:wrap">
      <a class="btn p" href="/api/puntos/cuadros/${id}/ppt">Descargar la PPT</a>
      <a class="btn" href="/api/puntos/cuadros/${id}/zip">Descargar las imágenes (.zip)</a></div>
    ${c.dinamicas.map(d => tarjeta(id, d)).join('')}`, ACTIVO);
}
