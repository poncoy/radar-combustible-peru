// Radar de combustible – lógica de la página (sin frameworks).
// Lee data/precios.json (generado por src/publish.py). La ubicación se usa solo
// en el navegador: no se envía ni se guarda en ningún lado.

const LIMA = [-12.0464, -77.0428];
const KM_MAX_FUERA_DE_ZONA = 40;            // más lejos que esto del centro de Lima = fuera de cobertura
const MAX_LISTA = 20;
const COLOR = { verde: "#1a7f37", ambar: "#d4a017", rojo: "#cf222e", gris: "#9e9e9e", neutro: "#0969da" };

// Textos y valores iniciales por unidad de venta (los valores son referencias aproximadas, editables).
const UNIDADES = {
  "Galones": {
    cantidad: "¿Cuántos galones vas a cargar?",
    rendimiento: "¿Cuántos km recorre tu vehículo con 1 galón?",
    ayuda: "Referencia aproximada: auto compacto 40–50 km por galón; camioneta o SUV 25–35.",
    c: 10, r: 40, sing: "galón", plural: "galones",
  },
  "Metros Cúbicos": {
    cantidad: "¿Cuántos metros cúbicos (m³) de GNV vas a cargar?",
    rendimiento: "¿Cuántos km recorre tu vehículo con 1 m³ de GNV?",
    ayuda: "El GNV se vende por metro cúbico (m³). Un tanque de auto suele llevar 10–15 m³ y rinde unos 10–14 km por m³ (aprox.).",
    c: 12, r: 12, sing: "m³", plural: "m³",
  },
  "Kilogramos": {
    cantidad: "¿Cuántos kilos (kg) vas a cargar?",
    rendimiento: "¿Cuántos km recorre tu vehículo con 1 kg?",
    ayuda: "Este combustible se vende por kilogramo.",
    c: 10, r: 14, sing: "kg", plural: "kg",
  },
};

const $ = (id) => document.getElementById(id);
const estado = { datos: null, ubicacion: null, mapa: null, capa: null, capasUsuario: [],
                 marcas: {}, calculo: {}, zonaRadio: [], porDistrito: {} };

// ---------- Cálculos (funciones puras, fáciles de probar y explicar) ----------

/** Distancia en línea recta entre dos puntos (fórmula de haversine), en km. */
function haversineKm([lat1, lon1], [lat2, lon2]) {
  const rad = (g) => (g * Math.PI) / 180;
  const dLat = rad(lat2 - lat1), dLon = rad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(a));
}

/** ahorro_neto = (precio_mas_cercano - precio) * cantidad - (2 * km_extra / rendimiento) * precio */
function ahorroNeto(precioCercano, precio, cantidad, kmExtra, rendimiento) {
  return (precioCercano - precio) * cantidad - ((2 * kmExtra) / rendimiento) * precio;
}

/** Semáforo por tercios de precio entre los grifos con precio vigente de la zona. */
function colorPorTercio(precio, preciosOrdenados) {
  const n = preciosOrdenados.length;
  if (n < 3) return "verde";
  const t = Math.ceil(n / 3);
  if (precio <= preciosOrdenados[t - 1]) return "verde";
  if (precio >= preciosOrdenados[n - t]) return "rojo";
  return "ambar";
}

function diasDesde(fechaIso) {
  return Math.max(0, Math.floor((Date.now() - new Date(fechaIso + "T00:00:00-05:00")) / 86400000));
}

// ---------- Presentación ----------

const PALABRAS_MENORES = new Set(["de", "del", "la", "las", "los", "y", "el"]);
function nombrePropio(texto) {
  return texto.toLowerCase().split(" ")
    .map((p, i) => (i > 0 && PALABRAS_MENORES.has(p) ? p : p.charAt(0).toUpperCase() + p.slice(1)))
    .join(" ");
}

function textoAntiguedad(dias) {
  if (dias === 0) return "precio actualizado hoy";
  if (dias === 1) return "precio actualizado ayer";
  return `precio actualizado hace ${dias} días`;
}

const soles = (n) => `S/ ${Math.abs(n).toFixed(2)}`;

// ---------- Inicio ----------

