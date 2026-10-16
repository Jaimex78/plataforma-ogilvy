// Equipo Creativo · PPT con el look. Se carga solo al entrar a #/creativo (import dinámico desde app.js).
// Creativo toma la PPT que Cuentas ya aprobó, sube el look (el fondo diseñado) y baja la PPT con ese fondo detrás de las dinámicas.
let X = null;       // contexto de app.js
let D = null;       // la PPT abierta
const ACTIVO = 'm-creativo';
const cadena = c => (c || '').charAt(0).toUpperCase() + (c || '').slice(1);
const detalleCadenas = p => p.generaciones.map(g => `${cadena(g.cadena)} ${g.dinamicas}`).join(' · ');

export function montar(ctx, h) {
  X = ctx;
  const m = h.match(/^#\/creativo\/(\d+)/);
  return m ? vistaPpt(+m[1]) : vistaLista();
}

async function vistaLista() {
  const items = await X.api('/creativo');
  X.shell(`${X.tit('Equipo Creativo', 'PPT con el <b>look</b>')}
    <div class="hola"><div><b>La PPT ya viene armada por Cuentas</b><span>Abre una, sube el look que diseñaste (el fondo) y descarga la misma PPT con tu fondo detrás de las dinámicas. Los bocetos y los textos quedan adelante, para que los reemplaces por las piezas diseñadas.</span></div></div>
    ${items.length ? `<table class="t"><tr><th>Aprobada</th><th>PPT</th><th>Dinámicas</th><th>Look</th><th></th></tr>
      ${items.map(p => `<tr><td class="xs">${X.fecha(p.aprobado.en, true)}<div class="muted">${X.esc(p.aprobado.por || '')}</div></td><td><b>${X.esc(p.nombre)}</b>${p.aprobado.vigente ? '' : ' <span class="tag rev">Cuentas cambió algo</span>'}</td>
        <td>${X.esc(detalleCadenas(p))}</td><td>${p.look ? '<span class="tag ok">Con look</span>' : '<span class="tag gris">Sin look</span>'}</td>
        <td style="white-space:nowrap"><a class="btn sm ghost" href="#/creativo/${p.id}">Abrir</a></td></tr>`).join('')}</table>`
      : '<p class="muted">Todavía no hay PPT aprobadas. Cuando el Equipo de Cuentas le dé el check a una, aparece aquí.</p>'}`, ACTIVO);
}

async function vistaPpt(id) {
  D = await X.api('/creativo/' + id);
  pintar();
}

function pintar() {
  const a = D.aprobado, vigente = a && a.vigente, look = D.look;
  const v = look ? Math.round(look.ts * 1000) : 0;
  X.shell(`<a class="sm volver" href="#/creativo">← Todas las PPT</a>
    <div style="margin-top:12px">${X.tit('Equipo Creativo · PPT con el look', X.esc(D.nombre))}</div>
    <div class="guia"><h2>1 · La PPT de Cuentas</h2>
      <p>${X.esc(a.por || 'Cuentas')} le dio el check (${X.fecha(a.en, true)}). Trae ${D.dinamicas} dinámica${D.dinamicas === 1 ? '' : 's'} (${X.esc(detalleCadenas(D))}), con la portada, los legales y los bocetos de historia y de post.</p>
      ${vigente ? '' : '<div class="aviso warn" style="margin-top:12px">Cuentas cambió algo después del check. Espera a que lo vuelvan a dar para bajar la PPT con look.</div>'}
      <div class="guia-bot"><a class="btn" id="bajarCuentas" href="/api/creativo/${D.id}/ppt?con_look=0&formatos=historia,post">Descargar la PPT de Cuentas, sin look</a></div></div>
    <div class="guia" style="margin-top:18px"><h2>2 · El look</h2>
      <p>Sube el fondo que diseñaste. Puede ser <b>una imagen</b> (sirve para todas las láminas), <b>dos imágenes</b> (la primera es la portada y la segunda el resto), un <b>PDF</b> o una <b>PPT</b> (la primera página es la portada y la segunda el resto). Se ajusta a 16:9.</p>
      <label class="zona chica" id="zLook"><strong>${look ? 'Cambiar el look' : 'Arrastra aquí el look'}</strong><span class="sm muted">imágenes PNG o JPG, un PDF o una PPT (.pptx), hasta 25 MB cada una</span>
        <input type="file" multiple accept="image/png,image/jpeg,image/webp,.pdf,.pptx"></label>
      ${look ? `<div class="look-fondos"><figure><img data-api-src="/api/creativo/${D.id}/look/portada?v=${v}" alt="Fondo de la portada"><figcaption>Portada</figcaption></figure>
          <figure><img data-api-src="/api/creativo/${D.id}/look/interior?v=${v}" alt="Fondo del interior"><figcaption>Interior</figcaption></figure></div>
        <p class="xs muted" style="margin-top:10px">Subido por ${X.esc(look.por || '')} el ${X.fecha(look.ts, true)} · ${X.esc((look.nombres || []).join(', '))}</p>
        <div class="guia-bot"><button class="btn ghost" id="quitarLook">Quitar el look</button></div>` : ''}</div>
    <div class="guia" style="margin-top:18px"><h2>3 · Descarga la PPT con el look</h2>
      <p>Las dinámicas, los textos y los bocetos quedan delante de tu fondo, como objetos editables en PowerPoint: reemplaza cada boceto por la pieza diseñada.</p>
      <div class="guia-bot"><select id="lookFormatos" aria-label="Qué piezas lleva la PPT"><option value="historia,post">Historias y posts</option><option value="historia">Solo historias (1080x1920)</option><option value="post">Solo posts (1080x1080)</option></select>
        ${look && vigente ? `<a class="btn p" id="bajarLook" href="/api/creativo/${D.id}/ppt?formatos=historia,post">Descargar PPT con el look</a>` : '<button class="btn p" disabled>Descargar PPT con el look</button>'}</div>
      ${look ? '' : '<p class="xs muted" style="margin-top:10px">Primero sube el look en el paso 2.</p>'}</div>`, ACTIVO);
  enlazar();
}

function enlazar() {
  const z = X.$('zLook'), inp = z.querySelector('input');
  const subir = async fs => {
    if (!fs.length) return;
    z.classList.add('sobre'); z.querySelector('strong').textContent = 'Subiendo el look…';
    try {
      const fd = new FormData(); fs.forEach(f => fd.append('archivos', f));
      D = await X.api(`/creativo/${D.id}/look`, { method: 'POST', form: fd });
      X.toast('Listo: el look quedó puesto.'); pintar();
    } catch (e) { X.toast(e.message, true); z.classList.remove('sobre'); z.querySelector('strong').textContent = D.look ? 'Cambiar el look' : 'Arrastra aquí el look'; inp.value = ''; }
  };
  inp.onchange = () => subir([...inp.files]);
  ['dragover', 'dragenter'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', e => subir([...e.dataTransfer.files]));
  const q = X.$('quitarLook');
  if (q) q.onclick = async () => {
    try { D = await X.api(`/creativo/${D.id}/look`, { method: 'DELETE' }); X.toast('Look quitado.'); pintar(); } catch (e) { X.toast(e.message, true); }
  };
  const fmt = X.$('lookFormatos');
  fmt.onchange = () => {
    const l = X.$('bajarLook'); if (l) l.setAttribute('href', `/api/creativo/${D.id}/ppt?formatos=${fmt.value}`);
    X.$('bajarCuentas').setAttribute('href', `/api/creativo/${D.id}/ppt?con_look=0&formatos=${fmt.value}`);
  };
}
