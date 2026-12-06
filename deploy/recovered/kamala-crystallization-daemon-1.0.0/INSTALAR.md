# Daemon de cristalización para Excalibur

Versión 1.0.0 · 7 de noviembre de 2026 · [Créditos](https://www.alawise.es/1-s)

El servicio toma un fotograma de Mic 1 (`https://kam.2to1.me/stream/cam5`)
al arrancar y vuelve a capturar un minuto después de cada ejecución. La
pestaña **Daemon** de cristalización de Kamala 2.3.0 lee el estado cada 15
segundos. El péndulo sigue usando su servicio de kam4.

## Actualizar la página si aún está en 2.2.0

Desde el paquete de actualización web Kamala 2.3.0, descomprimido fuera de
la raíz pública, ejecutar `sudo python3 tools/install_v2.py --public-only`.
Ese instalador hace copias de los archivos reemplazados. Las notas manuales
se conservan en el navegador y se pueden descargar como CSV. Si se está
usando el paquete web, el instalador del daemon está en `crystallization/`
cuando el paquete incluye esta versión del servicio.

## Instalar y comprobar la captura

Descomprimir el ZIP fuera de la raíz pública y ejecutar dentro de la carpeta
del daemon en Fedora 44. El ZIP independiente usa
`kamala-crystallization-daemon-1.0.0` como nombre de carpeta.

```bash
sudo dnf install python3-pillow python3-numpy python3-scipy
python3 install.py
sudo python3 install.py --install
sudo systemctl enable --now kamala-crystallization.timer
```

El primer `install.py` comprueba el destino. `--install` instala el servicio,
el temporizador y una cuenta sin inicio de sesión. Conserva la configuración
existente y copia los archivos reemplazados en
`/var/backups/kamala-crystallization/`. Para otra raíz web, indicar
`--root /ruta/a/html` en ambas llamadas al instalador.

```bash
sudo systemctl list-timers kamala-crystallization.timer
sudo journalctl -u kamala-crystallization.service -n 20 --no-pager
curl -fsS https://www.kamala.pro/telemetry-crystallization/state.json
```

La primera captura devuelve `waiting-config`, `frame_size` y `observations: []`.
`updated_at` marca la captura que produjo el estado. Si se pierde la cámara,
el diario muestra el fallo, el temporizador vuelve a intentarlo y la página
marca la lectura como antigua a los tres minutos.

## Dar de alta una muestra

La última imagen se guarda en `/var/lib/kamala-crystallization/latest.jpg`.
Usar sus píxeles para elegir un recorte fijo con fondo estable, dejando fuera
el borde de la gota, los rótulos y los reflejos.

```bash
sudoedit /etc/kamala/crystallization.json
```

| Campo | Ajuste |
| --- | --- |
| `source` | URL MJPEG o JPEG de Mic 1. El valor inicial apunta a cam5. |
| `sample_id`, `material` | Códigos públicos de hasta 32 caracteres. Empezar con letra o número. Usar letras, números, guiones o guiones bajos. |
| `condition_code` | Código ciego opcional de hasta 16 caracteres con el mismo alfabeto. Guardar la clave por separado. |
| `phase` | `null` para configurar. Anotar `0` líquido, `1` aparición, `2` crecimiento o `3` final observado. |
| `roi` | `[x, y, ancho, alto]` en píxeles de la imagen original, con origen arriba a la izquierda. `null` durante la configuración. |
| `north_deg` | Ángulo de la marca norte en la imagen, medido desde arriba en sentido horario, de `0` a menos de `360`. `null` hasta comprobar la marca. |
| `mirrored` | `true` si la marca este confirma inversión del sentido angular en la imagen. |
| `record_interval_minutes` | `15` por defecto. Se registra de inmediato un cambio de muestra, condición, fase o calibración. |

Con el recorte y el código definidos, capturar una referencia cuando el
campo está líquido. Para una muestra que ya contiene cristales, la
referencia permitirá seguir los cambios posteriores a la captura.

```bash
sudo -u kamala-crystallization env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  /usr/bin/python3 -I /usr/local/libexec/kamala/crystallization_feed.py --reference
sudo systemctl start kamala-crystallization.service
```

Si coincide con la captura periódica, esperar a que termine y repetir la
referencia. Rehacerla con cada muestra o cambio de recorte, cámara, enfoque
o encuadre. La captura sigue activa al marcar la fase `3`. Para parar el
muestreo, ejecutar `sudo systemctl disable --now kamala-crystallization.timer`.

## Lectura de los ejes

En las fases 1 a 3 el colector compara el recorte en gris con la referencia,
compensa un cambio uniforme de brillo y ajusta un eje a cada región alargada
que cambió. Descarta regiones cortadas por el borde y campos con poco detalle
o cambios demasiado extensos. Los umbrales de contraste, área mínima,
elongación y detalle se ajustan en el JSON. El área y el detalle se calculan
en el recorte reducido a un máximo de 768 píxeles por lado.

Los ejes son estimaciones de imagen. Conviene cotejarlos con Mic 1, ya que
una burbuja alargada, una sombra o un desplazamiento también pueden generar
una región candidata. La fase se registra según la observación de campo.
La página corrige los ejes con el norte y el espejo una vez calibrados.

El archivo `state.example.json` documenta el contrato con valores sintéticos.
En producción se publica de forma atómica un JSON de hasta 128 KiB con las
últimas 200 observaciones disponibles. La captura JPEG, la referencia y el
historial SQLite de hasta 4096 observaciones quedan en el directorio privado.

Si nginx almacena el JSON en caché, se puede añadir este bloque al `server`
HTTPS que ya sirve la web y validar con `sudo nginx -t` antes de recargar.

```nginx
location = /telemetry-crystallization/state.json {
    default_type application/json;
    add_header Cache-Control "no-store" always;
    open_file_cache off;
    try_files $uri =404;
}
```