async function iniciar() {
  estado.mapa = L.map("mapa").setView(LIMA, 12);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(estado.mapa);
  estado.capa = L.layerGroup().addTo(estado.mapa);

  const r = await fetch("data/precios.json", { cache: "no-cache" });
  estado.datos = await r.json();
  for (const g of estado.datos.grifos) (estado.porDistrito[g.distrito] ??= []).push(g);

  llenarCombustibles();
  llenarDistritos();
  pintarPie();
  ajustarUnidad();

  $("producto").addEventListener("change", () => { ajustarUnidad(); actualizar(); });
  $("radio").addEventListener("change", actualizar);
  for (const id of ["cantidad", "rendimiento"]) $(id).addEventListener("input", () => { resumirAuto(); actualizar(); });
  $("ubicarme").addEventListener("click", pedirUbicacion);
  $("distrito").addEventListener("change", elegirDistrito);
  estado.mapa.on("click", (e) => { $("distrito").value = ""; fijarUbicacion([e.latlng.lat, e.latlng.lng]); });
  actualizar();
}

function llenarCombustibles() {
  const sel = $("producto");
  const grupos = {};
  for (const p of estado.datos.productos) {
    if (!grupos[p.grupo]) sel.append((grupos[p.grupo] = Object.assign(document.createElement("optgroup"), { label: p.grupo })));
    grupos[p.grupo].append(new Option(p.nombre, p.codigo));
  }
  sel.value = estado.datos.productos.some((p) => p.codigo === "126") ? "126" : estado.datos.productos[0].codigo;
}

function llenarDistritos() {
  for (const d of estado.datos.distritos) $("distrito").add(new Option(nombrePropio(d.nombre), d.nombre));
}

function productoActual() {
  return estado.datos.productos.find((p) => p.codigo === $("producto").value);
}

function unidadActual() {
  return UNIDADES[productoActual().unidad] ?? UNIDADES["Galones"];
}

function ajustarUnidad() {
  const u = unidadActual();
  $("etq-cantidad").textContent = u.cantidad;
  $("etq-rendimiento").textContent = u.rendimiento;
  $("ayuda-auto").textContent = u.ayuda;
  $("cantidad").value = u.c;
  $("rendimiento").value = u.r;
  resumirAuto();
}

function resumirAuto() {
  const u = unidadActual();
  $("resumen-auto").textContent = `· ${$("cantidad").value} ${u.plural} · ${$("rendimiento").value} km por ${u.sing} (cambiar)`;
}

// ---------- Ubicación ----------

function avisar(texto) {
  $("aviso-ubicacion").textContent = texto;
  $("aviso-ubicacion").hidden = !texto;
}

function pedirUbicacion() {
  if (!window.isSecureContext || !navigator.geolocation) {
    return avisar("Este navegador no permite compartir la ubicación aquí. Elige tu distrito o toca el mapa.");
  }
  const boton = $("ubicarme");
  boton.disabled = true;
  boton.textContent = "Buscando tu ubicación…";
  avisar("");
  const terminar = () => { boton.disabled = false; boton.textContent = "📍 Usar mi ubicación actual"; };

  navigator.geolocation.getCurrentPosition(
    (pos) => {
      terminar();
      const punto = [pos.coords.latitude, pos.coords.longitude];
      if (haversineKm(punto, LIMA) > KM_MAX_FUERA_DE_ZONA) {
        return avisar("Parece que estás fuera de Lima y Callao, y por ahora solo cubrimos esa zona. Elige un distrito para explorar.");
      }
      $("distrito").value = "";
      fijarUbicacion(punto, 14);
    },
    (error) => {
      terminar();
      const motivos = {
        1: "No se dio permiso para usar tu ubicación. Puedes activarlo desde el candado 🔒 junto a la dirección de la página, o elegir tu distrito.",
        2: "Tu dispositivo no pudo determinar dónde estás (revisa que la localización esté activada). Mientras tanto, elige tu distrito.",
        3: "La ubicación tardó demasiado. Intenta de nuevo o elige tu distrito.",
      };
      avisar(motivos[error.code] ?? "No se pudo obtener tu ubicación. Elige tu distrito o toca el mapa.");
    },
    { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 }
  );
}

function elegirDistrito() {
  const d = estado.datos.distritos.find((x) => x.nombre === $("distrito").value);
  if (!d) return;
  avisar("");
  fijarUbicacion([d.lat, d.lon], 14);
}

function fijarUbicacion(punto, zoom) {
  estado.ubicacion = punto;
  if (zoom) estado.mapa.setView(punto, zoom);
  actualizar();
}

