# Despliegue automático

Cada push a `main` publica en **https://plataformas.colombiaogilvy.com** con ese commit. Nadie sube
archivos al servidor a mano.

## Cómo funciona

```
push a main ─► GitHub Actions ─► pruebas ─► paquete (git archive) ─► SSH ─► deploy/desplegar.sh en el servidor
```

1. **Pruebas** (`.github/workflows/desplegar.yml`): si alguna falla, no se publica nada.
2. **Paquete**: `git archive` de `backend frontend config requirements.txt tools` del commit.
3. **Servidor** (`~/tarjetas-cencosud/desplegar.sh`, copia de `deploy/desplegar.sh`):
   - si hay un cruce, una redacción del plan o un cuadro en curso, espera hasta 10 minutos; si sigue
     ocupado, no publica (vuelve a lanzar el despliegue más tarde). Una tarea que no avanza nada en
     2 minutos se da por colgada (quedó así por un reinicio anterior) y no frena el despliegue;
   - respalda la base en `respaldos/auto/antes-<commit>-<fecha>.sqlite` (quedan las últimas 20);
   - arma `app-nueva` desde cero con el paquete (lo que se borra en git también se borra allá) y le copia
     los logos de Ogilvy, que no van en git;
   - si cambió `requirements.txt`, instala las dependencias;
   - prueba la versión nueva en el puerto 8798 con una copia de la base;
   - cambia `app` por `app-nueva` y reinicia; si no responde en 45 s, vuelve sola a la anterior;
   - anota el resultado en `respaldos/despliegues.log` y deja el commit en `app/VERSION`.

La llave que usa GitHub está restringida en el servidor a ese script: no abre una consola ni sirve para
nada más.

## Secretos del repositorio (Settings > Secrets and variables > Actions)

| Secreto | Qué es |
|---|---|
| `SSH_LLAVE_DESPLIEGUE` | llave privada solo para desplegar (su pública está en `authorized_keys` del servidor con `restrict,command=…`) |
| `SSH_KNOWN_HOSTS` | huella del servidor, para no conectarse a uno falso |
| `SERVIDOR_HOST` | dirección del servidor |
| `SERVIDOR_USUARIO` | usuario del sistema de la plataforma |

## Volver atrás

Lo más simple: `git revert` del commit problemático y push a `main`. Se publica solo.

En una emergencia, en el servidor:

```bash
cd ~/tarjetas-cencosud
ls -dt app-antes-auto-*                         # las 5 versiones anteriores
mv app app-descartada && mv app-antes-auto-<commit> app
pkill -u "$(id -un)" -f "[b]ackend.main"; ./vigilante.sh
```

Y después arregla `main`, o el siguiente push vuelve a publicar lo que estaba mal.

## Si falla

- **Pruebas en rojo**: abre el job «Pruebas» en Actions; arregla y vuelve a hacer push.
- **«La plataforma sigue ocupada»**: alguien estaba cruzando o generando. En Actions, «Re-run jobs».
- **«La versión nueva no arrancó en la prueba»**: el log muestra el error de Python. Producción no se tocó.
- **«Ya hay un despliegue en curso»**: espera a que termine el anterior.
- Historial de todos los intentos: `~/tarjetas-cencosud/respaldos/despliegues.log`.

## Cambiar el script del servidor

`deploy/desplegar.sh` no se reemplaza a sí mismo. Si lo cambias, cópialo al servidor:

```bash
scp deploy/desplegar.sh tarjetas-cencosud:tarjetas-cencosud/desplegar.sh
```
