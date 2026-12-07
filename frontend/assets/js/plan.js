// Plan de medios (Jumbo o Metro) · interfaz. Se carga solo al entrar a #/plan (import dinámico desde app.js).
// Recibe de app.js lo que necesita (api, shell, toast...) para no depender del orden de carga ni repetir código.
// Pensada para personas que no son técnicas: pasos numerados, cada cosa explicada y las piezas cerradas hasta que se abren.
let X = null;      // contexto de app.js
let P = null;      // plan abierto
let abierto = {};  // qué desplegables abrió la persona, para no cerrárselos al repintar

const pesos = v => v ? '$' + Number(v).toLocaleString('es-CO') : '';
const palabras = t => (String(t || '').match(/[\wÁÉÍÓÚÜÑáéíóúüñ$%.,'-]+/g) || []).length;
const corto = (t, n) => { t = String(t || '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n - 1).trimEnd() + '…' : t; };
const OK = '<svg class="i" viewBox="0 0 24 24"><path d="M4 12l5 5 11-11"/></svg>';

const ICONO = {
  spot: '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/>',
  cuna: '<rect x="3" y="9" width="18" height="11" rx="2"/><path d="M7 9l9-5"/><circle cx="9" cy="14.5" r="2.5"/><path d="M15 13h3M15 16h3"/>',
  digital: '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
  social: '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M10.5 9.5l4 2.5-4 2.500z"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
  whatsapp: '<path d="M4 20l1.3-4A8 8 0 1 1 8 18.7z"/><path d="M9 9.5c0 3 2.5 5.5 5.5 5.5l1-1.5-2-1-.8.8c-.8-.4-1.600-1.200-2-2l.8-.8-1-2z"/>',
  otro: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>',
  tarjeta: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M3 10h18M7 15h4"/>',
  tarjeta_portada: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6"/>',
  // los formatos del cuadro de materiales
  cm_spot: '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/>',
  cm_video: '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M10.5 9.5l4 2.5-4 2.500z"/>',
  cm_imagen: '<rect x="4" y="4" width="16" height="16" rx="2"/><circle cx="9" cy="9" r="1.6"/><path d="M20 15l-5-5L5 20"/>',
  cm_coleccion: '<rect x="4" y="3" width="16" height="9" rx="1.5"/><rect x="4" y="14" width="7" height="7" rx="1.5"/><rect x="13" y="14" width="7" height="7" rx="1.5"/>',
  cm_radio: '<rect x="3" y="8" width="18" height="12" rx="2"/><circle cx="15" cy="14" r="3"/><path d="M7 12h4M7 16h4M6 8l10-5"/>',
  cm_ooh: '<rect x="3" y="4" width="18" height="9" rx="1"/><path d="M8 13v8M16 13v8"/>',
  cm_mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
};

// Ayuda de cada campo, en palabras sencillas.
const AYUDA = {
  locucion: 'Es el texto que lee el locutor. Escribe los números con cifras (14 de octubre, $779.900).',
  ap_titular: 'La frase que llama la atención. Corta y sin precios.',
  ap_apoyo: 'Una línea extra, solo si hace falta. Puede quedar vacía.',
  pr_titular: 'Lo más importante de la oferta, en pocas palabras.',
  pr_oferta: 'Cómo se paga o qué beneficio trae (por ejemplo, «pagando con Tarjeta Cencosud»). Los precios ya salen del Excel.',
  pr_detalle: 'Qué incluye: productos, marcas o características.',
  pr_nota: 'Un dato corto de apoyo (unidades, «combínalos como quieras»). Puede quedar vacío.',
  ci_texto: 'La invitación final para ir a {marca}.',
  ci_url: 'El enlace del botón. Déjalo vacío si la oferta es solo en tienda: entonces no lleva botón.',
  asunto: 'Lo primero que lee la persona en su bandeja de correo. Máximo 60 letras.',
  preheader: 'El texto gris que acompaña al asunto en la bandeja. Máximo 90 letras.',
  hero_titular: 'El título grande de la portada del mail.',
  hero_apoyo: 'Una línea debajo del título, por ejemplo la vigencia. Puede quedar vacía.',
  cta: 'El texto del botón que cierra el mail.',
  titular: 'La franja de arriba del arte: el producto, las categorías o las marcas.',
  oferta: 'Lo más grande del arte: el precio o el descuento con su medio de pago, como vienen del cliente.',
  cierre: 'El llamado de abajo, junto al logo de {marca}. La vigencia y los legales los pone el cliente.',
  porcentaje: 'Lo que va en el círculo naranja: el descuento con la Tarjeta Cencosud («40%», «PAGA 2 LLEVA 4»). Sale de la matriz.',
  descripcion: 'La frase que va debajo del producto. Es la columna «producto» de la matriz, igual que el texto de la captura. Cámbiala solo si hace falta.',
  combinalos: '«¡Combínalos como quieras!» cuando la dinámica deja combinar productos. Déjalo vacío si no aplica.',
  vigencia: 'Hasta cuándo vale, como va en la pieza («Válido del 18 al 20 de septiembre 2026»).',
  hasta: 'El descuento más alto de todas las dinámicas, para la portada de la campaña.',
};
const ayudaDe = (clave, z) => {
  if (AYUDA[clave]) return AYUDA[clave].replace('{marca}', M.nombre);
  const m = clave.match(/^b(\d+)_(titular|texto)$/);
  if (!m) return '';
  const llamado = z.dinamicas[+m[1] - 1]?.llamado;
  return m[2] === 'titular' ? (llamado ? 'El título de este bloque.' : 'Un gancho corto sobre el producto. Puede quedar vacío si el producto se explica solo.')
    : (llamado ? 'El texto de este bloque.' : 'Una línea de apoyo sobre el producto. El precio y la ficha ya salen del Excel.');
};
const MAXIMO = { asunto: 60, preheader: 90 };
const GRUPO_AYUDA = {
  'Pantalla 1 · Apertura': 'Lo primero que se ve. Una frase que llame la atención.',
  'Pantalla 2 · Producto y oferta': 'Muestra el producto o la oferta. Los precios salen del Excel.',
  'Pantalla 3 · Cierre': 'Invita a ir a {marca}.',
  'Video post': 'El post cuadrado: la imagen de inicio, la dinámica y el cierre, con su título, texto principal, descripción y locución.',
  'Story / Reel': 'Cuatro escenas verticales con Metrito. Tercera: la dinámica. Cuarta: el cierre. El texto va en pantalla y el visual dice qué se ve.',
  'In feed': 'Otras cuatro escenas verticales, con un guión distinto al del Story / Reel. La tercera es solo visual: la dinámica.',
  'Mail': 'Lo que se ve en la bandeja de entrada, antes de abrir el correo.',
  'Portada': 'La parte de arriba del mail.',
  'Cierre': 'El botón del final.',
};

const ORIGEN = { ia: ['ok', 'Propuesta de IA'], muestra: ['rev', 'Texto de ejemplo'], editado: ['azul', 'Editada por ti'], datos: ['gris', 'De la matriz'] };
const ORIGEN_V = { ia: 'IA', muestra: 'Ejemplo', editado: 'Editada por ti', datos: 'De la matriz' };

// La marca del plan de medios que se está viendo: la del cliente activo en la lista, la del plan al abrir uno.
let M = { slug: 'jumbo', nombre: 'Jumbo' };
const otra = () => M.slug === 'metro' ? 'Jumbo' : 'Metro';
// Cómo se llama este módulo en la marca que se ve: lo define el servidor (Jumbo: «Dinámicas FDS»; Metro: «Plan de medios»).
// El módulo del cuadro de materiales de la marca que se ve (cuadro_jumbo, cuadro_easy): es el que abre #/cm. El de los mailings (mailing_easy), #/ml.
const idCuadro = () => { const c = (X.yo().clientes || []).find(k => k.slug === M.slug), m = c && c.modulos.find(x => x.vista === (MAIL ? '#/ml' : '#/cm')); return m ? m.id : 'cuadro_jumbo'; };
const nomPlan = () => { const c = (X.yo().clientes || []).find(k => k.slug === M.slug), m = c && c.modulos.find(x => x.id === (CUADRO ? idCuadro() : 'plan_medios')); return m ? m.nombre : CUADRO ? 'Cuadro de materiales' : 'Plan de medios'; };
const tituloPlan = () => MAIL ? '<b>Mailings</b>' : CUADRO ? 'Cuadro de <b>materiales</b>' : nomPlan() === 'Plan de medios' ? 'Plan de <b>medios</b>' : `<b>${X.esc(nomPlan())}</b>`;
// El cuadro de materiales (#/cm) usa este mismo motor: un Excel con un formato por fila, sin bocetos y con la PPT armada con formas de PowerPoint.
let CUADRO = false;
// Los mailings de Easy (#/ml) son un cuadro de una sola pieza, el mail, que sale del Word de la solicitud: MAIL va con CUADRO.
let MAIL = false;
const RUTA = () => MAIL ? '#/ml' : CUADRO ? '#/cm' : '#/plan';
const NAV = () => CUADRO ? 'm-' + idCuadro() : 'm-plan_medios';
const conBitacora = () => !CUADRO || (X.yo().clientes || []).some(k => k.slug === M.slug && k.modulos.some(m => m.id === 'plan_medios'));

export function montar(ctx, h) {
  X = ctx;
  MAIL = h.startsWith('#/ml');
  CUADRO = h.startsWith('#/cm') || MAIL;
  const c = X.cliente();
  if (c && c.slug !== 'tarjeta') M = { slug: c.slug, nombre: c.nombre };
  if (h.startsWith('#/plan/bitacora')) return vistaBitacora();
  const m = h.match(/^#\/(?:plan|ppt|cm|ml)\/(\d+)/);
  if (m) return vistaDetalle(+m[1]);
  return h.startsWith('#/ppt') ? vistaListaTarjeta() : vistaLista();
}
// Los planes de Tarjeta Cencosud (la PPT de ofertas) viven en #/ppt y los de Jumbo y Metro en #/plan.
const esTarjeta = () => !!P && P.cliente === 'tarjeta';
const BASE = () => esTarjeta() ? '#/ppt' : RUTA();

// ---------------------------------------------------------------- lista y subida
const BIBLIAS = {
  electro: { nombre: 'Electro', desc: 'Una hoja por canal y una fila por producto.', zona: 'Arrastra el .xlsx de Electro.' },
  food: { nombre: 'Food', desc: 'Dinámicas por descuento y sus medios.', zona: 'Arrastra el .xlsx de Food.' },
  // Metro manda además un calendario con todo lo del mes: se toma solo lo que sale entre las fechas que se elijan
  mes: { nombre: 'Calendario del mes', desc: 'Todo el mes de Metro. Tú eliges qué fechas armar, también de meses que ya pasaron.', zona: 'Arrastra el .xlsx del calendario del mes.', soloMetro: true },
};
const textoCuadro = 'Arrastra aquí el Excel del cuadro de materiales';
BIBLIAS.cuadro = { nombre: 'Cuadro de materiales', desc: '', zona: 'El que manda el cliente: una hoja por medio y una fila por formato. O haz clic para buscarlo.', soloCuadro: true };
const textoMail = 'Arrastra aquí el Word de la solicitud del mailing';
BIBLIAS.mailing = { nombre: 'Mailing', desc: '', zona: 'El que manda el cliente: nombre del mail, vigencia, información y los productos con su foto y sus precios. O haz clic para buscarlo.', soloCuadro: true };
const deQue = k => k === 'mes' ? 'del calendario del mes' : `de la biblia de ${BIBLIAS[k].nombre}`;
const diaLargo = iso => new Date(iso + 'T12:00:00').toLocaleDateString('es-CO', { day: 'numeric', month: 'long' });
// Qué se quitó del Excel: las filas de la otra marca y, en el calendario del mes, las que salen antes o después de las fechas elegidas.
const quitadas = () => {
  const antes = P.descartadas_antes || 0, despues = P.descartadas_despues || 0, otras = P.descartadas - antes - despues, partes = [];
  if (otras) partes.push(`<b>${otras}</b> de ${otra()} y otras marcas`);
  if (antes) partes.push(`<b>${antes}</b> que salen antes del ${diaLargo(P.desde)}`);
  if (despues) partes.push(`<b>${despues}</b> que salen después del ${diaLargo(P.hasta)}`);
  return partes.length ? `Quité ${partes.join(' y ')}.` : 'No había filas de otras marcas.';
};
const aISO = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const hoyISO = () => aISO(new Date());
// Atajos del calendario del mes: cada uno llena «desde» y «hasta». Se calculan con el día de hoy del navegador.
const ATAJOS = [
  ['hoy', 'Desde hoy', () => [hoyISO(), '']],
  ['este', 'Este mes completo', () => { const n = new Date(); return [aISO(new Date(n.getFullYear(), n.getMonth(), 1)), aISO(new Date(n.getFullYear(), n.getMonth() + 1, 0))]; }],
  ['pasado', 'El mes pasado completo', () => { const n = new Date(); return [aISO(new Date(n.getFullYear(), n.getMonth() - 1, 1)), aISO(new Date(n.getFullYear(), n.getMonth(), 0))]; }],
  ['otras', 'Elegir las fechas', () => null],
];
// «Del 1 al 31 de octubre», «desde el 3 de noviembre»: cómo se lee lo que se tomó del calendario.
const rangoLargo = (d, h) => h ? `del ${diaLargo(d)} al ${diaLargo(h)}` : `desde el ${diaLargo(d)}`;
// El selector de fechas del calendario del mes: lo usan la subida del archivo y, dentro de un plan, «Cambiar las fechas».
const fechasHtml = (id, d, h, marcado = 'hoy') => `<div class="fechas" id="${id}" role="radiogroup" aria-label="¿Qué fechas quieres armar?">
  <div class="biblias-fila fechas-atajos">${ATAJOS.map(([k, t]) => `<button type="button" class="biblia chica${k === marcado ? ' on' : ''}" role="radio" aria-checked="${k === marcado}" data-atajo="${k}"><b>${t}</b></button>`).join('')}</div>
  <div class="desde"${marcado === 'otras' ? '' : ' hidden'}><label><span>Desde el día</span><input type="date" data-f="desde" value="${d}"></label><label><span>Hasta el día</span><input type="date" data-f="hasta" value="${h || ''}"></label></div>
  <p class="sm muted" data-f="ayuda"></p></div>`;
// Conecta los atajos y los campos de un selector; devuelve una función que da [desde, hasta] (hasta vacío = sin tope).
// Los campos de fecha solo se ven con «Elegir las fechas»: con un atajo ya hay fechas y mostrarlos sería contradictorio.
function fechasEnlazar(raiz, alCambiar) {
  const ini = raiz.querySelector('[data-f=desde]'), fin = raiz.querySelector('[data-f=hasta]'), ayuda = raiz.querySelector('[data-f=ayuda]'), campos = raiz.querySelector('.desde');
  const valores = () => [ini.value || hoyISO(), fin.value];
  const pintarAyuda = () => {
    const [d, h] = valores();
    ayuda.textContent = h && h < d ? 'El día «hasta» no puede ser antes del día «desde».' : h ? `Entra lo que sale ${rangoLargo(d, h)}. Lo de fuera de esas fechas queda fuera.` : `Entra lo que sale desde el ${diaLargo(d)} hasta el final del calendario. Lo de antes queda fuera.`;
    fin.min = d;
  };
  const marcar = k => {
    raiz.querySelectorAll('[data-atajo]').forEach(x => { const on = x.dataset.atajo === k; x.classList.toggle('on', on); x.setAttribute('aria-checked', String(on)); });
    campos.hidden = k !== 'otras';
  };
  raiz.querySelectorAll('[data-atajo]').forEach(b => b.onclick = () => {
    const r = ATAJOS.find(a => a[0] === b.dataset.atajo)[2]();
    marcar(b.dataset.atajo);
    if (r) { ini.value = r[0]; fin.value = r[1]; } else ini.focus();
    pintarAyuda();
    if (alCambiar) alCambiar();
  });
  [ini, fin].forEach(i => i.oninput = () => { marcar('otras'); pintarAyuda(); if (alCambiar) alCambiar(); });
  pintarAyuda();
  return valores;
}
const biblias = () => Object.entries(BIBLIAS).filter(([, b]) => !b.soloCuadro && (!b.soloMetro || M.slug === 'metro'));
// Cómo se llama lo que se redacta: en Food y en las dinámicas del calendario es un descuento; en un llamado, varias marcas.
const esDescuento = d => d.biblia === 'food' || (d.biblia === 'mes' && d.llamado);
async function vistaLista() {
  const q = '/plan?cliente=' + M.slug + (MAIL ? '&modulo=mailing' : CUADRO ? '&modulo=cuadro' : '');
  const items = await X.api(q);
  const EST = { limpio: 'Por generar', generando: 'Escribiendo', listo: 'Con propuestas', error: 'Con error' };
  const conPlantillas = (X.yo().clientes || []).some(k => k.slug === M.slug && k.modulos.some(m => m.id === 'plantillas'));
  X.shell(`${X.tit(X.esc(M.nombre), tituloPlan())}
    ${conBitacora() ? '<div class="bit-acceso"><a class="btn sm ghost" href="#/plan/bitacora">Bitácora de aprendizaje</a></div>' : ''}
    <ol class="pasos"><li>Sube ${MAIL ? 'el Word de la solicitud' : CUADRO ? 'el cuadro de materiales' : 'el Excel de ' + X.esc(M.nombre)}</li><li>Revisa y ajusta los textos</li><li>Da el check y baja la PPT</li></ol>
    <div class="biblias" ${CUADRO ? 'hidden' : ''} role="radiogroup" aria-label="¿Qué Excel vas a subir?"><div class="cap">1. ¿Qué Excel vas a subir?</div>
      <div class="biblias-fila">${biblias().map(([k, b]) => `<button type="button" class="biblia" role="radio" aria-checked="false" data-biblia="${k}"><b>${b.nombre}</b><span>${b.desc}</span></button>`).join('')}</div>
      ${conPlantillas ? '<p class="sm muted" style="margin-top:10px">¿El Excel del cliente viene con otra estructura? <a href="#/plantillas">Baja la plantilla</a> y pasa ahí sus filas.</p>' : ''}</div>
    <div class="fechas" id="lDesde" hidden><div class="cap">¿Qué fechas quieres armar?</div>${fechasHtml('fechasSubida', hoyISO(), '')}</div>
    ${CUADRO ? `<label class="zona" id="zPlan"><strong>${MAIL ? textoMail : textoCuadro}</strong><span class="sm muted" id="zAyuda">${BIBLIAS[MAIL ? 'mailing' : 'cuadro'].zona}</span><input type="file" accept="${MAIL ? '.docx' : '.xlsx'}"></label>`
      : `<label class="zona bloqueada" id="zPlan"><strong>2. Elige qué Excel es</strong><span class="sm muted" id="zAyuda">${biblias().map(([, b]) => b.nombre).join(', ').replace(/, ([^,]*)$/, ' o $1')}, y aquí subes el Excel.</span><input type="file" accept=".xlsx" disabled></label>`}
    <div class="continuar" id="cCont" hidden><div class="arch"><b id="cNombre"></b><span class="sm muted" id="cInfo"></span></div>
      <div class="botones"><button type="button" class="btn p" id="continuar">Continuar</button><button type="button" class="btn ghost" id="cambiarArch">Cambiar archivo</button></div></div>
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin:40px 0 12px"><h2 class="s" style="margin:0">${MAIL ? 'Mailings anteriores' : CUADRO ? 'Cuadros anteriores' : 'Planes anteriores'}</h2></div>
    ${items.length ? `<div class="t-scroll"><table class="t apila"><tr><th>Cuándo</th><th>Archivo</th><th>Quién</th><th>Piezas</th><th>Estado</th><th></th></tr>
      ${items.map(p => `<tr><td class="xs">${X.fecha(p.creado_en, true)}</td><td><b>${X.esc(p.nombre)}</b>${CUADRO ? '' : ` <span class="tag gris">${X.esc((BIBLIAS[p.biblia] || BIBLIAS.electro).nombre)}</span>`}</td><td data-l="Quién">${X.esc(p.autor || '')}</td><td data-l="Piezas">${p.piezas}</td>
        <td data-l="Estado">${X.esc(EST[p.estado] || p.estado)}</td><td class="der" style="white-space:nowrap">${p.aprobado ? `<a class="btn sm ghost" href="/api/plan/${p.id}/ppt">Descargar PPT</a> ` : ''}<a class="btn sm ghost" href="${RUTA()}/${p.id}">Abrir</a></td></tr>`).join('')}</table></div>`
      : MAIL ? X.vacio({ icono: 'subir', titulo: 'Todavía no has subido ningún mailing', texto: 'Sube el Word de la solicitud y la plataforma arma los textos y la estructura del mail con sus productos.', chico: true })
      : CUADRO ? X.vacio({ icono: 'subir', titulo: 'Todavía no has subido ningún cuadro', texto: 'Sube el Excel del cuadro de materiales y la plataforma propone los textos de cada formato para que los revises.', chico: true })
      : X.vacio({ icono: 'subir', titulo: 'Todavía no has subido ningún plan', texto: 'Elige qué Excel vas a subir y la plataforma arma el texto de cada pieza para que lo revises.', accion: { texto: 'Elegir el Excel', ir: '.biblias .biblia' }, chico: true })}`, NAV());
  const z = X.$('zPlan'), inp = z.querySelector('input');
  let biblia = MAIL ? 'mailing' : CUADRO ? 'cuadro' : '', archivo = null, leyendo = false;
  const tam = n => n >= 1048576 ? (n / 1048576).toFixed(1).replace('.', ',') + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';
  const textoZona = () => MAIL ? textoMail : CUADRO ? textoCuadro : `2. Arrastra aquí el Excel ${deQue(biblia)}`;
  // el archivo elegido espera: no se lee nada hasta pulsar «Continuar» (leer un Excel pesado tarda y gasta memoria del servidor)
  const pintarArchivo = () => {
    X.$('cCont').hidden = !archivo;
    if (!archivo) return;
    X.$('cNombre').textContent = archivo.name;
    const [d, h] = biblia === 'mes' ? fechasSubida() : [];
    X.$('cInfo').textContent = CUADRO ? tam(archivo.size) : `${tam(archivo.size)} · se leerá como ${BIBLIAS[biblia].nombre}${biblia === 'mes' ? ', ' + rangoLargo(d, h) : ''}`;
  };
  document.querySelectorAll('[data-biblia]').forEach(b => b.onclick = () => {
    if (leyendo) return;
    biblia = b.dataset.biblia;
    document.querySelectorAll('[data-biblia]').forEach(x => { const on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-checked', String(on)); });
    z.classList.remove('bloqueada'); inp.disabled = false;
    if (!archivo) { z.querySelector('strong').textContent = textoZona(); X.$('zAyuda').textContent = BIBLIAS[biblia].zona; }
    X.$('lDesde').hidden = biblia !== 'mes';
    pintarArchivo();
  });
  const fechasSubida = fechasEnlazar(X.$('fechasSubida'), () => pintarArchivo());     // lo que se sube es el calendario del mes: se eligen sus fechas
  const elegir = f => {
    if (!f || leyendo) return;
    if (!biblia) { inp.value = ''; return X.toast('Primero elige qué Excel vas a subir.', true); }
    if (MAIL && !/\.docx$/i.test(f.name)) { inp.value = ''; return X.toast('Sube el Word .docx de la solicitud. Si es un .doc antiguo, ábrelo en Word y guárdalo como .docx.', true); }
    if (!MAIL && !/\.xlsx$/i.test(f.name)) { inp.value = ''; return X.toast('Sube un archivo .xlsx. Si es un .xls antiguo, ábrelo en Excel y guárdalo como .xlsx.', true); }
    archivo = f;
    z.querySelector('strong').textContent = 'Archivo listo';
    X.$('zAyuda').textContent = 'Revisa lo de arriba y pulsa «Continuar». Hasta entonces no se lee nada.';
    pintarArchivo();
  };
  X.$('continuar').onclick = async () => {
    if (!archivo || leyendo) return;
    const fd = new FormData(); fd.append('archivo', archivo); fd.append('biblia', biblia);
    if (biblia === 'mes') {
      const [d, h] = fechasSubida();
      if (h && h < d) return X.toast('El día «hasta» no puede ser antes del día «desde».', true);
      fd.append('desde', d); if (h) fd.append('hasta', h);
    }
    leyendo = true; inp.disabled = true; z.classList.add('sobre');
    const b = X.$('continuar'); b.disabled = true; b.textContent = MAIL ? 'Leyendo el Word…' : 'Leyendo el Excel…'; X.$('cambiarArch').disabled = true;
    try {
      const r = await X.api(q, { method: 'POST', form: fd });
      X.go(RUTA() + '/' + r.id);
    } catch (e) {
      X.toast(e.message, true);
      leyendo = false; inp.disabled = false; z.classList.remove('sobre');
      b.disabled = false; b.textContent = 'Continuar'; X.$('cambiarArch').disabled = false;
    }
  };
  X.$('cambiarArch').onclick = () => {
    if (leyendo) return;
    archivo = null; inp.value = '';
    z.querySelector('strong').textContent = textoZona(); X.$('zAyuda').textContent = BIBLIAS[biblia].zona;
    pintarArchivo();
  };
  inp.onchange = () => elegir(inp.files[0]);
  ['dragover', 'dragenter'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); if (biblia && !leyendo) z.classList.add('sobre'); }));
  ['dragleave', 'drop'].forEach(ev => z.addEventListener(ev, e => { e.preventDefault(); if (!leyendo) z.classList.remove('sobre'); }));
  z.addEventListener('drop', e => elegir(e.dataTransfer.files[0]));
}

// ---------------------------------------------------------------- plan abierto
async function vistaDetalle(id) {
  P = await X.api('/plan/' + id);
  abierto = {};
  MAIL = P.biblia === 'mailing';
  CUADRO = P.biblia === 'cuadro' || MAIL;
  if (!esTarjeta()) {
    M = { slug: P.cliente, nombre: P.marca };
    if (X.cliente()?.slug !== P.cliente) X.elegirCliente(P.cliente);   // un enlace directo a un plan de la otra marca: el menú y los colores pasan a esa
  }
  pintar();
  if (P.estado === 'generando') vigilar();
}

function vigilar() {
  X.poll(async () => {
    try {
      const e = await X.api(`/plan/${P.id}/estado`);
      const b = document.querySelector('#progreso i'), t = X.$('progresoTxt');
      if (b) b.style.width = Math.round(e.progreso * 100) + '%';
      if (t) t.textContent = `${e.mensaje} · ${Math.round(e.progreso * 100)} %`;
      if (e.estado !== 'generando') { X.parar(); P = await X.api('/plan/' + P.id); pintar(); }
    } catch (x) { X.toast(x.message, true); }
  }, 1200);
}

function pintar() {
  const t = esTarjeta();
  X.shell(`<a class="sm volver" href="${BASE()}">← ${t ? 'Todas las PPT de ofertas' : MAIL ? 'Todos los mailings' : CUADRO ? 'Todos los cuadros' : 'Todos los planes'}</a>
    <div style="margin-top:12px">${X.tit(t ? 'Tarjeta Cencosud · PPT de ofertas' : `${X.esc(M.nombre)} · ${X.esc(MAIL ? 'mailing' : CUADRO ? 'cuadro de materiales' : nomPlan() === 'Plan de medios' ? 'plan de medios' : nomPlan())}`, X.esc(P.nombre))}</div>
    ${pasos()}${t ? guiaTarjeta() : guia()}${t || P.estado === 'limpio' || P.estado === 'generando' ? '' : estiloDetalle()}${t ? resumenTarjeta() : MAIL ? resumenMailing() : CUADRO ? resumenCuadro() : resumen()}${listaPiezas()}`, t ? 'ppt' : NAV());
  enlazar();
}

// --- en qué paso va la persona
const PASOS = () => ['Subir el Excel', CUADRO ? 'Revisar los formatos' : `Revisar lo de ${X.esc(M.nombre)}`, 'Generar propuestas', 'Leer y ajustar', 'Check y PPT'];
const PASOS_T = ['Generación', 'Revisar los textos', 'Check y PPT'];
function paso() {
  if (esTarjeta()) return P.aprobado && P.aprobado.vigente ? 3 : 2;
  if (P.estado === 'limpio') return 2;
  if (P.estado === 'generando') return 3;
  if (P.estado === 'error' && !P.piezas.some(z => z.copy)) return 3;
  return P.aprobado && P.aprobado.vigente ? 5 : 4;
}
function pasos() {
  const p = paso();
  return `<ol class="pasos" aria-label="Pasos">${(esTarjeta() ? PASOS_T : PASOS()).map((t, i) => `<li class="${i + 1 < p ? 'hecho' : i + 1 === p ? 'actual' : ''}"><span>${i + 1 < p ? OK : i + 1}</span>${t}</li>`).join('')}</ol>`;
}

// --- qué sigue: un cuadro con lo que toca hacer, dicho en sencillo
function guia() {
  const conCopy = P.piezas.filter(z => z.con_copy).length;
  const muestra = P.piezas.some(z => z.origen === 'muestra');
  const avisoMuestra = muestra ? '<div class="aviso warn" style="margin-top:14px">Algunos textos son <b>de ejemplo</b>: se armaron con plantillas porque todavía no hay una llave de OpenAI. Quien administra la pega en <b>' + X.esc(M.nombre) + ', Configuración, IA para los copys</b>. Después puedes pedir una propuesta de IA en cada pieza.</div>' : '';
  const arch = P.archivado_en && !P.archivo_export ? `<div class="aviso" style="margin-top:14px">Los archivos de este plan (el Excel del cliente y el que armó la plataforma) pasaron al backup el ${X.fecha(P.archivado_en)}. El plan sigue aquí y puedes volver a armar el Excel cuando quieras.</div>` : '';
  if (P.estado === 'generando') {
    return `<div class="guia"><h2>Paso 3 de 5 · Escribiendo las propuestas</h2><p>La IA está escribiendo el texto de cada pieza. Tarda menos de un minuto; no cierres esta página.</p>
      <div class="barra" id="progreso" style="margin:14px 0 8px"><i style="width:${Math.round(P.progreso * 100)}%"></i></div><span class="sm muted" id="progresoTxt">${X.esc(P.mensaje)} · ${Math.round(P.progreso * 100)} %</span></div>`;
  }
  if (P.estado === 'limpio') {
    return `<div class="guia"><h2>Paso 2 de 5 · ${CUADRO ? 'Revisa los formatos' : 'Revisa lo de ' + X.esc(M.nombre)} y elige cómo quieren los textos</h2>
      ${CUADRO ? '' : `<p>${P.biblia === 'mes' && P.desde ? `Tomé solo lo que sale ${rangoLargo(P.desde, P.hasta)}. ` : ''}Quité las filas de ${otra()} y de otras marcas. Todo lo de abajo es opcional.</p>`}
      ${P.biblia === 'mes' && P.desde ? `<details class="cambiar-fechas"${abierto.fechas ? ' open' : ''}><summary>¿No son esas fechas? Cámbialas</summary>
        ${fechasHtml('fechasPlan', P.desde, P.hasta, 'otras')}
        <div class="guia-bot" style="margin-top:10px"><button class="btn" id="usarFechas">Usar estas fechas</button></div>
        <p class="xs muted">Se vuelve a leer el Excel con esas fechas. Todavía no hay textos escritos, así que no se pierde nada.</p></details>` : ''}
      ${conCopy ? `<h3 class="est-t">Cómo quieren los textos</h3>${estiloCampos()}${compaginadaCampo()}<div class="guia-bot"><button class="btn p" id="generar">Generar propuestas</button></div>`
        : '<div class="aviso warn" style="margin-top:12px">En este archivo no hay piezas de ' + X.esc(M.nombre) + ' que lleven texto (spot, cuña, digital o mail). Revisa el tipo de cada hoja en el resumen de abajo.</div>'}</div>`;
  }
  const err = P.estado === 'error' ? `<div class="aviso warn" style="margin-top:14px">${X.esc(P.mensaje)}</div>` : '';
  if (P.estado === 'error' && !P.piezas.some(z => z.copy)) {
    return `<div class="guia"><h2>Paso 3 de 5 · No se pudieron escribir las propuestas</h2><p>Revisa el mensaje de abajo. Si no lo entiendes, avisa a quien administra la plataforma.</p>${err}
      <div class="guia-bot"><button class="btn p" id="regenTodo">Reintentar</button></div></div>`;
  }
  const ap = P.aprobado;
  if (ap && ap.vigente) {
    return `<div class="guia"><h2>Paso 5 de 5 · El plan está aprobado: descarga la PPT</h2>
      <p>${X.esc(ap.por || 'Alguien')} le dio el check (${X.fecha(ap.en, true)}). La PPT se arma con lo último que ves aquí: los textos elegidos${CUADRO ? ' y los ajustes' : ', los ajustes y las diagramaciones'}. Si cambias algo, el check se quita y hay que volver a darlo.</p>
      <div class="guia-bot"><a class="btn p" href="/api/plan/${P.id}/ppt">Descargar PPT</a><a class="btn" href="/api/plan/${P.id}/excel">${CUADRO ? 'Excel de los copys' : 'Excel de apoyo'}</a><button class="btn ghost" id="quitarCheck">Quitar el check para seguir editando</button></div>
      <p class="xs muted" style="margin-top:10px">${MAIL ? 'La PPT sale en el formato del equipo de Easy: la portada del mailing, los productos del Word y el mail con su boceto, con las fotos de los productos en su lugar. El Excel trae cada texto con sus caracteres y los productos. Las otras opciones de copy van en las notas de la lámina y en el Excel.'
        : CUADRO && P.cliente === 'easy' ? 'La PPT sale en el formato del equipo de Easy: portada, llamados, un separador por medio y una lámina por formato con sus textos (GUION, EN PANTALLA, FRAME, COPY y los de la plataforma) y el wireframe del formato (el mismo boceto que ves en cada pieza). El Excel de los copys trae cada texto con sus caracteres, listo para pasarlo a la pauta. Las otras opciones de copy van en las notas de cada lámina y en el Excel.'
        : CUADRO ? 'La PPT trae una tabla por plataforma y una lámina por formato: su nomenclatura, el marco del formato con los textos puestos y el espacio de la imagen, armado con formas de PowerPoint para que se pueda editar. Las otras opciones de copy y las especificaciones del cliente van en las notas de cada lámina. El Excel de los copys trae cada texto con sus caracteres.'
        : 'El Excel de apoyo trae los datos limpios y todas las opciones de copy. La PPT lleva solo la opción elegida de cada pieza; las otras van en las notas de la lámina.'}</p>${err}${avisoMuestra}</div>`;
  }
  const viejo = ap && !ap.vigente ? `<div class="aviso warn" style="margin-top:14px">Cambiaste algo después del check que dio ${X.esc(ap.por || 'alguien')} (${X.fecha(ap.en, true)}). Revísalo y vuelve a darlo para que la PPT lleve lo último.</div>` : '';
  return `<div class="guia"><h2>Paso 4 de 5 · Lee y ajusta cada pieza</h2>
    <p>${CUADRO ? 'Abre cada formato de la lista para leer lo que escribió la IA. Si pediste varias opciones, elige cuál va. Cada texto tiene su botón <b>«Ajustar con IA»</b> y su contador de caracteres contra el límite del Excel. Cuando todo esté bien, pulsa <b>«Dar el check»</b>: el cuadro queda aprobado y se arma la PPT.'
      : 'Abre cada pieza de la lista para leer lo que escribió la IA. Si pediste varias opciones, elige cuál va en el plan. Cada texto tiene su botón <b>«Ajustar con IA»</b>, y los bocetos tienen otras propuestas de diagramación. Cuando todo esté bien, pulsa <b>«Dar el check»</b>: el plan queda aprobado y se arma la PPT para el cliente.'}</p>
    <div class="guia-bot"><button class="btn p" id="aprobar">Dar el check</button>
      <button class="btn ghost" id="regenTodo">${P.estado === 'error' ? 'Reintentar' : 'Volver a generar todo'}</button></div>
    ${P.biblia === 'mes' && P.desde ? `<p class="xs muted" style="margin-top:10px">Este plan toma lo que sale ${rangoLargo(P.desde, P.hasta)}. Para otras fechas, sube el archivo de nuevo: ya hay textos escritos.</p>` : ''}
    <p class="xs muted" style="margin-top:10px">«Volver a generar todo» escribe propuestas nuevas para todas las piezas. Las que tienen ahora no se pierden: quedan en «Versiones anteriores» de cada pieza.</p>${viejo}${err}${arch}${avisoMuestra}</div>`;
}

// --- Tarjeta: el Excel de cada generación (el de siempre) se baja también desde aquí, junto a la PPT
const enlacesJson = () => `<div class="enlaces-json">${P.generaciones.map(g => X.enlaceJsonHtml(g.id, cadenaNombre(g.cadena))).join('')}</div>`;
const botonesExcel = () => P.generaciones.map(g => `<button class="btn" type="button" data-excel="${g.id}" data-cadena="${X.esc(cadenaNombre(g.cadena))}">Descargar Excel de ${X.esc(cadenaNombre(g.cadena))}</button>`).join('');

// ¿La persona tiene el módulo del Equipo Creativo? Si lo tiene, el aviso del siguiente paso es un enlace.
const veCreativo = () => { const y = X.yo(); return !!y && (y.admin || (y.clientes || []).some(c => c.slug === 'tarjeta' && c.modulos.some(m => m.id === 'creativo'))); };

// --- Tarjeta: sin IA. El texto sale de la matriz; solo se revisa, se da el check y se descarga
function guiaTarjeta() {
  const ap = P.aprobado, avisoCambio = ap && !ap.vigente ? `<div class="aviso warn" style="margin-top:14px">Cambiaste algo después del check que dio ${X.esc(ap.por || 'alguien')} (${X.fecha(ap.en, true)}). Revísalo y vuelve a darlo para que la PPT lleve lo último.</div>` : '';
  const arch = P.avisos.map(a => `<div class="aviso warn" style="margin-top:14px">${X.esc(a)}</div>`).join('');
  if (ap && ap.vigente) {
    return `<div class="guia"><h2>Paso 3 de 3 · Aprobada: descarga la PPT</h2>
      <p>${X.esc(ap.por || 'Alguien')} le dio el check (${X.fecha(ap.en, true)}). La PPT se arma con lo último que ves aquí. Si cambias algo, el check se quita y hay que volver a darlo.</p>
      <div class="guia-bot"><select id="pptFormatos" aria-label="Qué piezas lleva la PPT"><option value="historia,post">Historias y posts</option><option value="historia">Solo historias (1080x1920)</option><option value="post">Solo posts (1080x1080)</option></select>
        <a class="btn p" id="bajarPptT" href="/api/plan/${P.id}/ppt?formatos=historia,post">Descargar PPT</a>${botonesExcel()}<button class="btn ghost" id="quitarCheck">Quitar el check para seguir editando</button></div>
      <p class="xs muted" style="margin-top:10px">La PPT lleva portada, legales, la portada de la campaña y las dinámicas de cada cadena, con sus textos en las notas de cada lámina. El Excel es el mismo de siempre, uno por cadena.</p>
      ${enlacesJson()}
      <p class="sm" style="margin-top:12px"><b>Siguiente paso:</b> el Equipo Creativo sube los PNG finales de cada dinámica y arma la PPT del cliente en ${veCreativo() ? `<a href="#/creativo/${P.id}" style="font-weight:700;color:var(--primario-ink)">PNG finales y PPT</a>` : '«PNG finales y PPT»'}.</p>${arch}</div>`;
  }
  return `<div class="guia"><h2>Paso 2 de 3 · Revisa los textos y da el check</h2>
    <p>Aquí no se escribe nada con IA: la descripción de cada dinámica es la columna «producto» de la matriz, igual que el texto de la captura. El porcentaje, el «Combínalos» y la vigencia salen de las demás columnas. Abre una pieza para ver su boceto de historia y de post, corrige a mano lo que haga falta y pulsa <b>«Dar el check»</b>.</p>
    <div class="guia-bot"><button class="btn p" id="aprobar">Dar el check</button>${botonesExcel()}</div>
    <p class="xs muted" style="margin-top:10px">El Excel de cada cadena, el de siempre, se puede descargar en cualquier momento.</p>${enlacesJson()}${avisoCambio}${arch}</div>`;
}

// --- cómo quieren que suenen los textos: tono, instrucciones y documento de branding
const tonoDe = k => P.tonos.find(x => x.clave === k) || P.tonos[0];
const CATEGORIAS = ['spot', 'cuna', 'digital', 'social', 'whatsapp', 'mail', 'cm_spot', 'cm_video', 'cm_imagen', 'cm_coleccion', 'cm_radio', 'cm_ooh', 'cm_mail'];
function copysCampos() {
  const tipos = CATEGORIAS.filter(t => P.piezas.some(z => z.tipo === t && z.con_copy));
  if (!tipos.length) return '';
  const o = P.opciones, nombre = t => P.piezas.find(z => z.tipo === t).tipo_nombre;
  const nums = Array.from({ length: P.max_copys }, (_, i) => i + 1);
  return `<div class="field"><label>Opciones de copy por categoría</label>
      <p class="ayuda">Cuántas propuestas escribe la IA por pieza.</p>
      <div class="ncop">${tipos.map(t => `<label class="ncop-i" for="nc-${t}"><span>${X.esc(nombre(t))}</span><select id="nc-${t}" data-nc="${t}">${nums.map(n => `<option value="${n}" ${n === ((o.n_copys || {})[t] || 1) ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`).join('')}</div></div>
    <div class="field"><label for="eCampana">Campaña</label>
      <p class="ayuda">${CUADRO ? `El nombre público de la campaña, si ya lo tienen.${P.campana_excel ? ` El Excel la llama «${X.esc(P.campana_excel)}».` : ''} Va en la portada de la PPT.` : 'Ej.: Día del padre. Ayuda a la IA y a sugerir la diagramación.'}</p>
      <input type="text" id="eCampana" maxlength="80" value="${X.esc(o.campana || '')}" placeholder="${!CUADRO ? 'Día del padre' : M.slug === 'easy' ? 'Black Easy' : 'La sede de la Navidad'}"></div>`;
}
const TIPO_REF = { texto: 'Documento', imagen: 'Imagen', archivo: 'Archivo' };
function referenciasCampos() {
  const refs = P.referencias || [], lleno = refs.length >= P.referencias_max;
  return `<div class="refs" id="refs"><h3 class="est-t" style="margin-top:22px">Referencias y material extra <span class="xs muted">(opcional)</span></h3>
    <p class="ayuda">${CUADRO ? 'La presentación de la campaña, el brief o piezas ya aprobadas (PPT, PDF, Word). La IA toma de su texto el concepto, el lema, las colecciones y la vigencia.' : 'PPT, PDF, Word o fotos de guía. La IA lee el texto como ejemplo de tono. Todo va en la última lámina de la PPT.'}</p>
    ${refs.length ? `<ul class="refs-lista">${refs.map(r => `<li><span><b>${X.esc(r.nombre)}</b><span class="xs muted"> · ${TIPO_REF[r.tipo] || 'Archivo'} · ${r.kb.toLocaleString('es-CO')} KB${r.tipo === 'texto' ? (r.lee ? ` · la IA lee ${r.lee.toLocaleString('es-CO')} letras` : ' · sin texto que leer') : ''}</span></span>
      <span class="refs-bot"><a class="btn sm ghost" href="/api/plan/${P.id}/referencias/${r.id}">Descargar</a><button class="btn sm ghost" type="button" data-refq="${r.id}">Quitar</button></span></li>`).join('')}</ul>` : ''}
    <label class="btn sm ghost sube-doc ${lleno ? 'bloqueada' : ''}">Subir archivos<input type="file" id="refArchivos" multiple ${lleno ? 'disabled' : ''} accept=".pdf,.docx,.pptx,.xlsx,.txt,.md,.png,.jpg,.jpeg,.webp,.gif" hidden></label>
    <span class="xs muted" style="margin-left:8px">${refs.length} de ${P.referencias_max} · hasta 25 MB cada uno</span></div>`;
}
// --- La compaginada del folleto (cuadro de Jumbo): las dinámicas y productos que se bajan a cada formato. Opcional y solo antes de escribir textos:
// se sube en el paso 2, junto al brief y las referencias; después de generar queda su resumen en «Los formatos del Excel».
function resumenCompaginada() {
  const cg = P.compaginada;
  if (!cg) return '';
  const sinTextos = P.estado !== 'generando' && !P.piezas.some(z => z.copy);
  return `<div class="aviso" style="margin-top:12px"><b>Compaginada «${X.esc(cg.nombre)}»:</b> ${cg.grupos.length} dinámica${cg.grupos.length === 1 ? '' : 's'} × ${cg.formatos} formatos = ${P.piezas.length} piezas. Cada dinámica se baja a todos los formatos; los productos de su página van de apoyo, sin atribuirles el descuento.
    <ul style="margin:8px 0 0 18px">${cg.grupos.map(g => `<li class="xs">${X.esc(g.id)} · pág. ${g.pagina} · ${X.esc(g.texto || 'Productos de la página, sin porcentaje')}${g.productos ? ` · ${g.productos} producto${g.productos === 1 ? '' : 's'}` : ''}</li>`).join('')}</ul>
    ${cg.avisos.map(a => `<div class="xs muted" style="margin-top:6px">${X.esc(a)}</div>`).join('')}
    ${sinTextos ? '<div style="margin-top:10px"><button class="btn sm ghost" id="quitarComp" type="button">Quitar la compaginada</button></div>' : ''}</div>`;
}
function compaginadaCampo() {
  if (!CUADRO || !P.con_compaginada) return '';
  return `<div class="refs"><h3 class="est-t" style="margin-top:22px">Compaginada del folleto <span class="xs muted">(opcional)</span></h3>
    <p class="ayuda">El Excel de la compaginada (la biblia del folleto) con sus páginas, dinámicas («40% dto en juguetería…») y productos. Cada dinámica se baja a todos los formatos del cuadro y la IA pone su porcentaje en los textos. Súbela antes de generar.</p>
    ${P.compaginada ? resumenCompaginada() : `<label class="btn sm ghost sube-doc">Subir compaginada<input type="file" id="compArchivo" accept=".xlsx" hidden></label>
    <span class="xs muted" style="margin-left:8px">Excel .xlsx · sin ella, el cuadro queda con un formato por fila</span>`}</div>`;
}
function estiloCampos() {
  const o = P.opciones, b = P.branding;
  return `<div class="est-copys">${copysCampos()}</div>
  <div class="est" id="estilo">
    <div class="est-col">
      <div class="field"><label for="eTono">Tono de los textos</label>
        <select id="eTono">${P.tonos.map(x => `<option value="${x.clave}" ${x.clave === o.tono ? 'selected' : ''}>${X.esc(x.nombre)}</option>`).join('')}</select>
        <p class="ayuda" id="eTonoDesc">${X.esc(tonoDe(o.tono).desc)}</p>
        <input type="text" id="eTonoTexto" maxlength="200" value="${X.esc(o.tono_texto || '')}" placeholder="Por ejemplo: cálido, con humor suave y sin tecnicismos" aria-label="Cuenta cómo quieres el tono" ${o.tono === 'otro' ? '' : 'class="hide"'}></div>
      <div class="field" style="margin-bottom:0"><label>${CUADRO ? 'Concepto o brief de la campaña' : 'Documento de branding'}</label>
        <p class="ayuda">${CUADRO ? 'PDF, Word o texto. La IA toma de aquí la idea de la campaña.' : 'PDF, Word o texto. La IA lo lee como guía.'}</p>
        ${b ? `<div class="adjunto"><span><b>${X.esc(b.nombre)}</b><span class="xs muted"> · la IA lee ${b.caracteres.toLocaleString('es-CO')} letras${b.recortado ? ' (el documento es más largo: usa solo el principio)' : ''}</span></span><button class="btn sm ghost" type="button" id="bQuitar">Quitar</button></div>`
          : '<label class="btn sm ghost sube-doc">Subir documento<input type="file" id="bArchivo" accept=".pdf,.docx,.txt,.md" hidden></label>'}</div>
    </div>
    <div class="field" style="margin-bottom:0"><label for="eIns">Instrucciones para la IA</label>
      <p class="ayuda">Palabras que sí o que no, cómo cerrar, a quién le hablan.</p>
      <textarea id="eIns" rows="4" maxlength="3000" placeholder="${CUADRO ? 'Ej.: Vigencia del 1 de octubre al 8 de diciembre. Colecciones: Rústica Golden, Blanca Navidad y Noche Buena.' : 'Ej.: Decir siempre «Tarjeta Cencosud». Sin emojis.'}">${X.esc(o.instrucciones || '')}</textarea>
      <div class="xs muted" id="eInsCont"></div></div>
  </div>
  ${referenciasCampos()}
  ${P.ia_activa ? '' : '<div class="aviso warn">Todavía no hay llave de OpenAI: los textos salen de ejemplo y no cambian con el tono ni con las instrucciones. Quien administra la guarda en <b>' + X.esc(M.nombre) + ', Configuración, IA para los copys</b>.</div>'}
  <p class="xs muted" style="margin-top:8px">Se guarda solo.</p>`;
}
function estiloDetalle() {
  const o = P.opciones, partes = [`Tono: ${tonoDe(o.tono).nombre}${o.tono === 'otro' && o.tono_texto ? ' (' + corto(o.tono_texto, 40) + ')' : ''}`];
  if ((o.instrucciones || '').trim()) partes.push('con instrucciones');
  if (P.branding) partes.push('con branding');
  return `<details class="panel resumen estilo-d" data-d="estilo" ${abierto.estilo ? 'open' : ''}><summary><h2>Opciones de copy, tono e instrucciones</h2><span class="xs muted">${X.esc(partes.join(' · '))}</span></summary>
    <div class="resumen-cuerpo"><p class="sm muted" style="margin-bottom:14px">Los cambios se aplican al pulsar «Volver a generar todo».</p>${estiloCampos()}</div></details>`;
}
async function guardarEstilo() {
  const sel = X.$('eTono');
  if (!sel) return true;      // no hay bloque de estilo en pantalla
  const n_copys = { ...(P.opciones.n_copys || {}) };
  document.querySelectorAll('[data-nc]').forEach(s => { n_copys[s.dataset.nc] = +s.value; });
  const cuerpo = { duracion_spot: P.opciones.duracion_spot, duracion_cuna: P.opciones.duracion_cuna, tono: sel.value, tono_texto: X.$('eTonoTexto').value, instrucciones: X.$('eIns').value,
    n_copys, campana: X.$('eCampana') ? X.$('eCampana').value : P.opciones.campana };
  try { await X.api(`/plan/${P.id}/opciones`, { method: 'PUT', body: cuerpo }); Object.assign(P.opciones, { tono: cuerpo.tono, tono_texto: cuerpo.tono_texto, instrucciones: cuerpo.instrucciones, n_copys, campana: cuerpo.campana }); return true; }
  catch (e) { X.toast(e.message, true); return false; }
}
function enlazarEstilo() {
  const sel = X.$('eTono'); if (!sel) return;
  const cont = () => { X.$('eInsCont').textContent = `${X.$('eIns').value.length} de 3000 letras`; };
  cont();
  const guardado = async () => { if (await guardarEstilo()) X.toast('Guardado.'); };
  sel.onchange = () => {
    X.$('eTonoDesc').textContent = tonoDe(sel.value).desc;
    X.$('eTonoTexto').classList.toggle('hide', sel.value !== 'otro');
    if (sel.value === 'otro') X.$('eTonoTexto').focus(); else guardado();      // «otro» se guarda cuando escribe cómo lo quiere
  };
  X.$('eTonoTexto').onchange = guardado;
  document.querySelectorAll('[data-nc]').forEach(s => { s.onchange = guardado; });
  if (X.$('eCampana')) X.$('eCampana').onchange = guardado;
  X.$('eIns').oninput = cont;
  X.$('eIns').onchange = guardado;
  const sube = X.$('bArchivo');
  if (sube) sube.onchange = async () => {
    const f = sube.files[0]; if (!f) return;
    if (!(await guardarEstilo())) { sube.value = ''; return; }       // primero lo que ya escribió, para no perderlo al repintar
    try { const fd = new FormData(); fd.append('archivo', f); P = await X.api(`/plan/${P.id}/branding`, { method: 'POST', form: fd }); abierto.estilo = true; pintar(); X.toast('Listo: la IA leerá ese documento.'); }
    catch (e) { X.toast(e.message, true); sube.value = ''; }
  };
  const ref = X.$('refArchivos');
  if (ref) ref.onchange = async () => {
    const fs = [...ref.files]; if (!fs.length) return;
    if (!(await guardarEstilo())) { ref.value = ''; return; }
    try {
      const fd = new FormData(); fs.forEach(f => fd.append('archivos', f));
      P = await X.api(`/plan/${P.id}/referencias`, { method: 'POST', form: fd }); abierto.estilo = true; pintar();
      X.toast(`Listo: ${fs.length === 1 ? 'se adjuntó 1 archivo' : 'se adjuntaron ' + fs.length + ' archivos'}.`);
    } catch (e) { X.toast(e.message, true); ref.value = ''; }
  };
  document.querySelectorAll('[data-refq]').forEach(b => b.onclick = async () => {
    if (!(await guardarEstilo())) return;
    try { P = await X.api(`/plan/${P.id}/referencias/${b.dataset.refq}`, { method: 'DELETE' }); abierto.estilo = true; pintar(); X.toast('Archivo quitado.'); }
    catch (e) { X.toast(e.message, true); }
  });
  const q = X.$('bQuitar');
  if (q) q.onclick = async () => {
    if (!(await guardarEstilo())) return;
    try { P = await X.api(`/plan/${P.id}/branding`, { method: 'DELETE' }); abierto.estilo = true; pintar(); X.toast('Documento quitado.'); } catch (e) { X.toast(e.message, true); }
  };
}

// --- resumen de la limpieza (se abre solo cuando toca revisarlo)
function resumen() {
  const limpio = P.estado === 'limpio';
  const hojas = P.hojas.map(h => `<tr><td><b>${X.esc(h.nombre)}</b></td>
    <td>${limpio ? `<select data-hoja="${X.esc(h.nombre)}" aria-label="Qué es la hoja ${X.esc(h.nombre)}">${Object.entries(P.tipos).map(([k, v]) => `<option value="${k}" ${k === h.tipo ? 'selected' : ''}>${X.esc(v)}</option>`).join('')}</select>` : X.esc(P.tipos[h.tipo] || h.tipo)}
      ${h.tipo !== h.tipo_detectado ? '<span class="xs muted"> (lo cambiaste)</span>' : ''}</td>
    <td>${h.total}</td><td><b>${h.jumbo}</b></td></tr>`).join('');
  // Lo que no hace falta para seguir (qué se quitó y los avisos de la lectura) queda detrás de «Mostrar detalles» para que el resumen sea corto.
  const nDetalles = (P.descartadas ? 1 : 0) + P.avisos.length + (P.ignoradas.length ? 1 : 0);
  const avisos = [...P.avisos, ...(P.ignoradas.length ? [`Hay hojas sin la tabla del plan que no pude leer: ${P.ignoradas.join(', ')}.`] : [])];
  const detalles = nDetalles ? `<details class="mas-detalles" data-d="detalles" ${abierto.detalles ? 'open' : ''}>
      <summary class="btn sm ghost"><span class="md-mostrar">Mostrar detalles</span><span class="md-ocultar">Ocultar detalles</span><span class="md-n">${nDetalles}</span></summary>
      <div class="mas-cuerpo">
        ${P.descartadas ? `<p class="sm muted">${quitadas()}</p>
          <div class="xs lista-quitadas">${P.descartadas_detalle.map(d => `<div>${X.esc(d.hoja)} · ${X.esc(d.agrupado)} · ${X.esc(d.detalle)}</div>`).join('')}${P.descartadas > P.descartadas_detalle.length ? '<div>…</div>' : ''}</div>` : ''}
        ${avisos.length ? `<div class="aviso warn"><ul>${avisos.map(a => `<li>${X.esc(a)}</li>`).join('')}</ul></div>` : ''}
      </div></details>` : '';
  const abre = abierto.resumen ?? limpio;
  return `<details class="panel resumen" data-d="resumen" ${abre ? 'open' : ''}><summary><h2>Lo que quedó de ${X.esc(M.nombre)}</h2>
      <span class="xs muted">${P.piezas.length} pieza${P.piezas.length === 1 ? '' : 's'} · ${P.descartadas} fila${P.descartadas === 1 ? '' : 's'} quitada${P.descartadas === 1 ? '' : 's'}</span></summary>
    <div class="resumen-cuerpo">
    <table class="t"><tr><th>Hoja del Excel</th><th>¿Qué es?</th><th>Filas en el archivo</th><th>Filas de ${X.esc(M.nombre)}</th></tr>${hojas}</table>
    ${detalles}
    ${limpio ? `<p class="xs muted" style="margin-top:8px">Los nombres de las hojas cambian de un cliente a otro. Si alguna quedó mal clasificada, cámbiala aquí antes de generar.</p>
      <div style="margin-top:18px;display:flex;gap:22px;flex-wrap:wrap">
        <div><label class="cap">¿Cuántos segundos dura el spot de TV?</label><input type="text" class="num-in" id="dSpot" value="${P.opciones.duracion_spot}" style="width:110px"></div>
        <div><label class="cap">¿Y la cuña de radio?</label><input type="text" class="num-in" id="dCuna" value="${P.opciones.duracion_cuna}" style="width:110px"></div></div>
      <p class="xs muted" style="margin-top:8px">Sirve para saber cuántas palabras caben en la locución (unas 2,5 por segundo).</p>` : ''}</div></details>`;
}

// --- Cuadro de materiales: los formatos que leyó del Excel y los textos que pide cada uno
const pideCm = d => [d.tipo === 'cm_spot' ? `Locución de ${d.duracion || P.opciones.duracion_spot} s` : '',
  d.tipo === 'cm_radio' ? (d.palabras ? Object.entries(d.palabras).map(([k, n]) => `${k === 'r_presentacion' ? 'Presentación' : 'Mención'}: ${n} palabras`).join(' · ') : `Guion de ${d.duracion || P.opciones.duracion_cuna} s`) : '',
  d.tipo === 'cm_coleccion' ? `${d.tarjetas || 4} tarjetas${d.portada === false ? '' : ' y portada'}` : '', d.tipo === 'cm_mail' ? (d.con_productos ? 'Mailing con los productos de los llamados' : 'Mailing con bloques') : '',
  ...Object.values(d.limites || {}).map(l => `${l.etiqueta}: ${l.max}`)].filter(Boolean).join(' · ') || 'Textos en la pieza';
// Los llamados del Excel (Easy): los productos y precios que la IA usa como material de la campaña
const llamadosDe = () => (P.piezas.find(z => (z.dinamicas[0] || {}).llamados) || { dinamicas: [{}] }).dinamicas[0].llamados;
// --- Mailing (Easy): lo que leyó del Word de la solicitud
function resumenMailing() {
  const d = (P.piezas[0] || { dinamicas: [{}] }).dinamicas[0] || {}, s = d.solicitud || {}, prods = ((d.llamados || {}).productos) || [];
  const dato = (et, v) => v ? `<div><span class="cap">${et}</span><div class="sm">${X.esc(v)}</div></div>` : '';
  const abre = abierto.resumen ?? P.estado === 'limpio';
  return `<details class="panel resumen" data-d="resumen" ${abre ? 'open' : ''}><summary><h2>La solicitud del mailing</h2>
      <span class="xs muted">${prods.length} producto${prods.length === 1 ? '' : 's'}${s.vigencia ? ' · vigencia ' + X.esc(s.vigencia) : ''}</span></summary>
    <div class="resumen-cuerpo"><div class="grid2" style="gap:14px">${dato('Nombre del mail', s.nombre)}${dato('Fecha de entrega', s.entrega)}${dato('Vigencia de la pieza', s.vigencia)}${dato('Look', s.look)}</div>
      ${s.informacion ? `<div style="margin-top:12px">${dato('Información', s.informacion)}</div>` : ''}
      ${(s.notas || []).map(n => `<div class="aviso" style="margin-top:10px">Nota del cliente, antes del producto ${n.antes + 1}: ${X.esc(n.texto)}</div>`).join('')}
      ${s.mandatorios ? `<div style="margin-top:12px">${dato('Mandatorios (van tal cual)', s.mandatorios)}</div>` : ''}
      ${prods.length ? `<div class="t-scroll" style="margin-top:14px"><table class="t"><tr><th>#</th><th>Producto</th><th>SKU</th><th>Antes</th><th>Ahora</th><th>Foto</th></tr>
        ${prods.map((p, i) => `<tr><td>${i + 1}</td><td><b>${p.url ? `<a href="${X.esc(p.url)}" target="_blank" rel="noopener noreferrer">${X.esc(p.nombre)}</a>` : X.esc(p.nombre)}</b></td><td>${X.esc(p.sku || '')}</td><td>${p.antes ? pesos(p.antes) : ''}</td><td>${p.ahora_omp ? pesos(p.ahora_omp) : ''}</td><td>${p.imagen ? 'Sí' : '<span class="tag rev">Sin foto</span>'}</td></tr>`).join('')}</table></div>` : ''}
      ${P.avisos.length ? `<div class="aviso warn" style="margin-top:12px"><ul>${P.avisos.map(a => `<li>${X.esc(a)}</li>`).join('')}</ul></div>` : ''}
      <p class="xs muted" style="margin-top:8px">Los productos y precios van tal cual en el mail y en el boceto, con su foto. La IA escribe el asunto, el preheader, el titular, la línea de apoyo, la vigencia, el cierre y el botón.</p></div></details>`;
}
function resumenCuadro() {
  const avisos = [...P.avisos, ...(P.ignoradas.length ? [`Hay hojas sin la tabla de formatos que no pude leer: ${P.ignoradas.join(', ')}.`] : [])];
  const primera = ((P.piezas[0] || {}).dinamicas || [{}])[0].dinamica;
  const formatos = primera ? P.piezas.filter(z => ((z.dinamicas[0] || {}).dinamica || {}).id === primera.id) : P.piezas;
  const filas = formatos.map(z => { const d = { ...(z.dinamicas[0] || {}), tipo: z.tipo };
    return `<tr><td>${X.esc(d.hoja_excel || z.hoja)}</td><td><b>${X.esc(d.medio || '')}</b></td><td>${X.esc(d.formato || '')}${d.objetivo ? ` <span class="tag gris">${X.esc(d.objetivo.toLowerCase())}</span>` : ''}</td><td>${X.esc(d.ratio || '')}</td><td class="xs">${X.esc(pideCm(d))}</td></tr>`; }).join('');
  const compHtml = P.estado !== 'limpio' ? resumenCompaginada() : '';
  const ll = llamadosDe();
  const llHtml = ll ? `<div class="aviso" style="margin-top:12px"><b>Llamados del Excel:</b> ${ll.productos.length} producto${ll.productos.length === 1 ? '' : 's'} con sus precios${ll.general ? ' · llamado general: «' + X.esc(ll.general) + '»' : ''}. La IA los usa como material de la campaña y el mailing pone sus productos tal cual.</div>` : '';
  const abre = abierto.resumen ?? P.estado === 'limpio';
  return `<details class="panel resumen" data-d="resumen" ${abre ? 'open' : ''}><summary><h2>Los formatos del Excel</h2>
      <span class="xs muted">${formatos.length} formato${formatos.length === 1 ? '' : 's'}${P.compaginada ? ` × ${P.compaginada.grupos.length} dinámicas = ${P.piezas.length} piezas` : ''}${P.campana_excel ? ' · ' + X.esc(P.campana_excel) : ''}</span></summary>
    <div class="resumen-cuerpo"><div class="t-scroll"><table class="t"><tr><th>Hoja</th><th>Plataforma</th><th>Formato</th><th>Proporción</th><th>Textos y caracteres que pide</th></tr>${filas}</table></div>
      ${avisos.length ? `<div class="aviso warn" style="margin-top:12px"><ul>${avisos.map(a => `<li>${X.esc(a)}</li>`).join('')}</ul></div>` : ''}${llHtml}${compHtml}
      <p class="xs muted" style="margin-top:8px">Los límites de caracteres salen de las especificaciones de cada fila del Excel.</p>
      ${P.estado === 'limpio' && formatos.some(z => z.tipo === 'cm_spot' && !(z.dinamicas[0] || {}).duracion) ? `<div style="margin-top:12px"><label class="cap">El Excel no dice cuánto dura ${formatos.filter(z => z.tipo === 'cm_spot' && !(z.dinamicas[0] || {}).duracion).map(z => z.dinamicas[0].formato).join(', ')}. ¿Cuántos segundos?</label><input type="text" class="num-in" id="dSpot" value="${P.opciones.duracion_spot}" style="width:110px"><input type="hidden" id="dCuna" value="${P.opciones.duracion_cuna}"></div>` : ''}</div></details>`;
}

// --- Tarjeta: de qué generaciones sale la PPT
const cadenaNombre = c => (c || '').charAt(0).toUpperCase() + (c || '').slice(1);
function resumenTarjeta() {
  const ds = P.piezas.filter(z => z.tipo === 'tarjeta').length;
  return `<details class="panel resumen" data-d="resumen" ${abierto.resumen ? 'open' : ''}><summary><h2>De dónde sale esta PPT</h2>
      <span class="xs muted">${ds} dinámica${ds === 1 ? '' : 's'} · ${P.generaciones.map(g => cadenaNombre(g.cadena)).join(' y ')}</span></summary>
    <div class="resumen-cuerpo">
      <table class="t"><tr><th>Cadena</th><th>Generación</th><th>Dinámicas</th><th></th></tr>
        ${P.generaciones.map(g => `<tr><td><b>${X.esc(cadenaNombre(g.cadena))}</b></td><td>${X.esc(g.nombre)}</td><td>${g.dinamicas}</td><td style="white-space:nowrap"><button class="btn sm ghost" type="button" data-excel="${g.id}" data-cadena="${X.esc(cadenaNombre(g.cadena))}">Descargar Excel</button> <a class="btn sm ghost" href="#/generar/${g.id}">Abrir la generación</a></td></tr>`).join('')}</table>
      ${P.avisos.map(a => `<div class="aviso warn">${X.esc(a)}</div>`).join('')}
      <p class="xs muted" style="margin-top:10px">Las dinámicas y sus capturas se copiaron al armar la PPT. Si cambias algo en la generación, arma otra PPT.</p></div></details>`;
}
async function vistaListaTarjeta() {
  const [items, trabajos] = await Promise.all([X.api('/plan?cliente=tarjeta'), X.api('/trabajos')]);
  const EST = { limpio: 'Por revisar', generando: 'Por revisar', listo: 'Por revisar', error: 'Con error' };
  const listas = trabajos.filter(t => ['revision', 'exportada'].includes(t.estado) && ['jumbo', 'metro'].includes(t.cadena));
  const op = t => `<option value="${t.id}">${X.esc((t.nombre || '').replace(/^[^·]+· /, '') || 'Generación ' + t.id)} · ${X.fecha(t.creada_en, true)}</option>`;
  X.shell(`${X.tit('Tarjeta Cencosud', 'PPT de <b>ofertas</b>')}
    <p class="muted" style="margin:10px 0 22px">Elige una campaña ya verificada.</p>
    ${listas.length ? `<div class="panel" style="margin-bottom:22px"><div class="cap">Armar una PPT nueva</div>
      <div class="grid2" style="margin-top:10px">
        <div class="field"><label for="gJumbo">Jumbo</label><select id="gJumbo"><option value="">Sin Jumbo</option>${listas.filter(t => t.cadena === 'jumbo').map(op).join('')}</select></div>
        <div class="field"><label for="gMetro">Metro</label><select id="gMetro"><option value="">Sin Metro</option>${listas.filter(t => t.cadena === 'metro').map(op).join('')}</select></div></div>
      <div class="guia-bot"><button class="btn p" id="armarPpt" disabled>Armar la PPT</button></div></div>`
      : `<div style="margin-bottom:22px">${X.vacio({ icono: 'plan', titulo: 'Todavía no hay generaciones listas', texto: 'Cuando verifiques las dinámicas de una generación, aparece aquí para armar la PPT.', accion: { texto: 'Nueva campaña', clic: '[data-campana]' }, chico: true })}</div>`}
    <h2 class="s" style="margin:0 0 12px">PPT anteriores</h2>
    ${items.length ? `<div class="t-scroll"><table class="t apila"><tr><th>Cuándo</th><th>PPT</th><th>Quién</th><th>Piezas</th><th>Estado</th><th></th></tr>
      ${items.map(p => `<tr><td class="xs">${X.fecha(p.creado_en, true)}</td><td><b>${X.esc(p.nombre)}</b></td><td data-l="Quién">${X.esc(p.autor || '')}</td><td data-l="Piezas">${p.piezas}</td>
        <td data-l="Estado">${X.esc(p.aprobado ? 'Aprobada' : EST[p.estado] || p.estado)}</td><td class="der" style="white-space:nowrap">${p.aprobado ? `<a class="btn sm ghost" href="/api/plan/${p.id}/ppt">Descargar PPT</a> ` : ''}<a class="btn sm ghost" href="#/ppt/${p.id}">Abrir</a></td></tr>`).join('')}</table></div>`
      : X.vacio({ icono: 'plan', titulo: 'Todavía no has armado ninguna PPT', texto: listas.length ? 'Elige una campaña ya verificada arriba y arma la primera.' : 'Cuando una campaña esté verificada, la armas aquí.', accion: listas.length ? { texto: 'Armar una PPT', ir: '#gJumbo' } : null, chico: true })}`, 'ppt');
  const j = X.$('gJumbo'), m = X.$('gMetro'), b = X.$('armarPpt');
  if (!b) return;
  const g = +((location.hash.match(/[?&]g=(\d+)/) || [])[1] || 0), pre = listas.find(t => t.id === g);
  if (pre) (pre.cadena === 'jumbo' ? j : m).value = String(pre.id);
  const medir = () => { b.disabled = !(j.value || m.value); };
  j.onchange = m.onchange = medir; medir();
  b.onclick = async () => {
    const a = +(j.value || m.value), o = j.value && m.value ? +m.value : null;
    b.disabled = true; b.textContent = 'Armando…';
    try { const r = await X.api('/plan/tarjeta', { method: 'POST', body: { campana_id: a, otra_id: o } }); X.go('#/ppt/' + r.id); }
    catch (e) { X.toast(e.message, true); b.disabled = false; b.textContent = 'Armar la PPT'; }
  };
}

// --- piezas
function listaPiezas() {
  if (!P.piezas.length) return X.vacio({ icono: 'vacio', titulo: 'No hay piezas', texto: esTarjeta() ? 'La generación no trae dinámicas confirmadas.' : 'El archivo no trae filas de ' + X.esc(M.nombre) + ' en las hojas que pude leer.', accion: { texto: esTarjeta() ? 'Volver a las PPT' : 'Subir otro Excel', href: esTarjeta() ? '#/ppt' : RUTA() }, margen: '20px' });
  let out = `<div class="piezas-cab"><h2 class="s" style="margin:0">Las piezas</h2>${P.piezas.some(z => z.con_copy && z.copy) ? '<span><button class="enlace" id="abrirTodas">Abrir todas</button> · <button class="enlace" id="cerrarTodas">Cerrar todas</button></span>' : ''}</div>`;
  let hoja = null;
  P.piezas.forEach(z => {
    if (z.hoja !== hoja) { hoja = z.hoja; out += `<h3 class="hoja-t">${esTarjeta() || (z.dinamicas[0] || {}).dinamica ? X.esc(hoja) : `Hoja «${X.esc(hoja)}»`}</h3>`; }
    out += tarjeta(z);
  });
  return out;
}

const tipoDe = z => {
  const d = z.dinamicas[0] || {};
  if (d.biblia === 'cuadro') return `${d.medio || ''} · ${d.formato || ''}${d.objetivo ? ' · ' + d.objetivo.toLowerCase() : ''}`;
  if (z.tipo === 'tarjeta') return `${z.tipo_nombre} · ${cadenaNombre(d.cadena)}`;
  return z.tipo_nombre + (['spot', 'cuna', 'digital', 'social', 'whatsapp'].includes(z.tipo) ? (esDescuento(d) ? ' · dinámica de descuento' : d.llamado ? ' · varias marcas' : ' · producto') : '');
};
const tituloDe = z => {
  if ((z.dinamicas[0] || {}).biblia === 'cuadro') return `${z.dinamicas[0].nomenclatura} · ${z.tipo_nombre}`;
  if (z.tipo === 'tarjeta') return corto((z.dinamicas[0] || {}).nombre || z.titulo, 80);
  if (z.tipo === 'tarjeta_portada') return z.titulo;
  if (z.tipo === 'mail') return `${z.dinamicas.length} bloque${z.dinamicas.length === 1 ? '' : 's'}: ${corto(z.dinamicas.map(d => d.llamado ? 'llamado' : d.nombre).join(', '), 70)}`;
  const d = z.dinamicas[0] || {};
  return corto(d.llamado ? d.texto.split(/(?<=[.!?])\s/)[0] : d.nombre, 80);
};
const previaDe = z => {
  if (!z.con_copy) return 'Esta hoja no lleva texto: solo se limpió y va en el Excel.';
  if (z.estado === 'error') return z.mensaje;
  if (!z.copy) return 'Todavía sin texto.';
  const c = z.copy;
  if (z.tipo === 'tarjeta') return corto([c.porcentaje, c.descripcion].filter(Boolean).join('  →  '), 120);
  if (z.tipo === 'tarjeta_portada') return corto([c.hasta, c.vigencia].filter(Boolean).join('  →  '), 120);
  if (/^cm_/.test(z.tipo)) return corto(z.campos.map(f => c[f.clave]).filter(Boolean).slice(0, 2).join('  →  '), 120);
  return corto(z.tipo === 'digital' ? [c.ap_titular, c.pr_titular].filter(Boolean).join('  →  ') : z.tipo === 'social' ? [c.vp_titulo, c.sr_1_pantalla].filter(Boolean).join('  →  ') : z.tipo === 'whatsapp' ? [c.titular, c.oferta].filter(Boolean).join('  →  ') : z.tipo === 'mail' ? c.asunto : c.locucion, 120);
};

function etiquetas(z) {
  if (!z.con_copy) return '<span class="tag gris">Solo limpieza</span>';
  if (z.estado === 'error') return '<span class="tag no">No se pudo escribir</span>';
  if (z.estado === 'pendiente') return '<span class="tag gris">Sin escribir</span>';
  const [cl, tx] = ORIGEN[z.origen] || ['gris', ''];
  return `${z.alternativas.length > 1 ? `<span class="tag gris">Opción ${z.slot + 1} de ${z.alternativas.length}</span>` : ''}<span class="tag ${cl}">${tx}</span>${z.avisos.length ? '<span class="tag rev">Revisar</span>' : ''}`;
}

function datosMatriz(z) {
  const d = z.dinamicas[0] || {};
  let cuerpo;
  if (z.tipo === 'tarjeta') {
    const oferta = d.pague && d.lleve ? `Paga ${d.pague} lleva ${d.lleve}` : d.descuento ? `${d.descuento}% de descuento` : '';
    cuerpo = `<div class="dato"><div class="cap">${X.esc(cadenaNombre(d.cadena))} · ${X.esc(d.nomenclatura || 'sin nomenclatura')}</div>
      <div class="sm"><b>${X.esc(d.nombre)}</b></div>
      <div class="xs muted">${[oferta, d.pvp_tmc ? 'Con tarjeta ' + pesos(d.pvp_tmc) : '', d.vigencia ? 'vigencia ' + X.esc(String(d.vigencia).toLowerCase()) : '', d.con_captura ? 'con captura de la oferta' : 'sin captura'].filter(Boolean).join(' · ')}</div>
      ${d.legales ? `<div class="xs muted">Legales: ${X.esc(corto(d.legales, 220))}</div>` : ''}</div>`;
  } else {
    cuerpo = `<div class="dato"><div class="sm">Se calcula con las ${d.n || ''} dinámicas de ${(d.cadenas || []).map(cadenaNombre).join(' y ')}: el descuento más alto y la vigencia que más se repite.</div></div>`;
  }
  return `<details class="datos" data-d="d${z.id}" ${abierto['d' + z.id] ? 'open' : ''}><summary>De dónde sale: datos de la matriz</summary>${cuerpo}</details>`;
}
function datosCuadro(z) {
  const d = z.dinamicas[0] || {};
  const obs = d.observaciones && !/^https?:/i.test(d.observaciones) ? `<div class="nota-d">Observación del cliente: ${X.esc(d.observaciones)}</div>` : '';
  const guia = /^https?:\/\//i.test(d.observaciones || '') ? ` · <a href="${X.esc(d.observaciones)}" target="_blank" rel="noopener noreferrer">guía de la plataforma</a>` : '';
  return `<details class="datos" data-d="d${z.id}" ${abierto['d' + z.id] ? 'open' : ''}><summary>De dónde sale: la fila del Excel</summary><div class="dato">
    <div class="cap">Hoja ${X.esc(z.hoja)} · ${X.esc(d.medio || '')} · ${X.esc(d.formato || '')}</div>
    <div class="xs muted">${[d.objetivo ? 'objetivo ' + X.esc(d.objetivo.toLowerCase()) : '', d.proveedor ? X.esc(d.proveedor) : '', d.detalle ? X.esc(d.detalle) : '', d.ratio ? 'proporción ' + X.esc(d.ratio) : '', d.duracion && ['cm_spot', 'cm_radio'].includes(z.tipo) ? d.duracion + ' segundos' : '', d.ciudad ? X.esc(d.ciudad) : '', d.entrega ? 'entrega: ' + X.esc(d.entrega) : '', d.pauta ? 'pauta: ' + X.esc(d.pauta) : '', d.manual ? 'sumado en la plataforma' : ''].filter(Boolean).join(' · ')}${guia}</div>
    ${d.especificaciones ? `<div class="xs muted" style="white-space:pre-line;margin-top:6px">${X.esc(corto(d.especificaciones, 900))}</div>` : ''}${obs}</div></details>`;
}
function datosExcel(z) {
  if (esTarjeta()) return datosMatriz(z);
  if ((z.dinamicas[0] || {}).biblia === 'cuadro') return datosCuadro(z);
  const filas = z.dinamicas.map((d, i) => `<div class="dato">
    <div class="cap">${z.dinamicas.length > 1 ? `Bloque ${i + 1} · ` : ''}${esDescuento(d) ? 'Dinámica de descuento' : d.llamado ? 'Llamado de varias marcas' : 'Producto'}${d.seccion ? ` · sección ${X.esc(d.seccion)}` : ''}</div>
    <div class="sm"><b>${X.esc(d.llamado ? d.texto : d.nombre)}</b></div>
    ${d.apoyo.length ? `<div class="xs muted">Incluye: ${d.apoyo.map(X.esc).join(', ')}</div>` : ''}
    <div class="xs muted">${[d.pvp_regular ? 'Regular ' + pesos(d.pvp_regular) : '', d.pvp_oferta ? 'Oferta ' + pesos(d.pvp_oferta) : '', d.pvp_tmc ? 'Con tarjeta ' + pesos(d.pvp_tmc) : '',
        d.unidades !== '' && d.unidades != null ? X.esc(d.unidades) + ' unidades' : '', d.garantia ? 'garantía ' + X.esc(String(d.garantia).toLowerCase()) : '', d.vigencia ? 'vigencia ' + X.esc(String(d.vigencia).toLowerCase()) : ''].filter(Boolean).join(' · ')}</div>
    ${d.legales ? `<div class="xs muted">Legales del cliente: ${X.esc(corto(d.legales, 220))}</div>` : ''}
    ${d.obs_agencia ? `<div class="nota-d">Nota del cliente para la agencia: ${X.esc(d.obs_agencia)}</div>` : ''}</div>`).join('');
  return `<details class="datos" data-d="d${z.id}" ${abierto['d' + z.id] ? 'open' : ''}><summary>De dónde sale: datos del Excel</summary>${filas}</details>`;
}

const conIA = z => z.ia !== false;      // en Tarjeta el texto sale de la matriz: sin IA
function campo(z, c) {
  const v = X.esc(z.copy[c.clave] || ''), id = `f${z.id}-${c.clave}`, ayuda = c.ayuda || ayudaDe(c.clave, z), max = c.limite ? c.max : MAXIMO[c.clave];
  // Los textos cortos también van en una caja que crece, para que se lea completo lo que escribió la IA (sin saltos de línea).
  const filas = c.multilinea ? (/locucion$/.test(c.clave) ? 5 : c.max && c.max <= 120 ? 2 : 3) : Math.max(2, Math.ceil((z.copy[c.clave] || '').length / (z.tipo === 'digital' ? 30 : 44)));
  const ia = !conIA(z) ? '' : `<button type="button" class="aj-btn" data-aj="${c.clave}" aria-expanded="false" aria-controls="aj${z.id}-${c.clave}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/></svg>Ajustar con IA</button>`;
  const form = !conIA(z) ? '' : `<div class="aj-form hide" id="aj${z.id}-${c.clave}" data-ajf="${c.clave}"><textarea rows="2" maxlength="600" aria-label="Qué quieres cambiar en «${X.esc(c.etiqueta)}»" placeholder="Qué quieres distinto en este texto. Por ejemplo: más corto, que arranque con el precio."></textarea>
    <div class="acciones"><button type="button" class="btn sm k" data-ajok="${c.clave}" disabled>Ajustar este texto</button><button type="button" class="btn sm ghost" data-ajno="${c.clave}">Cancelar</button></div>
    <p class="xs muted">La IA cambia solo este texto. Lo de antes queda en «Versiones anteriores».</p></div>`;
  return `<div class="cf-c"><div class="cf-et"><label for="${id}">${X.esc(c.etiqueta)}</label>${ia}</div>${ayuda ? `<p class="ayuda">${X.esc(ayuda)}</p>` : ''}` + (c.clave === 'ci_url'
    ? `<input type="text" id="${id}" data-k="${c.clave}" value="${v}">` : `<textarea id="${id}" data-k="${c.clave}" rows="${filas}" ${c.multilinea ? '' : 'data-linea'}>${v}</textarea>`)
    + (c.palabras ? `<div class="xs muted" data-pal="${c.clave}:${c.palabras}"></div>` : max ? `<div class="xs muted" data-max="${c.clave}:${max}"></div>` : '') + form + '</div>';
}

function grupos(z) {
  const g = {};
  z.campos.forEach(c => (g[c.grupo] = g[c.grupo] || []).push(c));
  return Object.entries(g);
}

function tituloGrupo(z, nombre) {
  const m = nombre.match(/^Bloque (\d+)$/);
  if (!m) return nombre;
  const d = z.dinamicas[+m[1] - 1] || {};
  return `Bloque ${m[1]} · ${esDescuento(d) ? corto(d.nombre, 48) : d.llamado ? 'Llamado de varias marcas' : corto(d.nombre, 48)}`;
}

function acciones(z) {
  const d0 = z.dinamicas[0] || {};
  const seg = z.tipo === 'spot' ? P.opciones.duracion_spot : z.tipo === 'cuna' ? P.opciones.duracion_cuna : z.tipo === 'cm_spot' ? (d0.duracion || P.opciones.duracion_spot)
    : z.tipo === 'cm_radio' && !d0.palabras ? (d0.duracion || P.opciones.duracion_cuna) : 0;
  const varios = z.campos.length > 1 && z.ia !== false;      // con un solo texto (spot, cuña) el botón del propio texto ya es el ajuste con IA
  return `${seg ? `<div class="cont" data-cont="${Math.round(seg * 2.5)}" data-seg="${seg}"></div>` : ''}
    ${z.avisos.filter(a => !(seg && /palabras/.test(a))).map(a => `<div class="aviso warn">${X.esc(a)}</div>`).join('')}
    <div class="acciones"><button class="btn sm p" data-guardar="${z.id}" disabled>Guardar cambios</button>
      ${z.tipo === 'spot' || z.tipo === 'cuna' ? `<a class="btn sm" data-word="${z.id}" href="/api/plan/${P.id}/piezas/${z.id}/word">Descargar Word</a>` : ''}
      ${z.ia === false ? '' : `<button class="btn sm ghost" data-otra="${z.id}" title="Reescribe esta opción completa, distinta a las otras, sin instrucciones tuyas">Otra propuesta distinta</button>`}
      <span class="xs sin-guardar hide" data-sin-guardar="${z.id}">Hay cambios sin guardar.</span></div>
    ${varios ? `<details class="otra otra-d" data-d="o${z.id}" ${abierto['o' + z.id] ? 'open' : ''}><summary>Pedirle a la IA un cambio en toda la pieza</summary>
      <p class="ayuda">Para cambiar un solo texto usa «Ajustar con IA» junto a ese texto. Aquí describes un cambio que toca varios: la IA reescribe toda la pieza y lo anterior queda en «Versiones anteriores».</p>
      <textarea id="ind${z.id}" rows="3" maxlength="600" data-ind="${z.id}" placeholder="Por ejemplo: Arranca con el precio. Quita la palabra «imperdible». Que quede en 20 palabras."></textarea>
      <div class="chips" aria-label="Ideas para empezar">${(CUADRO ? IDEAS_CM : IDEAS).map(i => `<button type="button" class="chip" data-idea="${z.id}" data-t="${X.esc(i[1])}">${X.esc(i[0])}</button>`).join('')}</div>
      <div class="acciones" style="margin-top:12px"><button class="btn sm k" data-regen="${z.id}" disabled>Proponer otra versión con esto</button>
        <span class="xs muted" data-indcont="${z.id}"></span></div></details>` : ''}`;
}
// Ideas rápidas para el cuadro de instrucciones: se suman al texto, para que no haya que escribirlas.
const IDEAS = [['Más corto', 'Hazlo más corto.'], ['Más cercano', 'Hazlo más cercano y conversacional.'], ['Empezar con el precio', 'Que arranque con el precio.'],
  ['Sin exclamaciones', 'Quita los signos de exclamación.'], ['Nombrar la Tarjeta Cencosud', 'Menciona la Tarjeta Cencosud.']];
const IDEAS_CM = [['Más corto', 'Hazlo más corto.'], ['Más emotivo', 'Hazlo más emotivo y cercano.'], ['Nombrar la campaña', 'Menciona el nombre de la campaña.'],
  ['Sin exclamaciones', 'Quita los signos de exclamación.'], ['Invitar a la tienda', 'Cierra invitando a la tienda o a la página.']];

function versiones(z) {
  if (!z.versiones.length) return '';
  return `<details class="vers" data-d="v${z.id}" ${abierto['v' + z.id] ? 'open' : ''}><summary>Versiones anteriores (${z.versiones.length})</summary>
    <p class="xs muted" style="margin:2px 0 10px">Cada vez que pides otra propuesta, la anterior se guarda aquí. Elige «Usar esta versión» para volver a ella; la que está puesta ahora también queda guardada.</p>
    ${z.versiones.map(v => `<div class="ver"><div><div class="xs muted"><b>${X.fecha(v.ts, true)}</b> · ${X.esc(ORIGEN_V[v.origen] || '')}</div><div class="sm">${X.esc(v.resumen)}</div></div>
      <button class="btn sm ghost" data-restaurar="${z.id}:${v.n}">Usar esta versión</button></div>`).join('')}</details>`;
}

function opcionesHtml(z) {
  if (z.alternativas.length < 2) return '';
  return `<div class="opciones" role="group" aria-label="Opciones de copy de esta pieza"><div class="xs muted">Opciones de copy · la elegida es la que va en el plan y en el Excel</div>
    <div class="op-fila">${z.alternativas.map(a => `<button type="button" class="op ${a.slot === z.slot ? 'on' : ''}" data-opcion="${a.slot}" aria-pressed="${a.slot === z.slot}"><b>Opción ${a.slot + 1}${a.slot === z.slot ? ' · elegida' : ''}</b><span>${X.esc(corto(a.resumen, 110))}</span></button>`).join('')}</div></div>`;
}
function diagramaciones(z) {
  if (!z.diagramaciones) return '';
  return `<div class="diag"><div class="xs muted">Diagramación · ${z.diag_elegida ? 'la elegiste tú' : 'la que sugiere el plan para esta campaña'}</div>
    <div class="chips">${z.diagramaciones.map((n, i) => `<button type="button" class="chip ${i === z.diag ? 'on' : ''}" data-diag="${i}" aria-pressed="${i === z.diag}">${X.esc(n.nombre)}</button>`).join('')}</div>
    <p class="xs muted diag-desc">${X.esc(z.diagramaciones[z.diag].desc)}</p>
    <button type="button" class="btn sm ghost" data-diag="sig">Otra propuesta de diagramación</button></div>`;
}

function cuerpo(z) {
  if (!z.con_copy) return `<div class="pz-cuerpo"><p class="sm muted">Esta hoja no lleva texto de propuesta: solo se limpió y va en el Excel.</p>${datosExcel(z)}</div>`;
  if (z.estado === 'error') return `<div class="pz-cuerpo"><div class="aviso warn">${X.esc(z.mensaje)}</div><button class="btn sm" data-regen="${z.id}">Intentar de nuevo</button>${datosExcel(z)}</div>`;
  if (!z.copy) return `<div class="pz-cuerpo">${P.estado === 'limpio' ? '<p class="sm muted">Todavía sin propuesta. Pulsa «Generar propuestas» arriba.</p>'
    : `<p class="sm muted">Esta pieza todavía no tiene propuesta (el plan es de antes de que este medio llevara texto).</p><button class="btn sm k" data-regen="${z.id}">Escribir la propuesta de esta pieza</button>`}${datosExcel(z)}</div>`;
  const wfT = z.formatos && z.formatos.length ? `<div class="wf-tarjeta">${z.formatos.map(f => `<figure class="${f}"><button class="wf" data-ver="${z.id}" data-formato="${f}" aria-label="Ver ${f === 'historia' ? 'la historia' : 'el post'} grande"><img data-api-src="/api/plan/${P.id}/piezas/${z.id}/wireframe.png?formato=${f}&ancho=${f === 'historia' ? 360 : 420}&v=${z.version}" alt="Boceto en grises: ${f === 'historia' ? 'historia' : 'post'} de ${X.esc(z.titulo)}"></button><figcaption class="xs muted">${f === 'historia' ? 'Historia · 1080x1920' : 'Post · 1080x1080'}</figcaption></figure>`).join('')}</div>
    <p class="xs muted" style="margin-top:6px">Bocetos en grises con los elementos fijos de la marca. Clic para verlos grandes. Se actualizan al guardar.</p>` : '';
  const wf = z.wireframe && wfT ? wfT : z.wireframe ? `<div class="wf-bloque ${z.tipo}${/^cm_/.test(z.tipo) ? ' cm' : ''}"><button class="wf" data-ver="${z.id}" aria-label="Ver el boceto grande"><img data-api-src="/api/plan/${P.id}/piezas/${z.id}/wireframe.png?v=${z.version}" alt="Boceto en grises de ${X.esc(z.titulo)}"></button>
    <p class="xs muted" style="margin-top:6px">Boceto en grises: muestra dónde va cada texto, sin diseño. Clic para verlo grande. Se actualiza al guardar.</p>${diagramaciones(z)}</div>` : '';
  const g = grupos(z);
  const gr = ([n, cs]) => `<section class="cf-g"><h4>${X.esc(tituloGrupo(z, n))}</h4>${GRUPO_AYUDA[n] ? `<p class="ayuda">${X.esc(GRUPO_AYUDA[n].replace('{marca}', M.nombre))}</p>` : ''}${cs.map(c => campo(z, c)).join('')}</section>`;
  const pie = `${acciones(z)}${versiones(z)}${datosExcel(z)}`;
  if (z.formatos && z.formatos.length) return `<div class="pz-cuerpo tarjeta-cols"><div>${opcionesHtml(z)}${g.map(gr).join('')}${pie}</div><div class="wf-bloque tarjeta">${wf}</div></div>`;
  if (z.tipo === 'digital') return `<div class="pz-cuerpo">${opcionesHtml(z)}${wf}<div class="tres-col">${g.map(gr).join('')}</div>${pie}</div>`;
  if (z.tipo === 'social' || (/^cm_/.test(z.tipo) && z.wireframe)) return `<div class="pz-cuerpo mail-cols"><div>${opcionesHtml(z)}${g.map(gr).join('')}${pie}</div>${wf}</div>`;
  if (z.tipo === 'whatsapp') return `<div class="pz-cuerpo">${opcionesHtml(z)}<div class="wa-cols"><div>${g.map(gr).join('')}${pie}</div>${wf}</div></div>`;
  if (z.tipo === 'mail') {
    const orden = [...g.filter(([n]) => n !== 'Cierre'), ...g.filter(([n]) => n === 'Cierre')];
    return `<div class="pz-cuerpo mail-cols"><div>${opcionesHtml(z)}${orden.map(gr).join('')}${pie}</div>${wf}</div>`;
  }
  return `<div class="pz-cuerpo"><div class="una-col">${opcionesHtml(z)}${g.map(gr).join('')}${pie}</div></div>`;
}

function tarjeta(z) {
  const abre = abierto[z.id] ? 'open' : '';
  return `<details class="pz" data-z="${z.id}" ${abre}><summary>
      <span class="pz-ico"><svg viewBox="0 0 24 24">${ICONO[z.tipo] || ICONO.otro}</svg></span>
      <span class="pz-tit"><b>${X.esc(tipoDe(z))}</b><span class="pz-sub">${X.esc(tituloDe(z))}</span><span class="pz-prev">${X.esc(previaDe(z))}</span></span>
      <span class="pz-est">${etiquetas(z)}</span><span class="pz-chev" aria-hidden="true"></span></summary>${cuerpo(z)}</details>`;
}

// ---------------------------------------------------------------- eventos
function contar(raiz) {
  raiz.querySelectorAll('[data-cont]').forEach(c => {
    const t = raiz.querySelector('[data-k="locucion"]'); if (!t) return;
    const n = palabras(t.value), obj = +c.dataset.cont, largo = n > obj * 1.2;
    c.textContent = `${n} palabras. Para ${c.dataset.seg} segundos caben unas ${obj}${largo ? ': conviene recortar el texto.' : '.'}`;
    c.classList.toggle('alto', largo);
  });
  raiz.querySelectorAll('[data-pal]').forEach(c => {      // la radio por palabras (señales horarias): presentación y mención
    const [k, max] = c.dataset.pal.split(':'), t = raiz.querySelector(`[data-k="${k}"]`); if (!t) return;
    const n = palabras(t.value); c.textContent = `${n} de ${max} palabras${n > +max ? ': pasa lo que pide el Excel.' : ''}`;
    c.style.color = n > +max ? '#B26A00' : '';
  });
  raiz.querySelectorAll('[data-max]').forEach(c => {
    const [k, max] = c.dataset.max.split(':'), t = raiz.querySelector(`[data-k="${k}"]`); if (!t) return;
    const n = t.value.length; c.textContent = `${n} de ${max} ${CUADRO ? 'caracteres' : 'letras'}${n > +max ? (CUADRO ? ': pasa el límite que pide el Excel para este formato.' : ': es largo, puede cortarse en la bandeja.') : ''}`;
    c.style.color = n > +max ? '#B26A00' : '';
  });
}

const ajustar = t => { if (t.offsetParent) { t.style.height = 'auto'; t.style.height = (t.scrollHeight + 2) + 'px'; } };

// El boceto del mail se queda a la vista y se mueve a la parte que se está leyendo: en el del plan de medios, la portada, cada bloque y el cierre;
// en el del cuadro de materiales (y los mailings de Easy), cada texto.
const _seguir = new Map();
let _raf = 0;
addEventListener('scroll', () => { if (_raf) return; _raf = requestAnimationFrame(() => { _raf = 0; _seguir.forEach(f => f()); }); }, { passive: true, capture: true });
async function seguirMail(sec, z) {
  const cm = z.tipo === 'cm_mail';
  const caja = sec.querySelector(cm ? '.wf-bloque.cm' : '.wf-bloque.mail'), img = caja && caja.querySelector('img'), btn = caja && caja.querySelector('.wf');
  if (!caja) return;
  let mapa;
  try { mapa = await X.api(`/plan/${P.id}/piezas/${z.id}/wireframe-mapa?v=${z.version}`); } catch { return; }
  const marca = document.createElement('span'); marca.className = 'wf-mark'; marca.hidden = true; btn.appendChild(marca);
  const grupos = cm ? [...sec.querySelectorAll('.cf-c')].map(el => ({ el, rango: mapa.campos[el.querySelector('[data-k]')?.dataset.k], esBloque: true })).filter(g => g.rango)
    : [...sec.querySelectorAll('.cf-g')].map(g => {
    const m = g.querySelector('h4').textContent.match(/^Bloque (\d+)/);
    return { el: g, rango: m ? mapa.bloques[+m[1] - 1] : /^Cierre/.test(g.querySelector('h4').textContent) ? mapa.cierre : mapa.portada, esBloque: !!m };
  }).filter(g => g.rango);
  let activo = null;
  const mover = () => {
    if (!sec.isConnected) return _seguir.delete(z.id);
    if (!sec.open || !caja.offsetParent) return;
    const linea = innerHeight * 0.4;
    let mejor = null, d = Infinity;
    for (const g of grupos) {
      const r = g.el.getBoundingClientRect();
      const dist = r.top <= linea && r.bottom >= linea ? 0 : Math.min(Math.abs(r.top - linea), Math.abs(r.bottom - linea));
      if (dist < d) { d = dist; mejor = g; }
    }
    if (!mejor || mejor === activo) return;
    activo = mejor;
    const [a, b] = mejor.rango;
    marca.hidden = !mejor.esBloque;
    marca.style.top = (a * 100) + '%'; marca.style.height = ((b - a) * 100) + '%';
    caja.scrollTo({ top: Math.max(0, a * img.clientHeight - 14), behavior: 'smooth' });
  };
  _seguir.set(z.id, mover);
  mover();
}

function enlazarTarjeta(sec) {
  const z = P.piezas.find(p => p.id === +sec.dataset.z); if (!z) return;
  contar(sec);
  sec.addEventListener('toggle', e => { if (e.target === sec) { abierto[z.id] = sec.open; if (sec.open) sec.querySelectorAll('textarea').forEach(ajustar); } });
  sec.querySelectorAll('textarea').forEach(ajustar);
  sec.querySelectorAll('textarea[data-linea]').forEach(t => t.addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); }));
  sec.querySelectorAll('details.datos, details.vers').forEach(d => d.addEventListener('toggle', () => { abierto[d.dataset.d] = d.open; }));
  sec.querySelectorAll('[data-k]').forEach(i => i.addEventListener('input', () => {
    if (i.tagName === 'TEXTAREA') ajustar(i);
    sec.querySelector('[data-guardar]').disabled = false; contar(sec);
    sec.querySelector('[data-sin-guardar]')?.classList.remove('hide');
    const w = sec.querySelector('[data-word]'); if (w) w.setAttribute('disabled', '');
  }));
  const g = sec.querySelector('[data-guardar]');
  if (g) g.onclick = async () => {
    const campos = {}; sec.querySelectorAll('[data-k]').forEach(i => campos[i.dataset.k] = i.value);
    g.disabled = true; g.textContent = 'Guardando…';
    try { reemplazar(z.id, await X.api(`/plan/${P.id}/piezas/${z.id}`, { method: 'PUT', body: { campos } })); X.toast('Guardado.'); }
    catch (e) { X.toast(e.message, true); g.disabled = false; g.textContent = 'Guardar cambios'; }
  };
  // otra propuesta: con lo que la persona pidió cambiar (r) o sin instrucciones (otra). Si había cambios sin guardar en la pieza,
  // se guardan antes: la IA parte del texto que la persona ve, no de uno anterior.
  const ind = sec.querySelector('[data-ind]'), r = sec.querySelector('[data-regen]'), otra = sec.querySelector('[data-otra]');
  const pendiente = async () => {      // si hay cambios sin guardar, se guardan antes: la IA y los cambios de opción parten de lo que la persona ve
    const gd = sec.querySelector('[data-guardar]');
    if (gd && !gd.disabled) { const campos = {}; sec.querySelectorAll('[data-k]').forEach(i => campos[i.dataset.k] = i.value); await X.api(`/plan/${P.id}/piezas/${z.id}`, { method: 'PUT', body: { campos } }); }
  };
  const pedir = async (texto, boton, rotulo) => {
    boton.disabled = true; boton.textContent = 'Escribiendo…';
    try {
      await pendiente();
      const nueva = await X.api(`/plan/${P.id}/piezas/${z.id}/regenerar`, { method: 'POST', body: { indicacion: texto } });
      abierto['v' + z.id] = true; reemplazar(z.id, nueva); X.toast('Listo: hay una propuesta nueva. La anterior quedó en «Versiones anteriores».');
    } catch (e) { X.toast(e.message, true); boton.disabled = false; boton.textContent = rotulo; }
  };
  if (ind && r) {
    const medir = () => { r.disabled = !ind.value.trim(); sec.querySelector('[data-indcont]').textContent = ind.value.length > 450 ? `${ind.value.length} de 600 letras` : ''; };
    ind.addEventListener('input', medir);
    sec.querySelectorAll('[data-idea]').forEach(b => b.onclick = () => { ind.value = (ind.value.trim() ? ind.value.trim() + ' ' : '') + b.dataset.t; ind.focus(); medir(); });
    r.onclick = () => pedir(ind.value.trim(), r, 'Proponer otra versión con esto');
  } else if (r) r.onclick = () => pedir('', r, 'Intentar de nuevo');   // pieza con error: «Intentar de nuevo»
  if (otra) otra.onclick = () => pedir('', otra, 'Otra propuesta distinta, sin instrucciones');
  sec.querySelectorAll('[data-restaurar]').forEach(b => b.onclick = async () => {
    const n = +b.dataset.restaurar.split(':')[1]; b.disabled = true;
    try { abierto['v' + z.id] = true; reemplazar(z.id, await X.api(`/plan/${P.id}/piezas/${z.id}/restaurar`, { method: 'POST', body: { n } })); X.toast('Listo: volviste a esa versión. La que estaba puesta quedó guardada.'); }
    catch (e) { X.toast(e.message, true); b.disabled = false; }
  });
  // «Ajustar con IA» por texto: se despliega solo al pulsarlo
  sec.querySelectorAll('[data-aj]').forEach(b => b.onclick = () => {
    const f = sec.querySelector(`[data-ajf="${b.dataset.aj}"]`), abre = f.classList.contains('hide');
    f.classList.toggle('hide', !abre); b.setAttribute('aria-expanded', String(abre));
    if (abre) f.querySelector('textarea').focus();
  });
  sec.querySelectorAll('[data-ajf]').forEach(f => {
    const t = f.querySelector('textarea'), ok = f.querySelector('[data-ajok]'), k = f.dataset.ajf;
    t.addEventListener('input', () => { ok.disabled = !t.value.trim(); });
    f.querySelector('[data-ajno]').onclick = () => { t.value = ''; ok.disabled = true; f.classList.add('hide'); sec.querySelector(`[data-aj="${k}"]`).setAttribute('aria-expanded', 'false'); };
    ok.onclick = async () => {
      ok.disabled = true; ok.textContent = 'Ajustando…';
      try {
        await pendiente();
        const nueva = await X.api(`/plan/${P.id}/piezas/${z.id}/ajustar`, { method: 'POST', body: { campo: k, indicacion: t.value.trim() } });
        abierto['v' + z.id] = true; reemplazar(z.id, nueva); X.toast('Listo: ajusté solo ese texto. Lo anterior quedó en «Versiones anteriores».');
      } catch (e) { X.toast(e.message, true); ok.disabled = false; ok.textContent = 'Ajustar este texto'; }
    };
  });
  sec.querySelectorAll('details.otra-d').forEach(d => d.addEventListener('toggle', () => { abierto[d.dataset.d] = d.open; }));
  sec.querySelectorAll('[data-opcion]').forEach(b => b.onclick = async () => {
    if (b.classList.contains('on')) return;
    b.disabled = true;
    try { await pendiente(); reemplazar(z.id, await X.api(`/plan/${P.id}/piezas/${z.id}/opcion`, { method: 'POST', body: { slot: +b.dataset.opcion } })); }
    catch (e) { X.toast(e.message, true); b.disabled = false; }
  });
  sec.querySelectorAll('[data-diag]').forEach(b => b.onclick = async () => {
    sec.querySelectorAll('[data-diag]').forEach(x => { x.disabled = true; });
    try { await pendiente(); reemplazar(z.id, await X.api(`/plan/${P.id}/piezas/${z.id}/diagramacion`, { method: 'POST', body: b.dataset.diag === 'sig' ? {} : { diag: +b.dataset.diag } })); }
    catch (e) { X.toast(e.message, true); sec.querySelectorAll('[data-diag]').forEach(x => { x.disabled = false; }); }
  });
  sec.querySelectorAll('[data-ver]').forEach(v => { v.onclick = () => verGrande(z, v.dataset.formato); });
  if ((z.tipo === 'mail' || (z.tipo === 'cm_mail' && z.wireframe)) && z.copy) seguirMail(sec, z);
}

function reemplazar(id, nueva) {
  const i = P.piezas.findIndex(p => p.id === id);
  P.piezas[i] = nueva; abierto[id] = true;
  const viejo = document.querySelector(`.pz[data-z="${id}"]`);
  if (P.aprobado && P.aprobado.vigente) { P.aprobado.vigente = false; const y = scrollY; pintar(); scrollTo(0, y); return; }   // cambió algo después del check
  if (P.estado !== 'listo') {   // el cuadro de arriba cambia (de «generar» o «error» a «armar el Excel»)
    P.estado = 'listo'; P.mensaje = ''; const y = scrollY; pintar(); scrollTo(0, y); return;
  }
  const t = document.createElement('div'); t.innerHTML = tarjeta(nueva);
  viejo.replaceWith(t.firstElementChild);
  enlazarTarjeta(document.querySelector(`.pz[data-z="${id}"]`));
}

function verGrande(z, formato) {
  document.getElementById('dlgWf')?.remove();
  const d = document.createElement('dialog'); d.id = 'dlgWf'; d.className = 'dlg-wf';
  d.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px"><h3 style="margin:0">${X.esc(tituloDe(z))}</h3><button class="btn sm ghost" id="cierraWf">Cerrar</button></div>
    <div class="dlg-img"><img data-api-src="/api/plan/${P.id}/piezas/${z.id}/wireframe.png?${formato ? 'formato=' + formato + '&' : ''}v=${z.version}" alt="Boceto grande"></div>`;
  document.body.appendChild(d);
  X.$('cierraWf').onclick = () => d.close(); d.addEventListener('close', () => d.remove());
  d.addEventListener('click', e => { if (e.target === d) d.close(); });
  d.showModal();
}

function enlazar() {
  document.querySelectorAll('.pz').forEach(enlazarTarjeta);
  if (esTarjeta()) X.pintarEnlaces();
  const res = document.querySelector('details.resumen');
  if (res) res.addEventListener('toggle', () => { abierto.resumen = res.open; });
  const masDet = document.querySelector('details.mas-detalles');
  if (masDet) masDet.addEventListener('toggle', () => { abierto.detalles = masDet.open; });
  document.querySelectorAll('[data-hoja]').forEach(s => s.onchange = async () => {
    try { P = await X.api(`/plan/${P.id}/hojas`, { method: 'PUT', body: { hoja: s.dataset.hoja, tipo: s.value } }); abierto.resumen = true; pintar(); }
    catch (e) { X.toast(e.message, true); }
  });
  const dur = async () => {
    const a = parseInt(X.$('dSpot').value, 10), b = parseInt(X.$('dCuna').value, 10);
    try { await X.api(`/plan/${P.id}/opciones`, { method: 'PUT', body: { duracion_spot: a, duracion_cuna: b } }); Object.assign(P.opciones, { duracion_spot: a, duracion_cuna: b }); X.toast('Guardado.'); }
    catch (e) { X.toast(e.message, true); }
  };
  ['dSpot', 'dCuna'].forEach(id => { const e = X.$(id); if (e) e.onchange = dur; });
  enlazarEstilo();
  const detEstilo = document.querySelector('details.estilo-d');
  if (detEstilo) detEstilo.addEventListener('toggle', () => { abierto.estilo = detEstilo.open; });
  const lanzar = async () => {
    if (!(await guardarEstilo())) return;       // lo que escribió en tono e instrucciones se guarda antes de generar
    try { await X.api(`/plan/${P.id}/generar`, { method: 'POST', body: { incluir_editadas: true } }); P.estado = 'generando'; P.progreso = 0; P.mensaje = 'Empezando…'; pintar(); vigilar(); }
    catch (e) { X.toast(e.message, true); }
  };
  if (X.$('generar')) X.$('generar').onclick = lanzar;
  if (X.$('usarFechas')) {
    const fechasPlan = fechasEnlazar(X.$('fechasPlan'));
    const detFechas = document.querySelector('details.cambiar-fechas');
    detFechas.addEventListener('toggle', () => { abierto.fechas = detFechas.open; });
    X.$('usarFechas').onclick = async e => {
      const [d, h] = fechasPlan(), b = e.currentTarget;
      if (h && h < d) return X.toast('El día «hasta» no puede ser antes del día «desde».', true);
      b.disabled = true; b.textContent = 'Leyendo el Excel…';      // volver a leer un calendario grande tarda unos segundos
      try { P = await X.api(`/plan/${P.id}/fechas`, { method: 'PUT', body: { desde: d, hasta: h } }); abierto.fechas = false; pintar(); X.toast(`Listo: ahora toma lo que sale ${rangoLargo(P.desde, P.hasta)}.`); }
      catch (err) { X.toast(err.message, true); b.disabled = false; b.textContent = 'Usar estas fechas'; }
    };
  }
  if (X.$('regenTodo')) X.$('regenTodo').onclick = () => {
    if (P.estado === 'error' || confirm('Se escribirán propuestas nuevas para todas las piezas. Las que tienen ahora no se pierden: quedan en «Versiones anteriores» de cada pieza. ¿Continuar?')) lanzar();
  };
  if (X.$('aprobar')) X.$('aprobar').onclick = async e => {
    const rev = P.piezas.filter(z => z.avisos.length).length, mues = P.piezas.some(z => z.origen === 'muestra');
    const aviso = [rev ? `Hay ${rev} pieza${rev === 1 ? '' : 's'} con avisos de «Revisar».` : '', mues ? 'Algunos textos son de ejemplo, no de la IA.' : ''].filter(Boolean).join(' ');
    if (aviso && !confirm(aviso + ' ¿Das el check igual?')) return;
    e.target.disabled = true; e.target.textContent = 'Dando el check…';
    try { P = await X.api(`/plan/${P.id}/aprobar`, { method: 'POST' }); pintar(); scrollTo(0, 0); X.toast('Plan aprobado. Ya puedes descargar la PPT.'); }
    catch (x) { X.toast(x.message, true); e.target.disabled = false; e.target.textContent = 'Dar el check'; }
  };
  document.querySelectorAll('[data-excel]').forEach(b => b.onclick = async () => {
    const texto = b.textContent; b.disabled = true; b.textContent = 'Armando el Excel…';
    try {
      const r = await X.api(`/trabajos/${b.dataset.excel}/exportar`, { method: 'POST' });
      const a = document.createElement('a'); a.href = '/api/descargas/' + encodeURIComponent(r.archivo);      // el mismo Excel de la generación; el clic lo baja con la sesión
      document.body.appendChild(a); a.click(); a.remove(); X.toast('Excel de ' + b.dataset.cadena + ' listo para descargar.');
    } catch (e) { X.toast(e.message, true); }
    b.disabled = false; b.textContent = texto;
  });
  const fmt = X.$('pptFormatos');
  if (fmt) fmt.onchange = () => { X.$('bajarPptT').href = `/api/plan/${P.id}/ppt?formatos=${fmt.value}`; };
  const compIn = X.$('compArchivo');
  if (compIn) compIn.onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    const etiqueta = compIn.closest('label'); etiqueta.firstChild.textContent = 'Leyendo la compaginada…';
    try { const fd = new FormData(); fd.append('archivo', f); P = await X.api(`/plan/${P.id}/compaginada`, { method: 'POST', form: fd }); pintar(); X.toast(`Listo: ${P.piezas.length} piezas, cada dinámica en todos los formatos.`); }
    catch (x) { X.toast(x.message, true); etiqueta.firstChild.textContent = 'Subir compaginada'; e.target.value = ''; }
  };
  if (X.$('quitarComp')) X.$('quitarComp').onclick = async () => {
    try { P = await X.api(`/plan/${P.id}/compaginada`, { method: 'DELETE' }); pintar(); X.toast('Compaginada quitada: el cuadro vuelve a sus formatos.'); }
    catch (x) { X.toast(x.message, true); }
  };
  if (X.$('quitarCheck')) X.$('quitarCheck').onclick = async () => {
    try { P = await X.api(`/plan/${P.id}/aprobar`, { method: 'DELETE' }); pintar(); scrollTo(0, 0); X.toast('Check quitado: puedes seguir editando.'); }
    catch (x) { X.toast(x.message, true); }
  };
  if (X.$('armar')) X.$('armar').onclick = async e => {
    e.target.disabled = true; e.target.textContent = 'Armando el Excel…';
    try { await X.api(`/plan/${P.id}/exportar`, { method: 'POST' }); P = await X.api('/plan/' + P.id); pintar(); X.toast('Excel listo para descargar.'); scrollTo(0, 0); }
    catch (x) { X.toast(x.message, true); e.target.disabled = false; e.target.textContent = P.archivo_export ? 'Volver a armar el Excel' : 'Armar el Excel'; }
  };
  const todas = abre => { P.piezas.forEach(z => { abierto[z.id] = abre; }); document.querySelectorAll('details.pz').forEach(d => { d.open = abre; }); };
  if (X.$('abrirTodas')) X.$('abrirTodas').onclick = () => todas(true);
  if (X.$('cerrarTodas')) X.$('cerrarTodas').onclick = () => todas(false);
}

// ---------------------------------------------------------------- Configuración de Jumbo o Metro: IA para los copys (solo administración)
// La llave y el modelo son uno solo para las dos marcas; la guía de voz es de cada una.
export async function panelIA(ctx, el, cliente = 'jumbo') {
  X = ctx;
  const d = await X.api('/ia?cliente=' + cliente);
  const lista = [...d.modelos];
  if (!lista.some(m => m.id === d.modelo)) lista.push({ id: d.modelo, nombre: d.modelo, nivel: 'Otro modelo', cuesta: 'No lo medimos.', sirve: 'Es un modelo que se configuró antes y no está en la lista recomendada. Funciona si OpenAI lo acepta.', segundos: 0, personalizado: true });
  const opcion = m => `<option value="${X.esc(m.id)}" ${m.id === d.modelo ? 'selected' : ''} ${m.disponible === false ? 'disabled' : ''}>${X.esc(m.nombre)} · ${X.esc(m.nivel)}${m.recomendado ? ' (recomendado)' : ''}${m.disponible === false ? ' · no disponible en tu cuenta' : ''}</option>`;
  el.innerHTML = `<div class="panel ia"><h2>IA para los copys</h2>
    <p class="sm muted" style="margin-bottom:6px">La IA escribe la propuesta de texto de cada pieza del plan de medios. Para usarla hace falta una <b>llave de OpenAI</b>: es como una contraseña que OpenAI le da a Ogilvy.</p>
    <p class="xs muted" style="margin-bottom:6px">La llave y el modelo valen para todas las marcas. La guía de voz es de cada marca.</p>
    <div class="ia-paso"><span class="n">1</span><div class="ia-c"><h3>Llave de OpenAI</h3>
      <p class="sm">${d.configurada ? `<span class="tag ok">Guardada</span> Termina en <b>${X.esc(d.final)}</b>${d.desde_entorno ? ' y viene de la configuración del servidor' : ''}. Por seguridad no se vuelve a mostrar.` : '<span class="tag rev">Falta</span> Mientras no haya llave, la plataforma escribe textos de ejemplo con plantillas.'}</p>
      ${X.campoClave('iaClave', d.configurada ? 'Reemplazar la llave' : 'Pega aquí la llave', 'off')}
      <div class="botones" style="margin-top:0"><button class="btn k sm" id="iaGuardaClave">Guardar llave</button>${d.configurada && !d.desde_entorno ? '<button class="btn sm ghost" id="iaBorra">Borrar llave</button>' : ''}<button class="btn sm" id="iaProbar" ${d.configurada ? '' : 'disabled'}>Probar que funciona</button></div></div></div>
    <div class="ia-paso"><span class="n">2</span><div class="ia-c"><h3>Modelo de IA</h3>
      <p class="sm muted">Es el «cerebro» que escribe. Los más económicos son rápidos y suficientes para el día a día; los más avanzados escriben con más variedad pero cuestan más.</p>
      <div class="field" style="max-width:460px;margin-bottom:10px"><label for="iaModelo">¿Cuál quieres usar?</label><select id="iaModelo">${lista.map(opcion).join('')}</select></div>
      <div class="ia-desc" id="iaDesc"></div>
      <div class="botones" style="margin-top:12px"><button class="btn k sm" id="iaGuardaModelo">Usar este modelo</button></div>
      <p class="xs muted" style="margin-top:10px">Un <b>plan completo</b> son las 6 piezas del Excel del 8 de octubre. Costo y tiempo medidos con ese Excel el 8 de octubre de 2026, con los precios que publica OpenAI: pueden cambiar. Verifícalos en la página de precios de OpenAI.</p></div></div>
    <details class="ia-avanzado"><summary>Opciones avanzadas: guía de voz de ${X.esc(d.marca)}</summary>
      <p class="sm muted" style="margin:8px 0 12px">Es el texto que lee la IA antes de escribir cada pieza: cómo habla ${X.esc(d.marca)} y qué cuidar. Solo cámbialo si quieres otro tono.</p>
      <textarea id="iaGuia" rows="9" placeholder="${X.esc(d.guia_defecto)}">${X.esc(d.guia)}</textarea><small class="muted">Vacía = usa la guía que trae la plataforma (la que ves en gris).</small>
      <div class="botones"><button class="btn k sm" id="iaGuardaGuia">Guardar guía</button> <button class="btn sm ghost" id="iaGuiaBase">Volver a la guía original</button></div></details></div>`;
  X.enlazarOjos(el);
  const pintaDesc = () => {
    const m = lista.find(x => x.id === X.$('iaModelo').value);
    X.$('iaDesc').innerHTML = `<div class="ia-nombre"><b>${X.esc(m.nombre)}</b><span class="tag ${m.recomendado ? 'ok' : 'gris'}">${X.esc(m.nivel)}${m.recomendado ? ' · recomendado' : ''}</span>${m.id === d.modelo ? '<span class="tag azul">En uso ahora</span>' : ''}</div>
      <p><b>Cuánto cuesta:</b> ${X.esc(m.cuesta)}</p><p><b>Para qué sirve:</b> ${X.esc(m.sirve)}</p>${m.segundos ? `<p><b>Cuánto tarda:</b> unos ${m.segundos} segundos por plan completo.</p>` : ''}
      ${m.disponible === null && d.configurada ? '<p class="xs muted">No pude confirmar si tu cuenta de OpenAI tiene este modelo.</p>' : ''}`;
  };
  X.$('iaModelo').onchange = pintaDesc; pintaDesc();
  const guardar = async (cuerpo, msg) => { try { await X.api('/ia', { method: 'PUT', body: { ...cuerpo, cliente } }); if (msg) X.toast(msg); return true; } catch (e) { X.toast(e.message, true); return false; } };
  const probar = async () => { try { const r = await X.api('/ia/probar', { method: 'POST' }); return `La conexión funciona (modelo ${r.modelo}).`; } catch (x) { return 'Pero la prueba falló: ' + x.message; } };
  X.$('iaGuardaClave').onclick = async () => {
    const v = X.$('iaClave').value.trim(); if (!v) return X.toast('Pega primero la llave.', true);
    if (await guardar({ clave: v })) { X.toast('Llave guardada. ' + await probar()); panelIA(ctx, el, cliente); }
  };
  if (X.$('iaBorra')) X.$('iaBorra').onclick = async () => { if (confirm('¿Borrar la llave de OpenAI? Los textos volverán a ser de ejemplo.') && await guardar({ clave: '' }, 'Llave borrada.')) panelIA(ctx, el, cliente); };
  X.$('iaGuardaModelo').onclick = async () => {
    const m = X.$('iaModelo').value; if (m === d.modelo) return X.toast('Ese modelo ya está en uso.');
    if (await guardar({ modelo: m })) { X.toast(`Ahora se usa ${m}. ${d.configurada ? await probar() : ''}`); panelIA(ctx, el, cliente); }
  };
  X.$('iaGuardaGuia').onclick = () => guardar({ guia: X.$('iaGuia').value }, 'Guía guardada.');
  X.$('iaGuiaBase').onclick = async () => { if (await guardar({ guia: '' }, 'Volviste a la guía original.')) panelIA(ctx, el, cliente); };
  X.$('iaProbar').onclick = async e => { e.target.disabled = true; e.target.textContent = 'Probando…'; X.toast(await probar()); e.target.disabled = false; e.target.textContent = 'Probar que funciona'; };
}


// Backup de los Excel del plan de medios (solo administración): pasan a una carpeta aparte, no se borran.
export async function panelBackup(ctx, el) {
  X = ctx;
  const d = await X.api('/plan-backup');
  el.innerHTML = `<div class="panel"><h2>Backup de los Excel del plan de medios</h2>
    <p class="sm muted" style="margin-bottom:14px">El Excel que sube el cliente y el que arma la plataforma pasan solos a una carpeta de backup en el servidor (<b>${X.esc(d.carpeta)}/año-mes</b>) cuando el plan cumple estos días. No se borran, y el plan sigue abierto: el Excel se puede volver a armar. Con 0 no se mueve nada.</p>
    <div class="fila-inputs" style="display:flex;gap:18px;align-items:flex-end;flex-wrap:wrap"><div><label class="cap">Días antes de pasar al backup</label><input type="text" class="num-in" id="bkDias" value="${d.dias}" style="width:130px"><small class="muted" style="display:block;margin-top:4px">0 a 3650</small></div>
      <button class="btn k sm" id="bkGuarda">Guardar</button><button class="btn sm" id="bkAhora" ${d.dias ? '' : 'disabled'}>Pasar al backup ahora</button></div>
    <p class="sm" style="margin-top:14px">Pendientes de pasar: <b>${d.pendientes}</b> · Planes con archivos ya en el backup: <b>${d.archivados}</b></p></div>`;
  X.$('bkGuarda').onclick = async () => {
    try { await X.api('/plan-backup', { method: 'PUT', body: { dias: parseInt(X.$('bkDias').value, 10) } }); X.toast('Guardado.'); panelBackup(ctx, el); }
    catch (e) { X.toast(e.message, true); }
  };
  X.$('bkAhora').onclick = async e => {
    if (!confirm(`Los archivos de los planes con más de ${d.dias} días pasan a la carpeta de backup. ¿Continuar?`)) return;
    e.target.disabled = true;
    try { const r = await X.api('/plan-backup/ejecutar', { method: 'POST' }); X.toast(`Listo: ${r.planes} plan${r.planes === 1 ? '' : 'es'}, ${r.archivos} archivo${r.archivos === 1 ? '' : 's'}.`); panelBackup(ctx, el); }
    catch (x) { X.toast(x.message, true); e.target.disabled = false; }
  };
}


// ---------------------------------------------------------------- bitácora de aprendizaje
// Lo que el equipo aprueba, cambia a mano y le pide ajustar a la IA, a la vista de todos. La IA lo usa al redactar; quien no quiera que se aprenda algo lo quita
// (deja de usarse, pero se conserva en «Quitados» y se puede volver a poner).
const VISTAS_BIT = [['todo', 'Todo'], ['aprobado', 'Aprobados'], ['editado', 'Cambios a mano'], ['ajuste', 'Ajustes con IA'], ['quitado', 'Quitados']];
const CLASE_BIT = { aprobado: ['ok', 'Aprobado'], editado: ['azul', 'Cambio a mano'], ajuste: ['rev', 'Ajuste con IA'] };
const VACIO_BIT = {   // [título, frase] de cada pestaña cuando no hay nada
  todo: ['Todavía no hay nada en la bitácora', 'Se llena cuando den el check a un plan, cambien un texto a mano o le pidan un ajuste a la IA.'],
  aprobado: ['Todavía no hay textos aprobados', 'Se guardan al dar el check a un plan o al descargar su Excel.'],
  editado: ['Todavía no hay cambios a mano', 'Aparecen cuando alguien corrige un texto que escribió la IA.'],
  ajuste: ['Todavía no hay ajustes con IA', 'Aparecen cuando alguien le pide a la IA un cambio concreto, como «más corto».'],
  quitado: ['No has quitado nada', 'Todo lo que hay en la bitácora se está usando.'],
};

async function vistaBitacora() {
  let vista = 'todo', tipo = '', B = null;
  const abiertas = new Set();
  const cargar = async (mas = false) => {
    const q = new URLSearchParams({ cliente: M.slug, clase: vista, desplazar: mas ? B.entradas.length : 0 });
    if (tipo) q.set('tipo', tipo);
    const d = await X.api('/plan-bitacora?' + q);
    B = mas ? { ...d, entradas: [...B.entradas, ...d.entradas] } : d;
  };
  await cargar();
  const total = c => c.aprobado + c.editado + c.ajuste;
  const cuentaDe = k => k === 'todo' ? total(B.cuenta) : B.cuenta[k];
  X.shell(`<a class="sm volver bit-volver" href="#/plan">← ${X.esc(nomPlan())}</a>
    ${X.tit(X.esc(M.nombre), 'Bitácora de <b>aprendizaje</b>')}
    <p class="sm muted bit-intro">Aquí queda lo que aprueban y cambian en los textos de ${X.esc(M.nombre)}. La IA lo mira para escribir más parecido a lo que les gusta. Lo que no deba aprender, quítalo: deja de usarse y no se pierde.</p>
    <div id="bitAviso"></div><div id="bitBarra"></div><div id="bitLista"></div><div id="bitDiag"></div>`, 'm-plan_medios');
  const detalleEntrada = e => {
    const nota = (e.activo ? '' : `<p class="xs muted">${e.quitado_por ? X.esc(e.quitado_por) + ' lo quitó' : 'Se quitó'} el ${X.fecha(e.quitado_en, true)}. No se usa al escribir.</p>`)
      + `<div class="botones" style="margin-top:14px"><button type="button" class="btn sm ghost" data-poner="${e.id}" data-accion="${e.activo ? 'quitar' : 'poner'}">${e.activo ? 'Quitar de lo que aprende' : 'Volver a poner'}</button></div>`;
    const plan = e.plan_id ? `<a href="#/plan/${e.plan_id}">${X.esc(e.plan_nombre || 'Abrir el plan')}</a>` : X.esc(e.plan_nombre || '');
    const meta = `<p class="sm muted">Plan ${plan}${e.campana ? ` · campaña «${X.esc(e.campana)}»` : ''}${e.tono ? ` · tono: ${X.esc(e.tono)}` : ''}</p>`;
    if (e.clase === 'aprobado') {
      return `${meta}<dl class="bit-campos">${(e.campos || []).map(c => `<dt>${X.esc(c.etiqueta)}</dt><dd>${X.esc(c.texto)}</dd>`).join('')}</dl>
        <p class="xs muted" style="margin-top:12px">${e.origen === 'editado' ? 'Se aprobó con cambios hechos por el equipo.' : 'Se aprobó como lo propuso la IA.'}</p>${nota}`;
    }
    return `${meta}${e.indicacion ? `<p class="bit-pidio"><b>Pidieron:</b> «${X.esc(e.indicacion)}»</p>` : ''}
      ${e.cambios.map(c => `<div class="bit-par"><div><span class="cap">${X.esc(c.etiqueta)} · antes</span><p>${X.esc(c.antes)}</p></div><div><span class="cap">${X.esc(c.etiqueta)} · después</span><p>${X.esc(c.despues)}</p></div></div>`).join('')}${nota}`;
  };
  const entrada = e => {
    const [cls, nom] = CLASE_BIT[e.clase];
    const prev = e.clase === 'aprobado' ? (e.campos || []).map(c => c.texto).join(' · ')
      : e.clase === 'ajuste' ? `Pidieron «${e.indicacion}»` : `«${e.cambios[0].antes}» → «${e.cambios[0].despues}»`;
    return `<details class="pz bit${e.activo ? '' : ' quitada'}" data-id="${e.id}" ${abiertas.has(e.id) ? 'open' : ''}>
      <summary><span class="pz-ico"><svg viewBox="0 0 24 24">${ICONO[e.tipo] || ICONO.otro}</svg></span>
        <span class="pz-tit"><b>${X.esc(corto(e.titulo.startsWith(e.tipo_nombre) ? e.titulo : `${e.tipo_nombre} · ${e.titulo}`, 80))}</b>
          <span class="pz-sub"><span class="bit-clase">${nom} · </span>${e.por ? X.esc(e.por) + ' · ' : ''}${X.fecha(e.ts, true)}${e.tono ? ' · ' + X.esc(e.tono) : ''}</span>
          <span class="pz-prev">${X.esc(corto(prev, 150))}</span></span>
        <span class="pz-est"><span class="tag ${cls}">${nom}</span><button type="button" class="btn sm ghost" data-poner="${e.id}" data-accion="${e.activo ? 'quitar' : 'poner'}">${e.activo ? 'Quitar' : 'Volver a poner'}</button></span><i class="pz-chev"></i></summary>
      <div class="pz-cuerpo">${detalleEntrada(e)}</div></details>`;
  };
  const pintar = () => {
    const c = B.cuenta, hayAlgo = total(c) + c.quitado > 0;
    X.$('bitAviso').innerHTML = B.hay_llave ? '' : '<div class="aviso warn">Sin la llave de OpenAI los textos son de ejemplo y no se aprende de ellos. Cuando la administración la pegue en Configuración, la bitácora empezará a llenarse.</div>';
    X.$('bitBarra').innerHTML = !hayAlgo ? '' : `<div class="bit-barra"><div class="bit-tabs" role="tablist" aria-label="Qué ver en la bitácora">${VISTAS_BIT.map(([k, t]) => `<button type="button" class="bit-tab${k === vista ? ' on' : ''}" role="tab" aria-selected="${k === vista}" data-vista="${k}">${t}<span>${cuentaDe(k)}</span></button>`).join('')}</div>
      <select id="bitTipo" aria-label="Tipo de pieza"><option value="">Todas las piezas</option>${Object.entries({ spot: 'Spot de TV', cuna: 'Cuña de radio', digital: 'Digital', social: 'Redes sociales', whatsapp: 'WhatsApp', mail: 'Mail' }).map(([k, t]) => `<option value="${k}" ${k === tipo ? 'selected' : ''}>${t}${B.tipos[k] ? ` (${B.tipos[k]})` : ''}</option>`).join('')}</select></div>
      ${(vista === 'todo' || vista === 'aprobado') && B.tonos.length ? `<p class="sm muted bit-tonos">Tonos que más aprueban: ${B.tonos.map(t => `<b>${X.esc(t.tono)}</b> (${t.n})`).join(' · ')}</p>` : ''}`;
    X.$('bitLista').innerHTML = B.entradas.length ? B.entradas.map(entrada).join('') + (B.hay_mas ? '<div class="bit-mas"><button type="button" class="btn ghost" id="bitMas">Ver más</button></div>' : '')
      : tipo && hayAlgo
        ? X.vacio({ icono: 'buscar', titulo: 'No hay nada de ese tipo de pieza en esta vista', texto: 'Prueba con otro tipo o mira todas las piezas.', accion: { texto: 'Ver todas las piezas', id: 'bitTodas' }, chico: true, margen: '12px' })
        : X.vacio({ icono: vista === 'quitado' ? 'respaldo' : 'plan', titulo: VACIO_BIT[vista][0], texto: VACIO_BIT[vista][1], accion: vista === 'todo' ? { texto: 'Ir al plan de medios', href: '#/plan' } : null, chico: true, margen: '12px' });
    X.$('bitDiag').innerHTML = !B.diagramaciones.length || vista === 'quitado' ? '' : `<details class="panel resumen" style="margin-top:22px"><summary><h2>Diagramaciones que prefieren</h2><span class="tag gris">${B.diagramaciones.length}</span></summary>
      <div class="resumen-cuerpo"><p class="sm muted" style="margin-bottom:10px">La plataforma propone primero la que más se deja para cada tipo de campaña. Quita la que no quieras que siga proponiendo.</p>
      <div class="t-scroll"><table class="t apila"><tr><th>Pieza</th><th>Tipo de campaña</th><th>Diagramación</th><th>Veces</th><th></th></tr>
      ${B.diagramaciones.map((d, i) => `<tr><td>${d.tipo === 'mail' ? 'Mail' : 'Digital'}</td><td data-l="Campaña">${X.esc(d.campana || 'Sin tipo de campaña')}</td><td data-l="Diagramación">${X.esc(d.nombre)}</td><td data-l="Veces">${d.veces}</td><td class="der"><button type="button" class="btn sm ghost" data-diag="${i}">Quitar</button></td></tr>`).join('')}</table></div></div></details>`;
    enlazar();
  };
  const enlazar = () => {
    document.querySelectorAll('[data-vista]').forEach(b => b.onclick = async () => { vista = b.dataset.vista; try { await cargar(); pintar(); } catch (x) { X.toast(x.message, true); } });
    const sel = X.$('bitTipo');
    if (sel) sel.onchange = async () => { tipo = sel.value; try { await cargar(); pintar(); } catch (x) { X.toast(x.message, true); } };
    const todas = X.$('bitTodas');
    if (todas) todas.onclick = async () => { tipo = ''; try { await cargar(); pintar(); } catch (x) { X.toast(x.message, true); } };
    const mas = X.$('bitMas');
    if (mas) mas.onclick = async () => { mas.disabled = true; try { await cargar(true); pintar(); } catch (x) { X.toast(x.message, true); mas.disabled = false; } };
    document.querySelectorAll('details.bit').forEach(d => d.ontoggle = () => { d.open ? abiertas.add(+d.dataset.id) : abiertas.delete(+d.dataset.id); });
    document.querySelectorAll('[data-poner]').forEach(b => b.onclick = async ev => {
      ev.preventDefault(); ev.stopPropagation();
      const id = +b.dataset.poner, poner = b.dataset.accion === 'poner';
      b.disabled = true;
      try {
        await X.api(`/plan-bitacora/${id}?cliente=${M.slug}`, { method: 'PUT', body: { activo: poner } });
        const e = B.entradas.find(x => x.id === id);
        B.entradas = B.entradas.filter(x => x.id !== id);
        B.cuenta[e.clase] += poner ? 1 : -1; B.cuenta.quitado += poner ? -1 : 1;
        X.toast(poner ? 'Listo: vuelve a contar.' : 'Listo: ya no lo aprende. Sigue en «Quitados» por si te arrepientes.');
        pintar();
      } catch (x) { X.toast(x.message, true); b.disabled = false; }
    });
    document.querySelectorAll('[data-diag]').forEach(b => b.onclick = async () => {
      const d = B.diagramaciones[+b.dataset.diag];
      b.disabled = true;
      try {
        await X.api(`/plan-bitacora/diagramacion/olvidar?cliente=${M.slug}`, { method: 'POST', body: { tipo: d.tipo, campana: d.campana, diag: d.diag } });
        B.diagramaciones.splice(+b.dataset.diag, 1);
        X.toast('Listo: ya no la prefiere para ese tipo de campaña.');
        pintar();
      } catch (x) { X.toast(x.message, true); b.disabled = false; }
    });
  };
  pintar();
}

// Lo que la plataforma ha aprendido de cómo le gustan las cosas al cliente (solo administración).
export async function panelAprendizaje(ctx, el, cliente = 'jumbo') {
  X = ctx;
  const d = await X.api('/plan-aprendizaje?cliente=' + cliente);
  const NOM = { spot: 'spots', cuna: 'cuñas', digital: 'digitales', social: 'redes sociales', whatsapp: 'WhatsApp', mail: 'mails' };
  const total = Object.values(d.copys_aprobados).reduce((a, b) => a + b, 0);
  el.innerHTML = `<div class="panel"><h2>Lo que ha aprendido el plan de medios</h2>
    <p class="sm muted" style="margin-bottom:14px">La plataforma recuerda qué diagramación dejan para cada tipo de campaña, los copys que aprueban (al dar el check o descargar el Excel) y lo que cambian a mano o le piden ajustar a la IA. Así propone primero la diagramación que más se deja y le muestra a la IA ejemplos y correcciones del equipo. Los textos de ejemplo (sin llave de OpenAI) nunca se aprenden. El equipo ve todo esto en la <a href="#/plan/bitacora">Bitácora de aprendizaje</a> y puede quitar lo que no quiera que se aprenda.</p>
    <h3 style="font-size:14px;margin:8px 0">Diagramaciones que más se dejan</h3>
    ${d.diagramaciones.length ? `<table class="t"><tr><th>Pieza</th><th>Tipo de campaña</th><th>Diagramación</th><th>Veces</th></tr>${d.diagramaciones.map(x => `<tr><td>${x.tipo === 'mail' ? 'Mail' : 'Digital'}</td><td>${X.esc(x.campana || 'Sin tipo de campaña')}</td><td>${X.esc(x.nombre)}</td><td>${x.veces}</td></tr>`).join('')}</table>` : X.vacio({ icono: 'vacio', titulo: 'Todavía no hay diagramaciones', texto: 'Se llena cuando se descargan los primeros Excel.', chico: true })}
    <h3 style="font-size:14px;margin:18px 0 8px">Copys guardados como ejemplo</h3>
    <p class="sm">${total ? Object.entries(d.copys_aprobados).filter(([, n]) => n).map(([t, n]) => `<b>${n}</b> ${NOM[t]}`).join(' · ') : '<span class="muted">Ninguno todavía.</span>'}</p>
    <div class="botones"><button class="btn sm ghost" id="apOlvida" ${d.diagramaciones.length || total ? '' : 'disabled'}>Borrar lo aprendido</button></div>
    <p class="xs muted" style="margin-top:8px">Borrarlo no toca ningún plan: solo vuelve a empezar la memoria. Las diagramaciones vuelven a variar según la campaña.</p></div>`;
  X.$('apOlvida').onclick = async () => {
    if (!confirm('Se borra TODO lo que la plataforma ha aprendido, incluida la bitácora del equipo (aprobados, cambios y ajustes, también lo que quitaron). Los planes no cambian. ¿Continuar?')) return;
    try { await X.api('/plan-aprendizaje?cliente=' + cliente, { method: 'DELETE' }); X.toast('Listo: empieza de cero.'); panelAprendizaje(ctx, el, cliente); } catch (e) { X.toast(e.message, true); }
  };
}
