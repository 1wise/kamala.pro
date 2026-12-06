# Kamala portátil con cámaras

La descarga comprende `chance-games.html`, `keys-lab.html` y `api/entropy.php`.
Cada tirada o generación solicita una muestra nueva al servidor elegido. El
navegador añade su propia aleatoriedad. Las claves se generan en la pestaña.

## Abrir los HTML

Al abrir un HTML desde disco, el selector usa el observatorio público de Kamala.
Hace falta conexión al muestreador para recibir una muestra de cámara.
Cada juego permite escoger la mezcla automática o una cámara concreta. La
tirada indica la cámara y la cantidad de bytes de imagen recibidos. Si la
cámara falla, se conserva la mano, el tablero y el historial. En Entropy Lab,
la opción «Require a camera sample» viene activada. «Browser only» permite
hacer una prueba expresamente con el generador local.

## Alojar el conjunto con cámaras propias

Extraer los dos HTML y el directorio `api/` en la misma carpeta de un servidor
con PHP 8.2 o posterior y la extensión cURL. Se admite un subdirectorio. Usar
HTTPS o localhost para disponer de Web Crypto en el laboratorio. La edición
del ZIP selecciona «This installation · api/entropy.php» al servirse por HTTP(S).
En las descargas HTML individuales esta opción también se puede elegir a mano.

El muestreador acepta JPEG o MJPEG. En el entorno del proceso PHP se configura
una URL por cámara. Por ejemplo, en el pool de PHP-FPM:

```ini
env[KAMALA_CAM1_URL] = http://camara.lan:8080/?out_fmt=stream
```

Se admiten `KAMALA_CAM1_URL` a `KAMALA_CAM5_URL`. Con una o más variables
configuradas, la selección automática se limita a esas cámaras. Con la
configuración de fábrica se usan los streams del observatorio. En Kamala,
CAM4 es el péndulo y CAM5 es el microscopio. La instalación pública necesita
la versión de PHP que admite CAM5 para seleccionarla individualmente.

Para una prueba local con una cámara accesible desde el equipo, desde la
carpeta extraída:

```sh
KAMALA_CAM1_URL='http://camara.lan:8080/?out_fmt=stream' php -S 127.0.0.1:8088
```

Abrir `http://127.0.0.1:8088/chance-games.html` o
`http://127.0.0.1:8088/keys-lab.html`. Para comprobar el muestreo, abrir
`http://127.0.0.1:8088/api/entropy.php?src=cam1` y buscar
`"mode":"stream+system"`, `"source":"cam1"` y `sample_bytes` mayor que cero.
El servidor limita el ritmo a una captura por segundo. Esperar un instante
antes de la siguiente tirada. Las URLs de los streams se establecen en el
servidor. El visitante selecciona un identificador, de cam1 a cam5.

El conjunto de claves incluye la clave privada, la pública OpenSSH y
`fingerprint.txt` con la huella SHA-256 y su representación ASCII. El dibujo
se comprueba con `ssh-keygen -lvf archivo.pub`.
