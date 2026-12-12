# Pulso Económico

Página web de noticias de economía mundial (en español e inglés) que **se actualiza sola cada hora**, gratis, alojada en GitHub Pages.

## Cómo funciona

```
Cada hora (GitHub Actions)
  └─ scripts/actualizar.py
       1. Lee las fuentes RSS de fuentes.json
       2. Clasifica cada noticia por tema (config.json → "temas")
       3. Quita duplicados y guarda 14 días de historial en data/noticias.json
       4. Genera la web en site/ (portada, filtros, buscador, feed RSS propio)
  └─ Publica site/ en GitHub Pages
```

Si una fuente falla, el sitio sigue funcionando con las demás, y la fuente caída aparece en rojo en la columna «Fuentes».

---

## Puesta en marcha (unos 10 minutos, sin programar)

1. **Crea una cuenta** en https://github.com (gratis) si todavía no tienes una.
2. **Crea un repositorio nuevo**: botón **New** → nombre `pulso-economico` → **Public** → **Create repository**.
3. **Sube los archivos**: en el repositorio vacío pulsa **uploading an existing file** y arrastra *todo el contenido* de esta carpeta (incluida la carpeta oculta `.github`).
   - La carpeta `.github` está oculta en muchos sistemas. Si no la ves, crea el archivo a mano: **Add file → Create new file**, escribe como nombre `.github/workflows/actualizar.yml` y pega el contenido de ese archivo.
4. **Activa GitHub Pages**: **Settings → Pages → Source: GitHub Actions**.
5. **Permisos del robot**: **Settings → Actions → General → Workflow permissions → Read and write permissions → Save**.
6. **Primera ejecución**: pestaña **Actions → Actualizar noticias → Run workflow**.
7. Al cabo de 1–2 minutos tu web estará en:
   `https://TU-USUARIO.github.io/pulso-economico/`
8. Edita `config.json` y cambia `url_sitio` por esa dirección (para que el feed RSS apunte bien).

A partir de ahí se actualiza sola cada hora. No tienes que hacer nada más.

---

## Personalizar

| Quiero… | Edita |
|---|---|
| Cambiar el nombre o el lema | `config.json` → `nombre_sitio`, `lema` |
| Añadir o quitar periódicos | `fuentes.json` (nombre, url del RSS, idioma `es`/`en`) |
| Cambiar los temas o sus palabras clave | `config.json` → `temas` |
| Cambiar la frecuencia | `.github/workflows/actualizar.yml` → `cron` (`"7 */3 * * *"` = cada 3 horas) |
| Cambiar colores o tipografía | `plantilla/estilos.css` (variables al principio) |
| Cambiar el diseño de la página | `plantilla/index.html` |
| Guardar más o menos días | `config.json` → `dias_archivo` |

**Cómo encontrar el RSS de un periódico:** busca «nombre del periódico RSS economía», o añade `/rss` o `/feed` a su dirección. Debe ser una dirección que, al abrirla, muestre XML.

## Dominio propio (opcional)

Si compras un dominio (por ejemplo `pulsoeconomico.com`), ve a **Settings → Pages → Custom domain** y sigue las instrucciones de DNS de GitHub.

## Probar en tu computador (opcional)

```bash
pip install -r requirements.txt
python scripts/actualizar.py          # con las fuentes reales
# o, sin internet, con noticias de ejemplo:
FUENTES=pruebas/fuentes_prueba.json python scripts/actualizar.py
```
Después abre `site/index.html` en el navegador. (Si usas las pruebas, borra después `data/noticias.json` o deja dentro solo `[]`.)

## Notas

- La web muestra el **titular, un extracto breve y el enlace al medio original**, que es lo que permiten normalmente los canales RSS. No copies artículos completos.
- Algunos medios cambian o cierran su RSS con el tiempo. Revisa de vez en cuando la columna «Fuentes» y sustituye las que aparezcan en rojo.
- GitHub pausa las tareas programadas de los repositorios sin actividad durante 60 días. Los guardados automáticos del robot suelen contar como actividad; si alguna vez se pausa, basta con pulsar **Enable workflow** en la pestaña Actions.
