// Equipo Creativo · PPT con el look. Se carga solo al entrar a #/creativo (import dinámico desde app.js).
// Creativo toma la PPT que Cuentas ya aprobó y le pone el fondo a las cajas (cada historia y cada post): sube una imagen y la plataforma la
// acomoda detrás de los elementos de la dinámica. También copia el enlace .json de cada cadena para conectarlo con Illustrator.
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
    <div class="hola"><div><b>La PPT ya viene armada por Cuentas</b><span>Abre una, sube el fondo que diseñaste para las cajas (cada historia y cada post) y la plataforma lo acomoda detrás de los elementos de la dinámica. Aquí también copias el enlace .json de cada cadena para conectarlo con Illustrator.</span></div></div>
    ${items.length ? `<table class="t"><tr><th>Aprobada</th><th>PPT</th><th>Dinámicas</th><th>Fondos</th><th></th></tr>
      ${items.map(p => `<tr><td class="xs">${X.fecha(p.aprobado.en, true)}<div class="muted">${X.esc(p.aprobado.por || '')}</div></td><td><b>${X.esc(p.nombre)}</b>${p.aprobado.vigente ? '' : ' <span class="tag rev">Cuentas cambió algo</span>'}</td>
        <td>${X.esc(detalleCadenas(p))}</td><td>${p.con_fondos ? '<span class="tag ok">Con fondo</span>' : '<span class="tag gris">Sin fondo</span>'}</td>
        <td style="white-space:nowrap"><a class="btn sm ghost" href="#/creativo/${p.id}">Abrir</a></td></tr>`).join('')}</table>`
      : '<p class="muted">Todavía no hay PPT aprobadas. Cuando el Equipo de Cuentas le dé el check a una, aparece aquí.</p>'}`, ACTIVO);
}

async function vistaPpt(id) {
  D = await X.api('/creativo/' + id);
  pintar();
}

const version = z => Math.round(((D.look ? D.look.ts : 0) + (z.propio ? z.propio.ts : 0)) * 1000);

function tarjetaPieza(z) {
  const nombre = z.tipo === 'tarjeta_portada' ? 'Portada de la campaña' : z.titulo;
  return `<div class="caja-pz" data-z="${z.id}">
    <img data-api-src="/api/creativo/${D.id}/piezas/${z.id}/wireframe.png?formato=historia&ancho=320&v=${version(z)}" alt="Caja de historia: ${X.esc(nombre)}">
    <div class="tit">${X.esc(nombre)}</div>
    <div class="sub">${z.propio ? `Fondo propio: ${X.esc(z.propio.nombre)}` : D.look ? 'Con el fondo general' : 'Sin fondo todavía'}</div>
    <div class="acc"><label class="btn sm ghost" style="cursor:pointer">${z.propio ? 'Cambiar su fondo' : 'Fondo propio'}<input type="file" hidden accept="image/png,image/jpeg,image/webp" data-pz="${z.id}"></label>
      ${z.propio ? `<button type="button" class="btn sm ghost" data-quitar-pz="${z.id}">Quitar</button>` : ''}</div></div>`;
}

function pintar() {
  const a = D.aprobado, vigente = a && a.vigente, look = D.look;
  const v = look ? Math.round(look.ts * 1000) : 0;
  const hayFondos = !!look || D.piezas.some(z => z.propio);
  const preparando = D.cajas && !D.cajas.listo;
  X.shell(`<a class="sm volver" href="#/creativo">← Todas las PPT</a>
    <div style="margin-top:12px">${X.tit('Equipo Creativo · PPT con el look', X.esc(D.nombre))}</div>
    <div class="guia"><h2>1 · La PPT de Cuentas</h2>
      <p>${X.esc(a.por || 'Cuentas')} le dio el check (${X.fecha(a.en, true)}). Trae ${D.dinamicas} dinámica${D.dinamicas === 1 ? '' : 's'} (${X.esc(detalleCadenas(D))}), con la portada, los legales y los bocetos de historia y de post.</p>
      ${vigente ? '' : '<div class="aviso warn" style="margin-top:12px">Cuentas cambió algo después del check. Espera a que lo vuelvan a dar para bajar la PPT con look.</div>'}
      <div class="guia-bot"><a class="btn" id="bajarCuentas" href="/api/creativo/${D.id}/ppt?con_look=0&formatos=historia,post">Descargar la PPT de Cuentas, sin look</a></div></div>
    <div class="guia" style="margin-top:18px"><h2>2 · Los datos para Illustrator</h2>
      <p>Un enlace .json por cadena con los mismos datos del Excel (nomenclatura, producto, descuentos, vigencia, legales y los textos de la pieza). Se actualiza solo si Cuentas corrige algo. Cópialo y conéctalo en Illustrator.</p>
      <div class="enlaces-json">${D.generaciones.map(g => X.enlaceJsonHtml(g.id, cadena(g.cadena))).join('')}</div></div>
    <div class="guia" style="margin-top:18px"><h2>3 · El fondo de las cajas</h2>
      <p>Sube el fondo (PNG o JPG) y la plataforma lo acomoda detrás de la dinámica, en la historia (1080x1920) y en el post (1080x1080). Con <b>una imagen</b> sirve para las dos cajas; con <b>dos</b>, la vertical es la historia y la otra el post. Sirve para todas las dinámicas; si una necesita otro fondo, súbelo en su caja, más abajo.</p>
      <label class="zona chica" id="zLook"><strong>${look ? 'Cambiar el fondo general' : 'Arrastra aquí el fondo'}</strong><span class="sm muted">PNG o JPG, hasta 25 MB. Puedes subir una o dos imágenes.</span>
        <input type="file" multiple accept="image/png,image/jpeg,image/webp"></label>
      ${look ? `<div class="look-fondos"><figure><img data-api-src="/api/creativo/${D.id}/look/historia?v=${v}" alt="Fondo de la historia"><figcaption>Historia</figcaption></figure>
          <figure><img data-api-src="/api/creativo/${D.id}/look/post?v=${v}" alt="Fondo del post"><figcaption>Post</figcaption></figure></div>
        <p class="xs muted" style="margin-top:10px">Subido por ${X.esc(look.por || '')} el ${X.fecha(look.ts, true)} · ${X.esc((look.nombres || []).join(', '))}</p>
        <div class="guia-bot"><button class="btn ghost" id="quitarLook">Quitar el fondo general</button></div>` : ''}</div>
    <div class="guia" style="margin-top:18px"><h2>4 · Cómo queda cada caja</h2>
      ${preparando ? `<div class="aviso" id="prepara" style="margin-bottom:12px"><span class="spin"></span>&nbsp; Preparando las cajas: <b id="preparaN">${D.cajas.hechas} de ${D.cajas.total}</b>. En un momento quedan listas para ver y descargar.</div>` : ''}
      <p>Así se ve la historia de cada dinámica con su fondo. Para ver el post, descarga la PPT. Cada caja puede tener su propio fondo.</p>
      <div class="cajas">${D.piezas.map(tarjetaPieza).join('')}</div></div>
    <div class="guia" style="margin-top:18px"><h2>5 · Descarga la PPT con el look</h2>
      <p>La PPT es la de Cuentas, sin cambios; solo las cajas llevan tu fondo. Los textos y los elementos quedan adelante, como objetos editables en PowerPoint.</p>
      <div class="guia-bot"><select id="lookFormatos" aria-label="Qué piezas lleva la PPT"><option value="historia,post">Historias y posts</option><option value="historia">Solo historias (1080x1920)</option><option value="post">Solo posts (1080x1080)</option></select>
        ${hayFondos && vigente && !preparando ? `<a class="btn p" id="bajarLook" href="/api/creativo/${D.id}/ppt?formatos=historia,post">Descargar PPT con el look</a>` : '<button class="btn p" disabled>Descargar PPT con el look</button>'}</div>
      ${hayFondos ? (preparando ? '<p class="xs muted" style="margin-top:10px">Se habilita cuando terminen de prepararse las cajas.</p>' : '') : '<p class="xs muted" style="margin-top:10px">Primero sube un fondo en el paso 3.</p>'}</div>`, ACTIVO);
  enlazar();
  if (preparando) vigilar();
}

// Mientras se dibujan las cajas en el servidor (una vez, de a una) se mira cada par de segundos cómo van; al terminar se repinta la pantalla.
function vigilar() {
  X.poll(async () => {
    try {
      const nuevo = await X.api('/creativo/' + D.id);
      D = nuevo;
      const n = X.$('preparaN');
      if (n && D.cajas) n.textContent = `${D.cajas.hechas} de ${D.cajas.total}`;
      if (!D.cajas || D.cajas.listo) { X.parar(); pintar(); }
    } catch (e) { X.parar(); X.toast(e.message, true); }
  }, 2000);
}

function enlazar() {
  X.pintarEnlaces();
  const z = X.$('zLook'), inp = z.querySelector('input');
  const subir = async fs => {
    if (!fs.length) return;
    z.classList.add('sobre'); z.querySelector('strong').textContent = 'Subiendo el fondo…';
    try {
      const fd = new FormData(); fs.forEach(f => fd.append('archivos', f));
      D = await X.api(`/creativo/${D.id}/look`, { method: 'POST', form: fd });
      X.toast('Listo: el fondo quedó puesto en las cajas.'); pintar();
    } catch (e) { X.toast(e.message, true); z.classList.remove('sobre'); z.querySelector('strong').textContent = D.look ? 'Cambiar el fondo general' : 'Arrastra aquí el fondo'; inp.value = ''; }
  };
  inp.onchange = () => subir([...inp.files]);
  ['dragover', 'dragenter'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); z.classList.remove('sobre'); }));
  z.addEventListener('drop', e => subir([...e.dataTransfer.files]));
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
    X.$('bajarCuentas').setAttribute('href', `/api/creativo/${D.id}/ppt?con_look=0&formatos=${fmt.value}`);
  };
}
