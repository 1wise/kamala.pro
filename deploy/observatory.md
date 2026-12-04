# Instalación de los servicios del observatorio

| Servicio | Fuentes e instalación | Función |
| --- | --- | --- |
| KAM4 CV 4.4.0 | [Péndulo y windchime](pendulum-wind-3.6.0/INSTALAR.md) | Excalibur interpreta el vídeo crudo de minimaqui, dibuja las referencias y sirve fotogramas con telemetría en el puerto 8074. |
| Colector del péndulo 3.6.0 | [Instalación y actualización](pendulum-wind-3.6.0/INSTALAR.md#instalar-o-actualizar-el-colector-json) | Lee el flujo anotado local y publica el estado y el historial que utiliza la web. |
| Cristalización 1.0.0 | [Microscopio, servicio y temporizador](recovered/kamala-crystallization-daemon-1.0.0/INSTALAR.md) | Captura Mic 1 (cam5), conserva la referencia y estima los ejes de los cambios visuales. El temporizador toma una muestra por minuto. |

Para cristalización, el instalador, el servicio, el temporizador y las configuraciones de ejemplo están juntos en el directorio de la guía. Una instalación nueva requiere configurar la muestra, la región de interés y la referencia antes de estimar los ejes.

Las versiones históricas de captura y CV están bajo `pendulum-wind-3.6.0/camera-reference/` y `recovered/`. El ZIP de fuentes para Git incorpora los directorios de instalación completos.
