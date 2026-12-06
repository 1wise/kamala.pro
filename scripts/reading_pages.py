# Timestamp: 2026-11-19 | Version: 3.0.0
# Author & Credits: https://www.alawise.es/1-s
"""Build independent reading guides with honest locale and script metadata."""
import shutil
from pathlib import Path
from string import Template
from page_meta import crt_met, dat_met

LECTURAS = {
    'krl': ('/krl/', 'krl', 'Karjalan kieli', 'Carelio de Viena para observar la naturaleza y escuchar el canto oral.'),
    'runic': ('/krl/runic/', 'es', 'Leer en runas', 'Taller de transliteración contemporánea de cuatro palabras carelias.'),
    'he': ('/he/', 'he', 'בין תצפית לנבואה', 'קריאה עברית בנבואה ובמיסטיקה היהודית לצד תרגילי תצפית במצפה קמאלה.'),
}

def crear_lecturas(raiz):
    origen = raiz / 'src/readers'
    destino = raiz / 'dist'
    plantilla = Template((origen / 'layout.html').read_text())
    shutil.copyfile(origen / 'readers.css', destino / 'readers.css')
    for clave, (ruta, idioma, titulo, descripcion) in LECTURAS.items():
        hebreo = idioma == 'he'
        enlaces = []
        for otra, (url, lengua, nombre, _) in LECTURAS.items():
            activo = ' aria-current="page"' if otra == clave else ''
            etiqueta = 'עברית' if otra == 'he' else nombre
            enlaces.append(f'<a href="{url}" lang="{lengua}" dir="auto"{activo}>{etiqueta}</a>')
        meta = crt_met(ruta, titulo, descripcion)
        # Report a region only where it is meaningful to this edition.
        meta = meta.replace('content="en_US"', 'content="he_IL"' if hebreo else 'content="es_ES"') if idioma != 'krl' else meta.replace('<meta property="og:locale" content="en_US">','')
        pagina = plantilla.substitute(lang=idioma, direction='rtl' if hebreo else 'ltr',
            metadata=meta, release=dat_met['release'], home='/' if hebreo else '/es/',
            home_label='מצפה קמאלה' if hebreo else 'Observatorio Kamala',
            nav_label='מדריכי קריאה' if hebreo else 'Guías de lectura',
            contact='/kamala' if hebreo else '/es/kamala', contact_label='יצירת קשר' if hebreo else 'Contacto',
            skip='דילוג לתוכן' if hebreo else 'Saltar al contenido',
            links=''.join(enlaces), body=(origen / (clave+'.html')).read_text())
        archivo = destino / ruta.strip('/') / 'index.html'
        archivo.parent.mkdir(exist_ok=True, parents=True)
        archivo.write_text(pagina)
