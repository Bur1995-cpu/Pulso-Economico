// Pulso Económico — filtros, búsqueda, paginación y horas relativas.
(() => {
  const POR_PAGINA = 40;
  const estado = { tema: "", idioma: "", q: "", limite: POR_PAGINA };
  const notas = [...document.querySelectorAll("#lista .nota")];
  const portada = document.getElementById("portada");
  const contador = document.getElementById("contador");
  const vacio = document.getElementById("vacio");
  const mas = document.getElementById("mas");
  const buscar = document.getElementById("buscar");

  const normalizar = (t) => t.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

  function aplicar() {
    const filtrando = estado.tema || estado.idioma || estado.q;
    portada.hidden = !!filtrando;
    const palabras = normalizar(estado.q).split(/\s+/).filter(Boolean);
    let coinciden = 0;
    for (const n of notas) {
      const ok =
        (!estado.tema || n.dataset.temas.split(" ").includes(estado.tema)) &&
        (!estado.idioma || n.dataset.idioma === estado.idioma) &&
        palabras.every((p) => n.dataset.texto.includes(p)) &&
        (filtrando || !n.classList.contains("en-portada"));
      if (ok) coinciden++;
      n.hidden = !ok || coinciden > estado.limite;
    }
    vacio.hidden = coinciden > 0;
    mas.hidden = coinciden <= estado.limite;
    contador.textContent = `${coinciden} noticia${coinciden === 1 ? "" : "s"}`;
  }

  function activar(grupo, boton) {
    grupo.querySelectorAll("button").forEach((b) => b.classList.toggle("activo", b === boton));
  }

  document.querySelector(".chips").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    estado.tema = b.dataset.tema;
    estado.limite = POR_PAGINA;
    activar(e.currentTarget, b);
    aplicar();
  });
  document.querySelector(".idiomas").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    estado.idioma = b.dataset.idioma;
    estado.limite = POR_PAGINA;
    activar(e.currentTarget, b);
    aplicar();
  });
  let espera;
  buscar.addEventListener("input", () => {
    clearTimeout(espera);
    espera = setTimeout(() => { estado.q = buscar.value; estado.limite = POR_PAGINA; aplicar(); }, 150);
  });
  mas.addEventListener("click", () => { estado.limite += POR_PAGINA; aplicar(); });

  // Horas relativas: "hace 25 min", "hace 3 h", "ayer"
  const rtf = new Intl.RelativeTimeFormat("es", { numeric: "auto" });
  function relativas() {
    const ahora = Date.now();
    document.querySelectorAll("time[datetime]").forEach((t) => {
      const min = Math.round((new Date(t.dateTime) - ahora) / 60000);
      if (min > -1) t.textContent = "ahora";
      else if (min > -60) t.textContent = rtf.format(min, "minute");
      else if (min > -1440) t.textContent = rtf.format(Math.round(min / 60), "hour");
      else t.textContent = rtf.format(Math.round(min / 1440), "day");
      t.title = new Date(t.dateTime).toLocaleString("es");
    });
  }

  relativas();
  aplicar();
  setInterval(relativas, 60000);
  // Recarga la página cada 30 minutos para mostrar las noticias nuevas
  setTimeout(() => location.reload(), 30 * 60000);
})();
