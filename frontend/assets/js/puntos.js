// Puntos · cuadro de materiales. Se carga solo al entrar a #/cuadro (cliente Puntos).
// Entra el Excel del cliente; salen la PPT con los wireframes y el .zip con las imágenes de los links.
const V = new URL(import.meta.url).search;   // ?v=<huella de los archivos>: cada despliegue cambia la dirección y nada queda viejo en la caché
let X = null;
const ACTIVO = 'm-cuadro_materiales';
const EST = { procesando: 'Armando', listo: 'Listo', error: 'Con error' };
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
    <ol class="pasos"><li>Sube el Excel del cliente</li><li>Revisa las dinámicas</li><li>Baja la PPT y el .zip</li></ol>
    <label class="zona" id="zCuadro"><strong>Arrastra aquí el Excel del cliente</strong><span class="sm muted">o haz clic para elegirlo (.xlsx)</span><input type="file" accept=".xlsx"></label>
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin:40px 0 12px"><h2 class="s" style="margin:0">Cuadros anteriores</h2></div>
    ${items.length ? `<div class="t-scroll"><table class="t apila"><tr><th>Cuándo</th><th>Excel</th><th>Quién</th><th>Dinámicas</th><th>Imágenes</th><th>Estado</th><th></th></tr>
      ${items.map(c => `<tr><td class="xs">${X.fecha(c.creado_en, true)}</td><td><b>${X.esc(c.nombre)}</b></td><td data-l="Quién">${X.esc(c.autor || '')}</td>
        <td data-l="Dinámicas">${c.resumen ? c.resumen.dinamicas : '—'}</td><td data-l="Imágenes">${c.resumen ? `${c.resumen.descargadas}${c.resumen.fallidas ? ` de ${c.resumen.imagenes}` : ''}` : '—'}</td>
        <td data-l="Estado">${c.estado === 'error' ? `<span class="tag no">Con error</span>` : c.estado === 'procesando' ? `<span class="tag rev">Armando</span>` : 'Listo'}</td>
        <td class="der" style="white-space:nowrap">${c.estado === 'listo' ? `<a class="btn sm ghost" href="/api/puntos/cuadros/${c.id}/ppt">PPT</a> <a class="btn sm ghost" href="/api/puntos/cuadros/${c.id}/zip">.zip</a> ` : ''}<a class="btn sm ghost" href="#/cuadro/${c.id}">Abrir</a></td></tr>`).join('')}</table></div>`
      : '<p class="muted">Todavía no has subido ningún Excel.</p>'}`, ACTIVO);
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

async function vistaCuadro(id) {
  const c = await X.api('/puntos/cuadros/' + id);
  if (c.estado === 'procesando') {
    X.shell(`<a class="sm" href="#/cuadro" style="font-weight:700;color:var(--primario-ink);text-decoration:none">← Cuadros</a>
      <div style="margin-top:14px">${X.tit('Puntos', '<b>' + X.esc(c.nombre) + '</b>')}</div>
      <div class="panel" style="margin-top:22px"><h2 id="cmMsg">${X.esc(c.mensaje || 'Armando…')}</h2>
        <div class="barra" style="margin:14px 0 4px;height:10px"><i id="cmBarra" style="width:${Math.round(c.progreso * 100)}%"></i></div></div>`, ACTIVO);
    X.poll(async () => {
      try {
        const e = await X.api(`/puntos/cuadros/${id}/estado`);
        X.$('cmMsg').textContent = e.mensaje; X.$('cmBarra').style.width = Math.round(e.progreso * 100) + '%';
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
    <p class="muted" style="margin:12px 0 18px">${pl(r.dinamicas, 'dinámica', 'dinámicas')} · ${pl(r.descargadas, 'imagen descargada', 'imágenes descargadas')}${c.mes ? ' · ' + X.esc(c.mes) : ''}</p>
    ${r.fallidas ? `<div class="aviso warn"><b>${pl(r.fallidas, 'imagen no se pudo descargar', 'imágenes no se pudieron descargar')}.</b> Están marcadas abajo con el motivo. El Excel no se modifica: pide el link correcto al cliente y vuelve a subirlo.</div>` : ''}
    <div class="botones" style="margin:6px 0 26px;gap:12px;flex-wrap:wrap">
      <a class="btn p" href="/api/puntos/cuadros/${id}/ppt">Descargar la PPT</a>
      <a class="btn" href="/api/puntos/cuadros/${id}/zip">Descargar las imágenes (.zip)</a></div>
    ${c.dinamicas.map(d => tarjeta(id, d)).join('')}`, ACTIVO);
}
