# Login de Plataforma Ogilvy (2026-11-04)

Pantalla dividida: a la izquierda el formulario (campos de pastilla, botón negro); a la derecha un panel con una chica que escribe
(animación hecha en Adobe Firefly), tarjetas y retratos que flotan y un carrusel de tres frases. Código en `frontend/assets/js/app.js`
(sección «ingreso») y `frontend/assets/styles.css` (bloque `.lg-*`). Los recursos están en `frontend/assets/login/`.

## Recursos

| Archivo | Qué es |
|---|---|
| `escribiendo.mp4` | La chica escribiendo, 560 x 762, 24 fps, 7,96 s, en bucle. MP4 normal (H.264) con **el color arriba y la transparencia abajo** (alfa apilado). El reproductor `VideoAlfa` (WebGL, en `app.js`) los junta en cada cuadro: funciona en Chrome, Safari y Firefox sin WebM ni HEVC con alfa. |
| `escribiendo-poster.webp` | El primer cuadro con transparencia: se ve mientras carga el video, si no hay WebGL y cuando la persona pide menos movimiento. |
| `av-1.webp` a `av-4.webp` | Cuatro retratos redondos (96 px a 2x) que flotan alrededor. |

## Cómo se hicieron (Adobe Firefly, sesión de Jaime)

1. **Imagen** (Firefly Image 5, vertical 9:16, 1K): *Modern flat editorial line illustration, bold uniform black outlines, only white and soft coral red fills, no shading, no gradients, no texture. A young woman with wavy dark hair sits cross-legged on the floor, relaxed, typing on an open laptop on her lap, wearing a coral red sweater, one thin coral scribble line looping above her head. Full figure centered in the middle of the frame with wide empty margins on all sides. Solid flat pure green #00FF00 background.*
2. **Video** (Veo 3.1, 9:16, 720p, 8 s, sin audio): primer y último cuadro = la imagen anterior (así el movimiento vuelve a la pose inicial y hace bucle). Pedido: *Flat 2D vector illustration, exactly like the first frame ... The woman types on her laptop with small natural finger and hand movements, her shoulders rise and fall gently as she breathes. Her head stays still, her face never changes and she never blinks. The coral loop above her head slowly wobbles and redraws itself. Static camera, no zoom, no cuts, no new objects. The motion ends exactly on the starting pose so it loops.* Cuesta 400 créditos.
3. **Retratos** (Firefly Image 5): una hoja de cuatro retratos en cuadrícula sobre rosa coral, recortada en círculos.
4. **Procesado**: `python3 docs/login-ingreso/animar.py <carpeta_de_cuadros_png> escribiendo.mp4 560 24 10 10 0`
   (cuadros con `ffmpeg -i video.mp4 cuadros/c%04d.png`). Quita el verde con el verde de cada cuadro, resuelve los bordes con el color plano del
   trazo vecino (una línea fina de color no se pone amarilla), lleva los trazos oscuros a negro de marca, deja quieto lo que no se mueve
   (el MP4 pesa 1 MB en vez de 9 MB), cierra el bucle y empaqueta el alfa apilado.

## Reglas

- **Rojo de Ogilvy `#EF3B3A`, negro y blanco.** El panel es un velo muy suave del rojo (`#FDF1F0`) con un disco más claro detrás de la figura.
- Si se regenera la animación, **cambiar el nombre del archivo** (Cloudflare guarda los recursos estáticos y no avisa).
- El panel es decorativo: nada de lo que hay en él hace falta para entrar. Con `prefers-reduced-motion` se ve solo el póster y el carrusel no avanza.
- El carrusel (6,5 s por frase) se detiene con el mouse o el teclado encima y con la pestaña oculta.
- Las frases son ciertas hoy: plan de medios a partir del Excel del cliente, plantillas de Metro y bitácora de aprendizaje. Si una deja de serlo, cambiarla en `LG_SLIDES` (`app.js`).
