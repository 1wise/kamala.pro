# Péndulo y windchime en Excalibur

Timestamp: 2026-12-03 | Version: 3.6.0 (colector) / 4.4.0 (CV)
Author & Credits: https://www.alawise.es/1-s

| Equipo y proceso | Entrada | Salida |
| --- | --- | --- |
| minimaqui, captura KAM4 | Cámara | MJPEG crudo en el puerto 8080 |
| Excalibur, CV 4.4.0 | `http://10.42.0.41:8080/?out_fmt=stream` | MJPEG anotado en 8074, con `X-1wise-Pendulum` en cada fotograma |
| Excalibur, colector 3.6.0 | `http://127.0.0.1:8074/?out_fmt=stream` | `/telemetry-pendulum/state.json` para el observatorio |

Ejecutar los comandos desde la carpeta que contiene este documento.

## Identificar una instalación en funcionamiento

```sh
sudo ss -ltnp 'sport = :8074'
curl -fsS --max-time 3 'http://127.0.0.1:8074/?out_fmt=status'
systemctl status kamala-pendulum.service --no-pager
```

Si el puerto ya devuelve fotogramas con telemetría reciente, conservar la unidad de CV existente. La unidad incluida bajo `kam4-cv/` sirve para instalaciones nuevas. El campo `Frames` cuenta las entradas de una cola de hasta 60 fotogramas. La marca temporal del primer campo de `Telemetry` debe avanzar entre consultas.

## Instalar el intérprete KAM4 en un Excalibur nuevo

```sh
sudo dnf install python3-opencv python3-numpy
sudo install -D -m 0644 kam4-cv/cv-kam4-excalibur.py /usr/local/libexec/kamala/cv-kam4-excalibur.py
sudo install -D -m 0644 kam4-cv/kamala-kam4-cv.service /etc/systemd/system/kamala-kam4-cv.service
sudo systemctl daemon-reload
sudo systemctl enable --now kamala-kam4-cv.service
```

La unidad utiliza la cuenta dinámica de systemd. El script original registra eventos en `/opt/1wise/pecks/pendulum.log` dentro del servicio. En el anfitrión se consultan en `/var/log/kamala-kam4-cv/pendulum.log` tras la primera alarma. Los mensajes del proceso están en `journalctl -u kamala-kam4-cv.service`. Para otra cámara o puerto, definir `KAMALA_KAM4_SOURCE` y `KAMALA_KAM4_PORT` en `/etc/sysconfig/kamala-kam4-cv` y reiniciar esta unidad. El script original escucha en todas las interfaces.

Los archivos de `camera-reference/` son referencias históricas. La versión 3.5.9 documenta la captura anterior. La versión 4.2.8 conserva el intérprete previo de Excalibur con la sangría de su línea 118 corregida. Para la instalación actual se usa la versión 4.4.0 de `kam4-cv/`.

## Instalar o actualizar el colector JSON

El instalador está preparado para una raíz web existente con las dos páginas del péndulo. Antes de modificarla:

```sh
python3 install.py --root /var/www/kamala.pro/html
python3 tests/test_protocol.py
python3 tests/test_wind.py
```

Para aplicar la actualización, ejecutar `sudo python3 install.py --root /var/www/kamala.pro/html --install`. El instalador muestra la ruta de respaldo y conserva `/etc/sysconfig/kamala-pendulum` si ya existe. En una migración desde el CV de cámara, comprobar la URL con `sudo grep '^KAMALA_PENDULUM_URL=' /etc/sysconfig/kamala-pendulum`. Si apunta a minimaqui, cambiar esa línea con `sudoedit /etc/sysconfig/kamala-pendulum`:

```ini
KAMALA_PENDULUM_URL=http://127.0.0.1:8074/?out_fmt=stream
```

Activar una instalación nueva con `sudo systemctl enable --now kamala-pendulum.service`. Para cargar una actualización en el servicio que ya está activo, usar `sudo systemctl restart kamala-pendulum.service`. Comprobar el resultado:

```sh
curl -fsS 'https://www.kamala.pro/telemetry-pendulum/state.json' |
  jq '{status,error,received_at,frames_received,fit_pct:.sample.fit_pct}'
```

Dos muestras sucesivas deben tener `status: "live"`, timestamps de recepción recientes y contador creciente. Una entrada de vídeo crudo produce `missing-pendulum-header`. Un puerto inaccesible puede producir `source-unavailable`.

## Publicación

El panel, la gráfica DH y el CSV leen el JSON versión 3. Para consumirlo desde el origen de Sites, aplicar las cabeceras de `sites-telemetry-cors.conf` a las ubicaciones JSON existentes, validar con `nginx -t` y recargar Nginx.

El CSV conserva XYZ y añade inclinación, DH, turbulencia, factor, umbral XY estimado y supresión de alarmas. Las muestras antiguas dejan vacíos los campos de viento. La magnitud DH mide la disociación óptica entre las referencias. El protocolo está en `PROTOCOL.md`.
