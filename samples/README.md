# Muestras para pruebas

Una carpeta por caso real. No se versionan (datos del cliente).

Cada caso lleva:

```
capturas/     las imágenes del correo, guardadas como archivo (una por dinámica)
pdf/          los .zip de Jumbo y Metro tal como llegan en el correo
matrices/     la matriz aprobada de cada cadena (.xlsx)
ppt-puntos/   la PPT que Puntos armó a mano: es la respuesta correcta
README.md     qué es el caso y qué se espera
```

Sin `capturas/` y `ppt-puntos/` no se puede medir el acierto. Es lo más importante que falta.
Nombra las capturas en el orden del correo, con la cadena: `jumbo-01.png`, `jumbo-02.png`, `metro-01.png`.
