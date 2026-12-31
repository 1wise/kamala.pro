# Kamala · Uudenvuodentina · 2027-01-01

Artículo cultural independiente ES/EN y colección de postales de Henri W. Sirkia (1wise.es). Cinco años documentados: 2022, 2023, 2025, 2026 y 2027. 2020, 2021 y 2024 no confirmados. El artículo cita SKS, el Museo Nacional de Finlandia, thisisFINLAND y Tukes/THL; no copia sus fotografías. Las ocho imágenes son copias web optimizadas sin metadatos de la colección del autor: siete postales y una fotografía documental de 2027. Las dos postales de 2027 son interpretaciones artísticas asistidas por IA y no sustituyen la fotografía de la pieza.

Los originales y el inventario privado de Drive no están en este repositorio. No se asigna una licencia abierta adicional a las imágenes.

## Instalación incremental en Excalibur

Comprobar primero la raíz actual del vhost de Kamala (documentada en este repositorio como /var/www/kamala.pro/html). El instalador modifica solo los dos índices del capítulo y las copias de la galería. No reconstruye otros módulos ni requiere reiniciar Nginx, PHP, cámaras o servicios.

Desde la raíz de este checkout:

    sudo python3 scripts/install-molybdomancy.py /var/www/kamala.pro/html --check
    sudo python3 scripts/install-molybdomancy.py /var/www/kamala.pro/html
    sudo restorecon -RF /var/www/kamala.pro/html/techniques/molybdomancy /var/www/kamala.pro/html/es/techniques/molybdomancy

Conservar una copia previa de ambos índices y de gallery si existía. Las ejecuciones repetidas no duplican enlaces ni borran archivos ajenos. La construcción normal también ejecuta este instalador después de la generación multilingüe.

Rutas finales:
- ES: /techniques/molybdomancy/gallery/es.html
- EN: /techniques/molybdomancy/gallery/index.html

La galería es estática, sin consultas a Drive ni JavaScript.
