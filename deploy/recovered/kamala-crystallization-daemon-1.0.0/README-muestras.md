# Cambio de muestra · Kamala Mic 1 (Excalibur)

El cambio se realiza **antes de retirar la muestra del microscopio**. El
asistente pausa el temporizador y espera la captura en curso, bloquea el
colector, copia la sesión anterior y pide al operador que cambie la muestra.
Captura la referencia y la primera observación en un directorio privado
temporal; sólo si ambas son válidas instala los nuevos archivos y reanuda
el temporizador. No cambia el servicio, la cámara, la frecuencia, el ROI,
el norte ni el espejo. Si se cambia el encuadre, hay que revisar ROI y
calibración antes de iniciar la operación.

Instalación (desde esta carpeta):

```bash
sudo install -o root -g root -m 0755 kamala-nueva-muestra /usr/local/sbin/kamala-nueva-muestra
```

Uso habitual, con la muestra anterior todavía en su sitio:

```bash
sudo kamala-nueva-muestra CRISTALES-002
```

En la pausa, colocar la muestra nueva y pulsar Enter. La fase inicial es
0 (líquido), salvo que el operador indique otra. Por ejemplo:

```bash
sudo kamala-nueva-muestra CRISTALES-003 --material inositol-cuso4 --condition B --phase 1
```

La fase 1 significa aparición; 2 crecimiento; 3 final. Los códigos públicos
no deben contener datos privados. Si se ha detenido el temporizador **antes**
de cambiar la muestra física, puede usarse `--ready` para no esperar la
confirmación interactiva. El ID debe ser distinto; `--same-id` sólo para
una nueva sesión deliberada con el mismo identificador.

El directorio privado `/var/backups/kamala-crystallization/muestra-*`
guarda la referencia, última imagen, historial SQLite, configuración previa
y ambos JSON si existían. El archivo `state.json.bak` antiguo se retira de
la raíz pública sólo tras haberse archivado y verificado la copia. No se
borran archivos de sesiones anteriores. No modificar ni publicar las copias
privadas. El historial inicial contiene sólo la muestra nueva.

Si falla una captura, el estado anterior permanece intacto. Si falla un
reemplazo, se intenta restaurar la copia anterior. En los dos casos el
temporizador permanece detenido: no reanudar la adquisición con una muestra
física nueva y su referencia antigua. Corrige el fallo y repite; si se
interrumpió en el momento de la instalación, revisa los archivos y la
copia antes de reactivar la captura. Un fallo exclusivo al arrancar el
temporizador después de confirmar el cambio no cancela la nueva sesión.

Pruebas reproducibles: `python3 -m unittest -v test_new_sample.py` (servidor
JPEG sintético local, colector real de este directorio, systemd simulado).
En producción el asistente ejecuta el colector instalado. No se ha ejecutado
el cambio en Excalibur; el operador conserva el control de la muestra.

Créditos: https://www.alawise.es/1-s
