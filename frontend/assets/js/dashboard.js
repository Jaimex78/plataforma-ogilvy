// Dashboard · interfaz (perfil Administración). Se carga solo al entrar a #/ o #/dashboard siendo administrador.
// Cuenta lo que hace el equipo con lo que la plataforma ya registra; lo que hace la administración no entra (lo filtra el servidor).
const V = new URL(import.meta.url).search;   // ?v=<huella de los archivos>: cada despliegue cambia la dirección y nada queda viejo en la caché
let X = null;

const MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const PERIODOS = [[7, '7 días'], [30, '30 días'], [90, '90 días']];
const E = { dias: 30, tabla: false, quien: '', area: '', filas: 12 };       // lo que la persona eligió en esta pantalla
let D = null, primera = true;                 // la animación de entrada solo en la primera pintada: no parpadea al filtrar ni al actualizar

const pl = (n, uno, otros) => `${n} ${n === 1 ? uno : otros}`;
const etqDia = d => `${+d.slice(8)} ${MES[+d.slice(5, 7) - 1]}`;
const hora = ts => new Date(ts * 1000).toLocaleTimeString('es-CO', { hour: 'numeric', minute: '2-digit' });
const inicioDeHoy = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d.getTime() / 1000; };
function cuando(ts) {
  if (!ts) return '—';
  const hoy = inicioDeHoy();
  const d = new Date(ts * 1000);
  return ts >= hoy ? 'Hoy · ' + hora(ts) : ts >= hoy - 86400 ? 'Ayer · ' + hora(ts) : `${d.getDate()} ${MES[d.getMonth()]} · ${hora(ts)}`;
}
function haceCuanto(ts) {
  const dias = Math.floor((inicioDeHoy() - ts) / 86400) + 1;
  return ts >= inicioDeHoy() ? 'Hoy' : dias <= 1 ? 'Ayer' : dias < 30 ? `Hace ${dias} días` : `${new Date(ts * 1000).getDate()} ${MES[new Date(ts * 1000).getMonth()]}`;
}
const texto = a => (X.acc && X.acc[a]) || a.replace(/_/g, ' ');

function kpi(titulo, valor, pie, ant, hay) {
  const dif = valor - ant;
  const vs = !hay ? '' : dif > 0 ? `${dif} más que antes` : dif < 0 ? `${-dif} menos que antes` : 'igual que antes';
  return `<div><span class="cap">${titulo}</span><b>${valor}</b><span class="xs muted" style="display:block;margin-top:6px">${pie || vs || '&nbsp;'}</span></div>`;
}

function grafico(serie) {
  const max = Math.max(1, ...serie.map(s => s.acciones));
  const paso = serie.length <= 8 ? 1 : serie.length <= 31 ? 5 : 15;
  const fino = serie.length > 14;
  return `<div class="barras${fino ? ' fina' : ''}" style="margin-bottom:40px">${serie.map((s, i) => {
    const h = s.acciones ? Math.max(6, 150 * s.acciones / max) : 3;
    return `<div class="col" data-tip="${etqDia(s.dia)}: ${pl(s.acciones, 'acción', 'acciones')} · ${pl(s.personas, 'persona', 'personas')} · ${pl(s.ingresos, 'ingreso', 'ingresos')}">
      ${fino ? '' : `<span class="v">${s.acciones}</span>`}<div class="pila" style="height:${h}px"><i style="flex:1;background:${s.acciones ? 'var(--naranja)' : 'var(--g150)'}"></i></div>
      ${i % paso === 0 || i === serie.length - 1 && paso === 1 ? `<span class="x">${etqDia(s.dia)}</span>` : ''}</div>`;
  }).join('')}</div>`;
}

const tablaDias = serie => `<div class="t-scroll"><table class="t apila"><tr><th>Día</th><th>Acciones</th><th>Personas</th><th>Ingresos</th></tr>${[...serie].reverse().map(s =>
  `<tr><td><b>${etqDia(s.dia)}</b></td><td data-l="Acciones">${s.acciones}</td><td data-l="Personas">${s.personas}</td><td data-l="Ingresos">${s.ingresos}</td></tr>`).join('')}</table></div>`;

function usoPorArea(areas) {
  const max = Math.max(1, ...areas.map(a => a.acciones));
  return areas.map(a => `<div class="uso-f"><div class="uso-t"><b>${X.esc(a.nombre)}</b><span class="xs muted">${a.acciones ? `${pl(a.acciones, 'acción', 'acciones')} · ${pl(a.personas, 'persona', 'personas')}` : 'Sin uso'}</span></div>
    <div class="uso-b"><i style="width:${a.acciones ? Math.max(3, 100 * a.acciones / max) : 0}%"></i></div></div>`).join('');
}

