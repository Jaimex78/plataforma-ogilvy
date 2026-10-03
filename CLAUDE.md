# CLAUDE.md — Plataforma Tarjeta Cencosud

El contexto de negocio, el plan y las decisiones de este proyecto **no viven aquí**.
Viven en el segundo cerebro (vault de Obsidian):

```
~/Documents/Cerebro Jaime/30-Proyectos/Plataforma Puntos Cencosud/
```

Antes de decidir arquitectura o tocar el flujo, lee:

- `00-Plan.md` — qué es, fases, criterios de éxito.
- `Flujo de uso Puntos.md` — el paso a paso del equipo de Puntos y los casos de borde.
- `Arquitectura Puntos.md` — pipeline, modelo de datos, login, branding, paso a servidor.

Proyecto hermano (de donde se reutiliza código): `~/Proyectos/Plataforma Matrices Cencosud`.

## Reglas

- Branding de la **plataforma**: **Tarjeta Cencosud** (Manual de imagen V1.1, ago/2021). Naranja `#EF7D00` protagonista, apoyo `#F9B000`, `#D8174A`, `#491F7B`, `#3058A0`, `#509BC5`; tipografía web Trebuchet MS; logo, pastilla multicolor y fotos en `frontend/assets/tc/`. No usar nada de Puntos Cencosud.
- Branding de la **presentación del plan** (`docs/presentacion-plan/`): Ogilvy Design System. Está pendiente de rehacer con Tarjeta Cencosud.
- Las columnas de salida son solo de TMC (`tmc_dto`, `pague_tmc`, `lleve_tmc`, `pvp_tmc`). El rol de uso se llama `tarjeta`.
- Nunca escribir ni valorar un dato leyendo una imagen sin mostrarle la diferencia a la persona. La matriz es la fuente por defecto.
- `samples/` y `data/` contienen datos del cliente: no se versionan.
- Sin guiones largos en textos para Jaime ni en textos de la interfaz.
- Cada decisión de arquitectura nueva se registra como ADR en `Decisiones.md` del vault.