// ---------- Zona y colores ----------

/** Grifos con los que se compara un grifo: los del radio elegido (si hay ubicación y está
 *  dentro), o si no, los de su mismo distrito. */
function zonaDe(g) {
  const radio = Number($("radio").value);
  if (estado.ubicacion && haversineKm(estado.ubicacion, [g.lat, g.lon]) <= radio) return estado.zonaRadio;
  return estado.porDistrito[g.distrito] ?? [g];
}

/** Precios vigentes ordenados de un combustible dentro de una zona (con memoria simple). */
function preciosOrdenados(zona, cod) {
  zona.cache ??= {};
  if (!zona.cache[cod]) {
    const dias = estado.datos.meta.dias_precio_antiguo;
    zona.cache[cod] = zona
      .filter((x) => x.precios[cod] && diasDesde(x.precios[cod].fecha) <= dias)
      .map((x) => x.precios[cod].precio)
      .sort((a, b) => a - b);
  }
  return zona.cache[cod];
}

/** Color de un precio de un grifo, comparado con su zona. */
function colorDe(g, cod) {
  const p = g.precios[cod];
  if (!p) return null;
  if (diasDesde(p.fecha) > estado.datos.meta.dias_precio_antiguo) return "gris";
  return colorPorTercio(p.precio, preciosOrdenados(zonaDe(g), cod));
}

const ETIQUETA_COLOR = {
  verde: "Barato en tu zona", ambar: "Precio medio", rojo: "Caro en tu zona", gris: "Precio sin actualizar",
};

// ---------- Cálculo y resultados ----------

function actualizar() {
  const cod = $("producto").value;
  const radio = Number($("radio").value);
  const cantidad = Number($("cantidad").value) || 0;
  const rendimiento = Number($("rendimiento").value) || 1;
  const diasAntiguo = estado.datos.meta.dias_precio_antiguo;

  estado.capa.clearLayers();
  estado.capasUsuario.forEach((c) => c.remove());
  estado.capasUsuario = [];
  estado.marcas = {};
  estado.calculo = {};
  $("lista").innerHTML = "";

  // Zona del radio: todos los grifos cerca (para comparar cualquier combustible)
  estado.zonaRadio = estado.ubicacion
    ? estado.datos.grifos.filter((g) => haversineKm(estado.ubicacion, [g.lat, g.lon]) <= radio)
    : [];
  for (const zona of Object.values(estado.porDistrito)) zona.cache = {};

  const conProducto = estado.datos.grifos
    .filter((g) => g.precios[cod])
    .map((g) => {
      const dias = diasDesde(g.precios[cod].fecha);
      return { ...g, precio: g.precios[cod].precio, dias, antiguo: dias > diasAntiguo };
    });

  const hayUbicacion = Boolean(estado.ubicacion);
  $("explicacion").hidden = $("leyenda").hidden = !hayUbicacion;

  if (!hayUbicacion) {
    for (const g of conProducto) marcarPunto(g);
    $("estado").textContent =
      `${conProducto.length} grifos venden ${productoActual().nombre} en Lima y Callao. ` +
      "Indica dónde estás (paso 2) para ver cuáles te convienen.";
    return;
  }

  estado.capasUsuario.push(
    L.circle(estado.ubicacion, { radius: radio * 1000, color: COLOR.neutro, weight: 1, fillOpacity: 0.05 }).addTo(estado.mapa),
    L.circleMarker(estado.ubicacion, { radius: 8, color: "#fff", weight: 2, fillColor: COLOR.neutro, fillOpacity: 1 })
      .addTo(estado.mapa).bindTooltip("Estás aquí")
  );

  const cerca = conProducto
    .map((g) => ({ ...g, km: haversineKm(estado.ubicacion, [g.lat, g.lon]) }))
    .filter((g) => g.km <= radio);
  const lejos = conProducto.filter((g) => haversineKm(estado.ubicacion, [g.lat, g.lon]) > radio);
  for (const g of lejos) marcarPunto(g);

  if (cerca.length === 0) {
    $("estado").textContent = `No encontramos grifos con ${productoActual().nombre} a menos de ${radio} km. Prueba con una distancia mayor (paso 3).`;
    $("explicacion").hidden = $("leyenda").hidden = true;
    return;
  }

  // Referencia: el grifo más cercano con precio vigente (si no hay, el más cercano).
  const vigentes = cerca.filter((g) => !g.antiguo);
  const referencia = (vigentes.length ? vigentes : cerca).reduce((a, b) => (a.km <= b.km ? a : b));

  for (const g of cerca) {
    g.color = colorDe(g, cod);
    g.ahorro = ahorroNeto(referencia.precio, g.precio, cantidad, g.km - referencia.km, rendimiento);
    g.esReferencia = g.id === referencia.id;
    estado.calculo[g.id] = g;
  }
  // Primero los de precio vigente, ordenados por ahorro; los de precio antiguo al final.
  cerca.sort((a, b) => (a.antiguo - b.antiguo) || (b.ahorro - a.ahorro));

  for (const g of cerca) marcarPrecio(g);
  $("estado").innerHTML = "";
  $("estado").append(
    `Hay ${cerca.length} grifos a menos de ${radio} km. El más cercano es `,
    Object.assign(document.createElement("b"), { textContent: referencia.nombre }),
    ` (${soles(referencia.precio)}, a ${referencia.km.toFixed(1)} km).`
  );
  for (const g of cerca.slice(0, MAX_LISTA)) $("lista").append(tarjeta(g));
}