function filaPersona(p, nombresArea) {
  const ultima = p.estado === 'nunca' ? '<span class="tag rev">Aún no entra</span>' : p.estado === 'hoy' ? '<span class="tag ok">Hoy</span>' : `<span class="xs">${X.esc(haceCuanto(p.visto))}</span>`;
  const top = Object.entries(p.areas).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([k, n]) => `${X.esc(nombresArea[k] || k)} (${n})`).join(' · ');
  return `<tr><td><b>${X.esc(p.nombre)}</b><div class="xs muted">${X.esc([p.cargo, p.accesos.join(', ') || 'Sin accesos'].filter(Boolean).join(' · '))}</div></td>
    <td data-l="Última vez">${ultima}</td><td data-l="Ingresos">${p.ingresos}</td><td data-l="Acciones">${p.acciones}</td><td class="xs muted" data-l="Trabaja en">${top || '—'}</td>
    <td class="der">${p.acciones ? `<button class="btn sm ghost" style="white-space:nowrap" data-ver="${p.id}">Ver detalle</button>` : ''}</td></tr>`;
}

function pintar() {
  const d = D, k = d.kpis, a = d.anterior, q = d.equipo;
  const hayAnt = a.ingresos + a.campanas + a.planes + a.descargas + a.personas > 0;
  const nombresArea = Object.fromEntries(d.areas.map(x => [x.area, x.nombre]));
  const vacio = !d.serie.some(s => s.acciones || s.ingresos);
  const feed = d.reciente.filter(r => (!E.quien || String(r.usuario_id) === E.quien) && (!E.area || r.area === E.area));
  const feedVisible = feed.slice(0, E.filas);
  X.$('dash').innerHTML = `
    ${vacio ? X.vacio({ icono: 'actividad', titulo: 'Todavía no hay actividad del equipo en este período', texto: E.dias < 90 ? 'Amplía el período para ver más, o espera a que el equipo use la plataforma.' : 'Aparece apenas el equipo empiece a usar la plataforma.',
      accion: E.dias < 90 ? { texto: 'Ver los últimos 90 días', clic: '[data-p="90"]' } : null, chico: true, margen: '20px' }) : ''}
    <div class="kpis5${primera ? ' rise' : ''}">
      ${kpi('Personas activas', k.personas, `de ${q.con_acceso} con acceso`, a.personas, hayAnt)}
      ${kpi('Ingresos', k.ingresos, '', a.ingresos, hayAnt)}
      ${kpi('Campañas', k.campanas, '', a.campanas, hayAnt)}
      ${kpi('Planes de medios', k.planes, (d.planes_cliente || []).filter(x => x.n).map(x => `${X.esc(x.nombre)} ${x.n}`).join(' · '), a.planes, hayAnt)}
      ${kpi('Descargas', k.descargas, '', a.descargas, hayAnt)}</div>
    ${q.nunca ? `<div class="aviso" style="margin-top:18px"><b>${pl(q.nunca, 'persona todavía no ha entrado', 'personas todavía no han entrado')}.</b> Está en la lista de abajo.</div>` : ''}
    <div class="dos" style="margin-top:26px;align-items:start">
      <div class="panel"><div style="display:flex;justify-content:space-between;align-items:center;gap:12px"><h2>Actividad por día</h2>
        <button class="btn sm ghost" id="vt">${E.tabla ? 'Ver gráfico' : 'Ver como tabla'}</button></div>
        ${E.tabla ? tablaDias(d.serie) : grafico(d.serie)}</div>
      <div class="panel"><h2>En qué se usa</h2><div style="margin-top:8px">${usoPorArea(d.areas)}</div></div></div>
    <div class="panel"><h2>Quién usa la plataforma</h2>
      <div class="t-scroll" style="margin-top:12px"><table class="t apila"><tr><th>Persona</th><th>Última vez</th><th>Ingresos</th><th>Acciones</th><th>Trabaja en</th><th></th></tr>
        ${d.personas.map(p => filaPersona(p, nombresArea)).join('') || `<tr><td colspan="6">${X.vacio({ icono: 'usuarios', titulo: 'Todavía no hay personas del equipo', texto: 'Crea los usuarios y asígnales sus accesos para que aparezcan aquí.', accion: { texto: 'Crear usuarios', href: '#/usuarios' }, chico: true })}</td></tr>`}</table></div></div>
    <div class="panel" id="ultimo"><h2>Lo último que hicieron</h2>
      <div class="filtros" style="margin-top:12px"><div><label class="cap" for="fq">Persona</label><select id="fq"><option value="">Todas</option>${d.personas.filter(p => p.acciones).map(p => `<option value="${p.id}" ${String(p.id) === E.quien ? 'selected' : ''}>${X.esc(p.nombre)}</option>`).join('')}</select></div>
        <div><label class="cap" for="fa">Dónde</label><select id="fa"><option value="">Todo</option>${d.areas.filter(x => x.acciones).map(x => `<option value="${x.area}" ${x.area === E.area ? 'selected' : ''}>${X.esc(x.nombre)}</option>`).join('')}</select></div></div>
      ${feed.length ? `<div class="t-scroll"><table class="t apila"><tr><th>Cuándo</th><th>Quién</th><th>Qué hizo</th><th>Detalle</th></tr>${feedVisible.map(r =>
        `<tr><td class="xs cuando" data-l="Cuándo">${X.esc(cuando(r.ts))}</td><td data-l="Quién"><b>${X.esc(r.nombre)}</b></td><td data-l="Qué hizo">${X.esc(texto(r.accion))}</td><td class="xs muted" data-l="Detalle">${X.esc(r.detalle)}</td></tr>`).join('')}</table></div>
        ${feed.length > feedVisible.length ? `<div style="text-align:center;margin-top:14px"><button class="btn sm ghost" id="mas">Ver más (${feed.length - feedVisible.length})</button></div>` : ''}`
      : (E.quien || E.area)
        ? X.vacio({ icono: 'buscar', titulo: 'No hay actividad con ese filtro', texto: 'Prueba con otra persona o con otra área.', accion: { texto: 'Quitar los filtros', id: 'quitarF' }, chico: true, margen: '6px' })
        : X.vacio({ icono: 'actividad', titulo: 'Todavía no hay actividad', texto: 'Aparece apenas el equipo haga algo en la plataforma.', chico: true, margen: '6px' })}</div>`;
  primera = false;
  const qf = X.$('quitarF'); if (qf) qf.onclick = () => { E.quien = ''; E.area = ''; E.filas = 12; pintar(); };
  X.$('vt').onclick = () => { E.tabla = !E.tabla; pintar(); };
  X.$('fq').onchange = e => { E.quien = e.target.value; E.filas = 12; pintar(); };
  X.$('fa').onchange = e => { E.area = e.target.value; E.filas = 12; pintar(); };
  const mas = X.$('mas'); if (mas) mas.onclick = () => { E.filas += 25; pintar(); };
  document.querySelectorAll('[data-ver]').forEach(b => b.onclick = () => { E.quien = b.dataset.ver; E.filas = 12; pintar(); X.$('ultimo').scrollIntoView({ behavior: 'smooth', block: 'start' }); });
  const tip = X.$('tip');
  document.querySelectorAll('[data-tip]').forEach(n => {
    n.onmousemove = ev => { tip.textContent = n.dataset.tip; tip.classList.remove('hide'); tip.style.left = ev.clientX + 14 + 'px'; tip.style.top = ev.clientY + 14 + 'px'; };
    n.onmouseleave = () => tip.classList.add('hide');
  });
}

