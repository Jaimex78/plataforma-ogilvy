// Plantillas de Excel del plan de medios (Electro, Food y calendario del mes). Se carga solo al entrar a #/plantillas (import dinámico desde app.js).
// El cliente a veces quita columnas o cambia la estructura de su Excel: aquí se baja la estructura que la plataforma sabe leer.
let X = null;      // contexto de app.js

const ICONO = {
  electro: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18"/>',
  food: '<path d="M19 5L5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>',
  mes: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
};

export async function montar(ctx) {
  X = ctx;
  const cli = X.cliente();
  const slug = cli ? cli.slug : 'metro', marca = cli ? cli.nombre : 'Metro';
  const plan = cli && cli.modulos.find(m => m.id === 'plan_medios');
  const lista = await X.api('/plan-plantillas?cliente=' + slug);
  X.shell(`${X.tit(X.esc(marca), '<b>Plantillas</b>')}
    <p class="sm muted pl-intro">El cliente a veces quita columnas o cambia la estructura de su Excel, y la plataforma deja de leerlo bien. Estas son las estructuras que ella sabe leer: baja la que necesites, pasa ahí las filas del cliente y súbela en ${plan ? `<a href="#/plan">${X.esc(plan.nombre)}</a>` : 'el plan de medios'}.</p>
    <div class="pl-grid">${lista.map(p => `<section class="pl-card rise">
        <span class="ic"><svg viewBox="0 0 24 24">${ICONO[p.clave] || ICONO.electro}</svg></span>
        <h2>${X.esc(p.nombre)}</h2>
        <p class="sm muted">${X.esc(p.desc)}</p>
        <p class="xs muted pl-hojas"><b>Trae:</b> ${p.hojas.map(h => X.esc(h)).join(' · ')}</p>
        <div class="botones"><a class="btn p" href="/api/plan-plantillas/${p.clave}?cliente=${slug}">Descargar plantilla</a><a class="btn ghost" href="/api/plan-plantillas/${p.clave}?cliente=${slug}&ejemplo=true">Con filas de ejemplo</a></div>
      </section>`).join('')}</div>
    <p class="sm muted pl-nota">Cada plantilla trae una hoja <b>Instrucciones</b> con lo que lleva cada columna y las reglas para que se lea bien. Las filas de ejemplo hay que borrarlas antes de subir el archivo.</p>`, 'm-plantillas');
}