/** Texto y clase del ahorro neto de un grifo ya calculado. */
function textoAhorro(g) {
  if (g.esReferencia) return ["Es el más cercano", "neutro"];
  if (g.ahorro >= 0.005) return [`Ahorras ${soles(g.ahorro)}`, "positivo"];
  return [`Te cuesta ${soles(g.ahorro)} más`, "negativo"];
}

function tarjeta(g) {
  const u = unidadActual();
  const [ahorro, clase] = textoAhorro(g);
  const li = document.createElement("li");
  li.innerHTML = `
    <div class="fila">
      <span class="nombre"><span class="punto ${g.color}"></span><span class="txt-nombre"></span></span>
      <span class="precio">${soles(g.precio)} <small>por ${u.sing}</small></span>
    </div>
    <div class="detalle"><span class="txt-lugar"></span></div>
    <div class="detalle">A ${g.km.toFixed(1)} km · ${textoAntiguedad(g.dias)}${g.antiguo ? " (puede haber cambiado)" : ""}</div>
    <div class="fila" style="margin-top:6px">
      <span class="ahorro ${clase}">${ahorro}</span>
      <a class="llegar" target="_blank" rel="noopener"
         href="https://www.google.com/maps/dir/?api=1&destination=${g.lat},${g.lon}">Cómo llegar ↗</a>
    </div>`;
  li.querySelector(".txt-nombre").textContent = g.nombre;            // textContent: sin inyección de HTML
  li.querySelector(".txt-lugar").textContent = `${nombrePropio(g.distrito)} · ${g.direccion}`;
  li.addEventListener("click", (e) => {
    if (e.target.closest("a")) return;
    estado.mapa.setView([g.lat, g.lon], 16, { animate: false });   // sin animación: el globo
    estado.marcas[g.id]?.openPopup();                               // se acomoda dentro del mapa
    if (window.matchMedia("(max-width: 760px)").matches) $("mapa").scrollIntoView({ behavior: "smooth" });
  });
  return li;
}

// ---------- Mapa ----------

/** Grifo fuera de la zona (o sin ubicación): punto pequeño y neutro. */
function marcarPunto(g) {
  const m = L.circleMarker([g.lat, g.lon], { radius: 5, color: "#fff", weight: 1, fillColor: COLOR.neutro, fillOpacity: 0.8 });
  m.bindPopup(() => globo(g), { maxWidth: 300, maxHeight: 340, autoPanPadding: [10, 10] }).addTo(estado.capa);
  estado.marcas[g.id] = m;
}

/** Grifo dentro de la zona: etiqueta con su precio, del color del semáforo. */
function marcarPrecio(g) {
  const icono = L.divIcon({
    className: "",
    html: `<div class="pin ${g.color}">${g.precio.toFixed(2)}</div>`,
    iconSize: [48, 20], iconAnchor: [24, 10], popupAnchor: [0, -10],
  });
  const m = L.marker([g.lat, g.lon], { icon: icono, riseOnHover: true, title: g.nombre });
  m.bindPopup(() => globo(g), { maxWidth: 300, maxHeight: 340, autoPanPadding: [10, 10] }).addTo(estado.capa);
  estado.marcas[g.id] = m;
}

