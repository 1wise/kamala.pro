#!/usr/bin/env python3
# Timestamp: 2026-12-03 | Version: 3.0.1 | Author & Credits: https://www.alawise.es/1-s
"""Prepare original illustrations and the existing game widgets for one offline page."""
import base64
from io import BytesIO
import json
from pathlib import Path

from PIL import Image
from chance_widgets import crt_prb

raiz = Path(__file__).resolve().parents[1]
imagenes = raiz / "dist/assets"
juegos = ("dice", "coins", "cards", "runes", "yijing")


def uri_img(ruta):
    if ruta.suffix == ".svg":
        tipo = "svg+xml"
        datos = ruta.read_bytes()
    else:
        # Smaller copies keep the standalone HTML within the site's per-asset limit.
        # The source decks and full-resolution web galleries retain their original files.
        tipo = "webp"
        with Image.open(ruta) as img:
            img.thumbnail((600, 900) if ruta.suffix == ".webp" else (420, 420), Image.Resampling.LANCZOS)
            buf = BytesIO()
            img.save(buf, format="WEBP", quality=81, method=4)
            datos = buf.getvalue()
    return "data:image/" + tipo + ";base64," + base64.b64encode(datos).decode("ascii")


arte = {}
for catalogo in ("playing-cards.json", "tarot.json"):
    cartas = json.loads((raiz / "src" / catalogo).read_text())["cards"]
    for carta in cartas:
        nombre = carta["art"]
        arte[nombre] = uri_img(raiz / "dist" / nombre.lstrip("/"))
for nombre in ("coin-relief-v2.png", "coin-cross-relief-v2.png",
               "suit-coins.svg", "suit-cups.svg", "suit-swords.svg", "suit-batons.svg"):
    arte["/assets/" + nombre] = uri_img(imagenes / nombre)
print(json.dumps({"juegos": [crt_prb(juego, portable=True) for juego in juegos], "arte": arte},
                 ensure_ascii=False, separators=(",", ":")))
