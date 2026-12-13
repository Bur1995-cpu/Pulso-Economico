#!/usr/bin/env python3
"""
Pulso Económico — recolector automático de noticias.

Lee las fuentes RSS de fuentes.json, clasifica cada noticia por tema,
elimina duplicados, guarda un archivo histórico en data/noticias.json
y genera la web estática en la carpeta site/.

Uso:  python scripts/actualizar.py
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import requests

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = json.loads((RAIZ / "config.json").read_text("utf-8"))
FUENTES = json.loads(Path(os.environ.get("FUENTES", RAIZ / "fuentes.json")).read_text("utf-8"))
ARCHIVO = RAIZ / "data" / "noticias.json"
PLANTILLA = RAIZ / "plantilla"
SALIDA = RAIZ / "site"

AGENTE = "Mozilla/5.0 (compatible; PulsoEconomicoBot/1.0; +https://github.com/)"
AHORA = datetime.now(timezone.utc)
ZONA = ZoneInfo(CONFIG.get("zona_horaria", "UTC"))
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


# ---------------------------------------------------------------- utilidades
def sin_acentos(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def limpiar_html(texto: str) -> str:
    texto = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", texto or "", flags=re.S | re.I)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = html.unescape(texto)
    return re.sub(r"\s+", " ", texto).strip()


def recortar(texto: str, n: int) -> str:
    if len(texto) <= n:
        return texto
    corte = texto[:n].rsplit(" ", 1)[0].rstrip(",.;:-–— ")
    return corte + "…"


def clave(titulo: str) -> str:
    return re.sub(r"[^a-z0-9]", "", sin_acentos(titulo))[:90]


PATRONES_TEMAS = {
    tema: re.compile(r"\b(" + "|".join(re.escape(sin_acentos(p)) for p in palabras) + r")\b")
    for tema, palabras in CONFIG["temas"].items()
}


def clasificar(texto: str) -> list[str]:
    t = sin_acentos(texto)
    puntos = {tema: len(p.findall(t)) for tema, p in PATRONES_TEMAS.items()}
    temas = [tema for tema, n in sorted(puntos.items(), key=lambda x: -x[1]) if n]
    return temas[:3] or ["Economía"]


def buscar_imagen(e) -> str:
    for campo in ("media_content", "media_thumbnail"):
        for m in e.get(campo, []) or []:
            url = m.get("url", "")
            if url and (m.get("medium") in (None, "image") or re.search(r"\.(jpe?g|png|webp)", url, re.I)):
                return url
    for enc in e.get("enclosures", []) or []:
        if enc.get("type", "").startswith("image") and enc.get("href"):
            return enc["href"]
    bloque = (e.get("content") or [{}])[0].get("value", "") + e.get("summary", "")
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', bloque)
    return m.group(1) if m else ""


def fecha_de(e) -> datetime:
    for campo in ("published_parsed", "updated_parsed"):
        t = e.get(campo)
        if t:
            f = datetime(*t[:6], tzinfo=timezone.utc)
            return min(f, AHORA)  # algunas fuentes publican fechas futuras
    return AHORA


# ---------------------------------------------------------------- recolección
def leer_fuente(fuente: dict) -> tuple[dict, list[dict]]:
    estado = {"nombre": fuente["nombre"], "idioma": fuente["idioma"], "ok": False, "n": 0, "error": ""}
    try:
        url = fuente["url"]
        if url.startswith("http"):
            r = requests.get(url, headers={"User-Agent": AGENTE}, timeout=25)
            r.raise_for_status()
            datos = feedparser.parse(r.content)
        else:  # archivo local (pruebas)
            datos = feedparser.parse(str(RAIZ / url))
        if not datos.entries:
            raise ValueError("la fuente no devolvió noticias")
    except Exception as exc:  # una fuente caída nunca detiene el sitio
        estado["error"] = str(exc)[:160]
        return estado, []

    noticias = []
    for e in datos.entries[: CONFIG["max_por_fuente"]]:
        titulo = limpiar_html(e.get("title", ""))
        enlace = e.get("link", "")
        if not titulo or not enlace:
            continue
        resumen = limpiar_html(e.get("summary", "") or e.get("description", ""))
        if clave(resumen).startswith(clave(titulo)[:40]):
            resumen = ""  # algunas fuentes repiten el título como resumen
        noticias.append({
            "titulo": titulo,
            "enlace": enlace,
            "resumen": recortar(resumen, CONFIG["longitud_resumen"]),
            "fuente": fuente["nombre"],
            "idioma": fuente["idioma"],
            "region": fuente.get("region", ""),
            "imagen": buscar_imagen(e),
            "fecha": fecha_de(e).isoformat(),
            "temas": clasificar(f"{titulo} {resumen}"),
        })
    estado.update(ok=True, n=len(noticias))
    return estado, noticias


def recolectar() -> tuple[list[dict], list[dict]]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        resultados = list(pool.map(leer_fuente, FUENTES))
    estados = [r[0] for r in resultados]
    nuevas = [n for r in resultados for n in r[1]]
    for s in estados:
        print(f"  {'✓' if s['ok'] else '✗'} {s['nombre']:<20} {s['n']:>3} noticias  {s['error']}")
    return estados, nuevas


def fusionar(nuevas: list[dict]) -> list[dict]:
    """Une lo nuevo con el archivo histórico, sin duplicados, y poda lo antiguo."""
    archivo = json.loads(ARCHIVO.read_text("utf-8")) if ARCHIVO.exists() else []
    limite = AHORA - timedelta(days=CONFIG["dias_archivo"])
    por_enlace, por_titulo, salida = set(), set(), []
    for n in sorted(archivo + nuevas, key=lambda x: x["fecha"]):  # conserva la primera aparición
        k = clave(n["titulo"])
        if n["enlace"] in por_enlace or k in por_titulo:
            continue
        if datetime.fromisoformat(n["fecha"]) < limite:
            continue
        por_enlace.add(n["enlace"])
        por_titulo.add(k)
        salida.append(n)
    salida.sort(key=lambda x: x["fecha"], reverse=True)
    return salida


def leer_trm() -> list[dict]:
    """TRM oficial (Superintendencia Financiera) desde datos.gov.co, últimos 45 registros."""
    try:
        r = requests.get("https://www.datos.gov.co/resource/32sa-8pi3.json",
                         params={"$limit": 45, "$order": "vigenciadesde DESC"},
                         headers={"User-Agent": AGENTE}, timeout=25)
        r.raise_for_status()
        serie = [{"fecha": d["vigenciadesde"][:10], "valor": round(float(d["valor"]), 2)} for d in r.json()]
        print(f"  ✓ TRM                  {serie[0]['valor']} ({serie[0]['fecha']})")
        return serie
    except Exception as exc:
        print(f"  ✗ TRM                  {str(exc)[:120]}")
        return []


# ---------------------------------------------------------------- generación
def esc(t: str) -> str:
    return html.escape(t or "", quote=True)


def hora_local(iso: str) -> str:
    f = datetime.fromisoformat(iso).astimezone(ZONA)
    return f"{f.day} {MESES[f.month - 1][:3]}, {f:%H:%M}"


def tarjeta(n: dict, clase: str = "nota") -> str:
    temas = " ".join(sin_acentos(t).replace(" ", "-") for t in n["temas"])
    img = ""
    if n["imagen"]:
        img = (f'<a class="nota-img" href="{esc(n["enlace"])}" target="_blank" rel="noopener" tabindex="-1">'
               f'<img src="{esc(n["imagen"])}" alt="" loading="lazy" referrerpolicy="no-referrer" '
               f'onerror="this.parentNode.remove()"></a>')
    idioma = '<span class="idioma">EN</span>' if n["idioma"] == "en" else ""
    resumen = f'<p>{esc(n["resumen"])}</p>' if n["resumen"] else ""
    buscable = esc(sin_acentos(f'{n["titulo"]} {n["resumen"]} {n["fuente"]}'))
    return (
        f'<article class="{clase}" data-temas="{temas}" data-idioma="{n["idioma"]}" data-texto="{buscable}">'
        f'{img}<div class="nota-cuerpo">'
        f'<div class="meta"><span class="tema">{esc(n["temas"][0])}</span>{idioma}</div>'
        f'<h3><a href="{esc(n["enlace"])}" target="_blank" rel="noopener">{esc(n["titulo"])}</a></h3>'
        f'{resumen}'
        f'<div class="pie"><span class="fuente">{esc(n["fuente"])}</span>'
        f'<time datetime="{n["fecha"]}">{hora_local(n["fecha"])}</time></div>'
        f'</div></article>'
    )


def generar(noticias: list[dict], estados: list[dict]) -> None:
    visibles = noticias[: CONFIG["max_en_pagina"]]
    # Portada: la más reciente con imagen como principal + 4 secundarias
    recientes = [n for n in visibles if datetime.fromisoformat(n["fecha"]) > AHORA - timedelta(hours=12)] or visibles
    con_img = [n for n in recientes if n["imagen"]]
    principal = con_img[0] if con_img else (recientes[0] if recientes else None)
    secundarias = [n for n in recientes if n is not principal][:4]
    portada = {id(n) for n in [principal, *secundarias] if n}

    lista = "\n".join(
        tarjeta(n, "nota en-portada" if id(n) in portada else "nota") for n in visibles
    )
    destacado = ""
    if principal:
        destacado = tarjeta(principal, "nota principal") + '<div class="secundarias">' + \
            "".join(tarjeta(n, "nota secundaria") for n in secundarias) + "</div>"

    conteo: dict[str, int] = {}
    for n in visibles:
        for t in n["temas"]:
            conteo[t] = conteo.get(t, 0) + 1
    orden_temas = [t for t in [*CONFIG["temas"], "Economía"] if conteo.get(t)]
    chips = "".join(
        f'<button class="chip" data-tema="{sin_acentos(t).replace(" ", "-")}">{esc(t)}'
        f'<span>{conteo[t]}</span></button>' for t in orden_temas
    )
    fuentes = "".join(
        f'<li class="{"ok" if s["ok"] else "caida"}" title="{esc(s["error"])}">'
        f'<span>{esc(s["nombre"])}</span><b>{s["n"] if s["ok"] else "sin conexión"}</b></li>'
        for s in sorted(estados, key=lambda s: (not s["ok"], s["nombre"]))
    )
    local = AHORA.astimezone(ZONA)
    fecha_larga = f"{DIAS[local.weekday()]} {local.day} de {MESES[local.month - 1]} de {local.year}"

    reemplazos = {
        "{{NOMBRE}}": esc(CONFIG["nombre_sitio"]),
        "{{LEMA}}": esc(CONFIG["lema"]),
        "{{URL}}": esc(CONFIG["url_sitio"]),
        "{{FECHA_LARGA}}": fecha_larga.capitalize(),
        "{{ACTUALIZADO_ISO}}": AHORA.isoformat(),
        "{{ACTUALIZADO}}": f"{local:%H:%M}",
        "{{TOTAL}}": str(len(visibles)),
        "{{N_FUENTES}}": str(sum(s["ok"] for s in estados)),
        "{{DESTACADO}}": destacado,
        "{{LISTA}}": lista,
        "{{CHIPS}}": chips,
        "{{FUENTES}}": fuentes,
        "{{ANIO}}": str(local.year),
    }
    pagina = (PLANTILLA / "index.html").read_text("utf-8")
    for k, v in reemplazos.items():
        pagina = pagina.replace(k, v)

    if SALIDA.exists():
        shutil.rmtree(SALIDA)
    SALIDA.mkdir(parents=True)
    (SALIDA / "index.html").write_text(pagina, "utf-8")
    for f in ("estilos.css", "app.js", "favicon.svg"):
        shutil.copy(PLANTILLA / f, SALIDA / f)
    (SALIDA / ".nojekyll").write_text("")
    (SALIDA / "noticias.json").write_text(json.dumps(visibles, ensure_ascii=False), "utf-8")
    (SALIDA / "estado.json").write_text(
        json.dumps({"actualizado": AHORA.isoformat(), "fuentes": estados}, ensure_ascii=False, indent=1), "utf-8")
    (SALIDA / "feed.xml").write_text(rss(visibles[:60]), "utf-8")
    (SALIDA / "mercado.json").write_text(
        json.dumps({"actualizado": AHORA.isoformat(), "trm": leer_trm()}, ensure_ascii=False), "utf-8")
    if (RAIZ / "app").is_dir():  # la app de herramientas se publica en /app/
        shutil.copytree(RAIZ / "app", SALIDA / "app")


def rss(noticias: list[dict]) -> str:
    items = "".join(
        f"<item><title>{esc(n['titulo'])}</title><link>{esc(n['enlace'])}</link>"
        f"<guid isPermaLink=\"true\">{esc(n['enlace'])}</guid>"
        f"<description>{esc(n['resumen'])}</description><source url=\"{esc(n['enlace'])}\">{esc(n['fuente'])}</source>"
        f"<category>{esc(n['temas'][0])}</category>"
        f"<pubDate>{format_datetime(datetime.fromisoformat(n['fecha']))}</pubDate></item>"
        for n in noticias
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
        f"<title>{esc(CONFIG['nombre_sitio'])}</title><link>{esc(CONFIG['url_sitio'])}</link>"
        f"<description>{esc(CONFIG['lema'])}</description><language>es</language>"
        f"<lastBuildDate>{format_datetime(AHORA)}</lastBuildDate>{items}</channel></rss>"
    )


# ---------------------------------------------------------------- principal
def main() -> int:
    print(f"Actualizando {CONFIG['nombre_sitio']} — {AHORA:%Y-%m-%d %H:%M} UTC")
    estados, nuevas = recolectar()
    noticias = fusionar(nuevas)
    if not noticias:
        print("ERROR: no hay ninguna noticia (todas las fuentes fallaron y el archivo está vacío).")
        return 1
    ARCHIVO.parent.mkdir(exist_ok=True)
    ARCHIVO.write_text(json.dumps(noticias, ensure_ascii=False, indent=0), "utf-8")
    generar(noticias, estados)
    ok = sum(s["ok"] for s in estados)
    print(f"Listo: {len(nuevas)} leídas, {len(noticias)} en archivo, {ok}/{len(estados)} fuentes activas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