/** Detalle del grifo: el combustible elegido destacado y todo lo que vende, con colores. */
function globo(g) {
  const elegido = $("producto").value;
  const div = document.createElement("div");
  div.className = "globo";

  // Encabezado
  const titulo = document.createElement("div");
  titulo.className = "globo-titulo";
  titulo.textContent = g.nombre;
  const sub = document.createElement("div");
  sub.className = "globo-sub";
  const km = estado.ubicacion ? ` · a ${haversineKm(estado.ubicacion, [g.lat, g.lon]).toFixed(1)} km` : "";
  sub.textContent = nombrePropio(g.distrito) + km;
  div.append(titulo, sub);

  // Combustible elegido, destacado
  const prod = productoActual();
  const u = unidadActual();
  const p = g.precios[elegido];
  const destacado = document.createElement("div");
  if (p) {
    const color = colorDe(g, elegido);
    const calc = estado.calculo[g.id];
    const [ahorro, clase] = calc ? textoAhorro(calc) : ["", ""];
    destacado.className = `globo-destacado borde-${color}`;
    destacado.innerHTML = `
      <div class="fila"><span>${prod.nombre}</span><span class="chip ${color}">${ETIQUETA_COLOR[color]}</span></div>
      <div class="globo-precio">${soles(p.precio)} <small>por ${u.sing}</small></div>
      <div class="fila"><small>${textoAntiguedad(diasDesde(p.fecha))}</small>
        ${ahorro ? `<span class="ahorro ${clase}">${ahorro}</span>` : ""}</div>`;
  } else {
    destacado.className = "globo-destacado borde-gris";
    destacado.textContent = `Este grifo no vende ${prod.nombre}.`;
  }
  div.append(destacado);

  // Todo lo que vende
  const vende = estado.datos.productos.filter((x) => g.precios[x.codigo]);
  const noVende = estado.datos.productos.filter((x) => !g.precios[x.codigo]);
  const tabla = document.createElement("table");
  tabla.className = "globo-tabla";
  tabla.innerHTML = `<caption>Todo lo que vende este grifo</caption>` + vende.map((x) => {
    const c = colorDe(g, x.codigo);
    const un = (UNIDADES[x.unidad] ?? UNIDADES["Galones"]).sing;
    const marca = x.codigo === elegido ? ' class="elegido"' : "";
    return `<tr${marca}><td><span class="punto ${c}"></span>${x.nombre}</td>
            <td class="col-precio">${soles(g.precios[x.codigo].precio)}<small>/${un}</small></td></tr>`;
  }).join("");
  div.append(tabla);
  if (noVende.length) {
    const nv = document.createElement("div");
    nv.className = "globo-novende";
    nv.textContent = "No vende: " + noVende.map((x) => x.nombre).join(", ");
    div.append(nv);
  }

  // Dirección y cómo llegar
  const pie = document.createElement("div");
  pie.className = "globo-pie";
  const dir = document.createElement("small");
  dir.textContent = g.direccion;
  const a = Object.assign(document.createElement("a"), {
    className: "llegar", target: "_blank", rel: "noopener", textContent: "Cómo llegar ↗",
    href: `https://www.google.com/maps/dir/?api=1&destination=${g.lat},${g.lon}`,
  });
  pie.append(dir, a);
  div.append(pie);
  return div;
}

function pintarPie() {
  const m = estado.datos.meta;
  const f = (iso) => (iso ? new Date(iso).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short", timeZone: "America/Lima" }) : "—");
  const fuentes = m.fuentes.map((x) => `<a href="${x.url}" target="_blank" rel="noopener">${x.nombre}</a>`).join(" · ");
  $("pie").innerHTML =
    `Precios oficiales publicados por Osinergmin el <b>${f(m.archivo_fuente_modificado)}</b> · ` +
    `revisado por última vez el ${f(m.ultima_corrida)} · ` +
    `Distancias en línea recta: confirma el precio en el grifo. · Fuentes: ${fuentes} · ` +
    `<a href="https://github.com/poncoy/radar-combustible-peru" target="_blank" rel="noopener">Cómo está hecho</a>`;
}

iniciar().catch((e) => { $("pie").textContent = "No se pudieron cargar los datos: " + e.message; });