async function cargar() {
  D = await X.api('/dashboard?dias=' + E.dias);
  pintar();
}

export async function montar(ctx) {
  X = ctx; primera = true;
  X.shell(`${X.tit('Administración', '<b>Dashboard</b>')}
    <p class="muted" style="margin:12px 0 18px">Cómo usa el equipo la plataforma. No incluye lo que hace la administración.</p>
    <div class="filtros" style="align-items:center"><div class="tabs">${PERIODOS.map(([v, t]) => `<button data-p="${v}" class="${E.dias === v ? 'on' : ''}">${t}</button>`).join('')}</div>
      <button class="btn sm ghost" id="act">Actualizar</button></div>
    <div id="dash">${X.esqLinea}</div><div id="tip" class="tip hide"></div>`, 'dashboard');
  document.querySelectorAll('[data-p]').forEach(b => b.onclick = async () => {
    E.dias = +b.dataset.p; E.filas = 12;
    document.querySelectorAll('[data-p]').forEach(x => x.classList.toggle('on', x === b));
    try { await cargar(); } catch (x) { X.toast(x.message, true); }
  });
  X.$('act').onclick = async () => { try { await cargar(); X.toast('Actualizado.'); } catch (x) { X.toast(x.message, true); } };
  await cargar();
  X.poll(async () => { try { await cargar(); } catch { /* se queda con lo que había */ } }, 60000);   // se mantiene al día mientras la pantalla está abierta
}
