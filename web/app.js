// Radar de combustible – lógica de la página (sin frameworks).
// Lee data/precios.json (generado por src/publish.py). La ubicación no se guarda; para
// medir las rutas por calles se consulta a OSRM (OpenStreetMap).

const LIMA = [-12.0464, -77.0428];
const KM_MAX_FUERA_DE_ZONA = 40;            // más lejos que esto del centro de Lima = fuera de cobertura
const MAX_LISTA = 20;
const COMBUSTIBLE_INICIAL = "49";   // GLP vehicular
// El GLP rinde menos por galón que la gasolina. Equivalencia energética OFICIAL del Minem
// (RD 382-2021-MINEM/DGH): 1 galón de gasolina = 1.2 galones de GLP. 30 km/galón ÷ 1.2 = 25 km/galón.
const RENDIMIENTO_PROPIO = { "49": { r: 25, nota: " Para GLP se sugiere 25 km por galón: según el Minem, 1 galón de gasolina equivale a 1.2 galones de GLP. En la práctica va de 22 a 27 según el motor." } };
const COLOR = { verde: "#1a7f37", ambar: "#d4a017", rojo: "#cf222e", gris: "#9e9e9e", neutro: "#0969da" };

// Textos y valores iniciales por unidad de venta (los valores son referencias aproximadas, editables).
const UNIDADES = {
  "Galones": {
    cantidad: "¿Cuántos galones vas a cargar?",
    rendimiento: "¿Cuántos km recorre tu vehículo con 1 galón?",
    ayuda: "Pon lo que rinde tu auto EN LIMA (no en carretera). Reportes de taxistas y calculadoras peruanas: sedán 1.2–1.6 L, 28–35 km por galón en tráfico de Lima. Para saber el tuyo: llena el tanque, pon el odómetro parcial en 0 y en la siguiente carga divide km ÷ galones.",
    c: 10, r: 30, ralenti: 0.26, sing: "galón", plural: "galones",
  },
  "Metros Cúbicos": {
    cantidad: "¿Cuántos metros cúbicos (m³) de GNV vas a cargar?",
    rendimiento: "¿Cuántos km recorre tu vehículo con 1 m³ de GNV?",
    ayuda: "El GNV se vende por metro cúbico (m³). Un tanque de auto suele llevar 10–15 m³ y rinde unos 9–12 km por m³ en ciudad (aprox.).",
    c: 12, r: 10, ralenti: 1.0, sing: "m³", plural: "m³",
  },
  "Kilogramos": {
    cantidad: "¿Cuántos kilos (kg) vas a cargar?",
    rendimiento: "¿Cuántos km recorre tu vehículo con 1 kg?",
    ayuda: "Este combustible se vende por kilogramo.",
    c: 10, r: 14, ralenti: 0.8, sing: "kg", plural: "kg",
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

/** Km por calles estimados = línea recta × factor de rodeo de su tramo (calibrado con
 *  rutas reales en analisis/factor_rodeo.py). Sin calibración, devuelve la línea recta. */
function kmPorCalles(kmRecta) {
  const tramos = estado.datos?.meta.factor_rodeo?.por_tramo;
  if (!tramos) return kmRecta;
  const t = tramos.find((x) => kmRecta < x.hasta_km) ?? tramos[tramos.length - 1];
  return kmRecta * t.factor;
}


/** Costo total de cargar en un grifo a `km` (por calles, solo ida) de ti. `minIda` son los
 *  minutos de ida CON tráfico de ahora (TomTom); null si no hay dato: entonces no se cobra tiempo. */
function costear(precio, km, minIda) {
  const { cantidad, rendimiento, valorHora, desgasteKm, extraAntiguedad } = estado.params;
  const kmIdaVuelta = 2 * km;
  const surtidor = precio * cantidad;
  // Consumo real = consumo declarado × (1 + extra por antigüedad) × (1 + extra por tráfico)
  // El rendimiento "en Lima" ya incluye el tráfico promedio (17.2 km/h). Si hoy vas más lento,
  // los minutos de más los pasas casi detenido: se suma el consumo en ralentí.
  const minIdaVuelta = 2 * (minIda ?? 0);
  const minPromedio = (kmIdaVuelta / KMH_PROMEDIO) * 60;
  const minAtascado = minIda == null ? 0 : Math.max(0, minIdaVuelta - minPromedio);
  const ralenti = unidadActual().ralenti * (minAtascado / 60);
  const factorConsumo = 1 + extraAntiguedad / 100;
  const galonesViaje = (kmIdaVuelta / rendimiento + ralenti) * factorConsumo;
  const combustibleViaje = galonesViaje * precio;
  const desgaste = kmIdaVuelta * desgasteKm;                    // mantenimiento, llantas, frenos
  const tiempo = (minIdaVuelta / 60) * valorHora;
  const total = surtidor + combustibleViaje + desgaste + tiempo;
  return { surtidor, kmIdaVuelta, minAtascado, factorConsumo, galonesViaje, combustibleViaje, desgaste,
           minIdaVuelta, tiempo, total, precioFinal: total / cantidad };
}

const KMH_PROMEDIO = 17.2;           // TomTom 2025; el rendimiento «en Lima» ya incluye este tráfico

// ---------- Tráfico en vivo (TomTom) ----------

const VIGENCIA_TRAFICO_MS = 5 * 60 * 1000;
const CANDIDATOS_VIVOS = 6;          // cuántos grifos se consultan en la primera pasada
const vivos = new Map();             // "origen>id" → {t, km, min, coords} o {t, fallo: true}
const pidiendoVivo = new Map();

/** La clave está en clave.js (no se versiona). Sin clave no hay minutos: solo kilómetros. */
const claveTomTom = () => window.TOMTOM_KEY || "";

function vivoDe(g) {
  const v = vivos.get(claveRuta(g));
  return v && Date.now() - v.t < VIGENCIA_TRAFICO_MS && !v.fallo ? v : null;
}

const sinConsultar = (g) => {
  const v = vivos.get(claveRuta(g));
  return !v || Date.now() - v.t >= VIGENCIA_TRAFICO_MS;
};

/** Km, minutos con el tráfico de ahora y trazo de la ruta hasta un grifo. */
function pedirVivo(g) {
  if (!claveTomTom() || !sinConsultar(g)) return Promise.resolve(vivoDe(g));
  const clave = claveRuta(g);
  if (!pidiendoVivo.has(clave)) {
    const [la0, lo0] = estado.ubicacion;
    const url = `https://api.tomtom.com/routing/1/calculateRoute/${la0},${lo0}:${g.lat},${g.lon}/json` +
                `?traffic=true&travelMode=car&key=${encodeURIComponent(claveTomTom())}`;
    pidiendoVivo.set(clave, fetch(url, { signal: AbortSignal.timeout(8000) })
      .then((r) => { if (!r.ok) throw new Error(`TomTom ${r.status}`); return r.json(); })
      .then((j) => {
        const ruta = j.routes[0];
        vivos.set(clave, {
          t: Date.now(), km: ruta.summary.lengthInMeters / 1000, min: ruta.summary.travelTimeInSeconds / 60,
          coords: ruta.legs.flatMap((l) => l.points.map((p) => [p.longitude, p.latitude])),
        });
      })
      .catch(() => vivos.set(clave, { t: Date.now(), fallo: true }))
      .finally(() => pidiendoVivo.delete(clave)));
  }
  return pidiendoVivo.get(clave).then(() => vivoDe(g));
}

async function medirVivos(grifos) {
  const turno = estado.turnoRutas;
  for (const g of grifos) await pedirVivo(g);       // de uno en uno: respeta el límite del plan gratis
  if (turno === estado.turnoRutas) actualizar();
}

const mediana = (xs) => { const o = [...xs].sort((a, b) => a - b); return o[Math.floor(o.length / 2)]; };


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

/** "10 dic 2026" a partir de "2026-12-10". */
function fechaCorta(fechaIso) {
  return new Date(fechaIso + "T12:00:00-05:00")
    .toLocaleDateString("es-PE", { day: "numeric", month: "short", year: "numeric" }).replace(".", "");
}

const SEMAFORO = { verde: "🟢", ambar: "🟡", rojo: "🔴", gris: "⚪" };

const soles = (n) => `S/ ${Math.abs(n).toFixed(2)}`;

// ---------- Inicio ----------

async function iniciar() {
  estado.mapa = L.map("mapa").setView(LIMA, 12);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(estado.mapa);
  estado.capa = L.layerGroup().addTo(estado.mapa);
  estado.rutas = L.layerGroup().addTo(estado.mapa);
  estado.rutaElegida = L.layerGroup().addTo(estado.mapa);
  agregarBotonAmpliar();
  estado.cajaRutas = L.control({ position: "bottomleft" });
  estado.cajaRutas.onAdd = () => {
    const caja = L.DomUtil.create("div", "caja-rutas");
    caja.hidden = true;
    L.DomEvent.disableClickPropagation(caja);
    return caja;
  };
  estado.cajaRutas.addTo(estado.mapa);

  const r = await fetch("data/precios.json", { cache: "no-cache" });
  estado.datos = await r.json();
  unirDuplicados(estado.datos);
  for (const g of estado.datos.grifos) (estado.porDistrito[g.distrito] ??= []).push(g);

  // En celular el pie de página va al final del panel, para que no le quite altura al mapa.
  const pantallaChica = window.matchMedia("(max-width: 760px), (max-height: 500px)");
  const ubicarPie = () => (pantallaChica.matches ? $("panel") : document.body).append($("pie"));
  pantallaChica.addEventListener("change", ubicarPie);
  ubicarPie();

  llenarCombustibles();
  llenarDistritos();
  pintarPie();
  ajustarUnidad();

  // Al cambiar combustible o distancia, el mapa se acomoda para mostrar el nuevo Top 3.
  $("producto").addEventListener("change", () => { ajustarUnidad(); estado.encuadrar = true; actualizar(); });
  $("radio").addEventListener("change", () => { estado.encuadrar = true; actualizar(); });
  for (const id of ["cantidad", "rendimiento", "valor-hora", "desgaste", "antiguedad"]) $(id).addEventListener("input", () => { resumirAuto(); actualizar(); });
  $("ubicarme").addEventListener("click", pedirUbicacion);
  $("distrito").addEventListener("change", elegirDistrito);
  for (const b of document.querySelectorAll("#filtros button")) {
    b.addEventListener("click", () => {
      estado.filtro = b.dataset.f;
      estado.encuadrar = true;
      $("todos").open = true;
      actualizar();
      $("todos").scrollIntoView({ block: "nearest" });
    });
  }
  estado.mapa.createPane("origen").style.zIndex = 660;   // tu pin va encima de las etiquetas de ruta
  // Tocar el mapa mueve tu punto de salida, salvo que ese toque sea para cerrar un globo.
  let cerrabaGlobo = false;
  estado.mapa.on("preclick", () => { cerrabaGlobo = Boolean(estado.mapa._popup?.isOpen()); });
  estado.mapa.on("click", (e) => {
    if (cerrabaGlobo) return;
    $("distrito").value = "";
    fijarUbicacion([e.latlng.lat, e.latlng.lng], undefined, { tipo: "mapa" });
  });
  actualizar();
  pedirUbicacion();                 // al abrir, intenta ubicarte solo; si no hay permiso, se elige el distrito
}

// «Gasolina» y «gasohol» del mismo tipo son lo mismo para quien carga, y muchos grifos dejan uno de
// los dos códigos sin actualizar: se muestra uno solo, con el precio de fecha más reciente.
const UNIDOS = { "126": ["124", "Gasolina regular"], "127": ["125", "Gasolina premium"] };

function unirDuplicados(datos) {
  for (const [codigo, [otro, nombre]] of Object.entries(UNIDOS)) {
    for (const g of datos.grifos) {
      const gasolina = g.precios[otro], gasohol = g.precios[codigo];
      if (!gasolina) continue;
      if (!gasohol || gasolina.fecha > gasohol.fecha) g.precios[codigo] = gasolina;
      delete g.precios[otro];
    }
    datos.productos = datos.productos.filter((p) => p.codigo !== otro);
    const unido = datos.productos.find((p) => p.codigo === codigo);
    if (unido) Object.assign(unido, { nombre, grifos: datos.grifos.filter((g) => g.precios[codigo]).length });
  }
}

function llenarCombustibles() {
  const sel = $("producto");
  const grupos = {};
  // Orden pedido: gasolina, gasohol, GLP, GNV y al final el diésel (B5 y 2). Los códigos no listados van al final.
  const ORDEN = ["126", "127", "49", "131", "40", "69"];
  const rango = (c) => (ORDEN.includes(c) ? ORDEN.indexOf(c) : ORDEN.length);
  const ordenados = [...estado.datos.productos].sort((a, b) => rango(a.codigo) - rango(b.codigo));
  for (const p of ordenados) {
    if (!grupos[p.grupo]) sel.append((grupos[p.grupo] = Object.assign(document.createElement("optgroup"), { label: p.grupo })));
    grupos[p.grupo].append(new Option(p.nombre, p.codigo));
  }
  // GLP vehicular por defecto (código 49); si no existe en los datos, el primero de la lista.
  sel.value = estado.datos.productos.some((p) => p.codigo === COMBUSTIBLE_INICIAL) ? COMBUSTIBLE_INICIAL : estado.datos.productos[0].codigo;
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
  const propio = RENDIMIENTO_PROPIO[$("producto").value];
  $("ayuda-auto").textContent = u.ayuda + (propio?.nota ?? "");
  $("cantidad").value = u.c;
  $("rendimiento").value = propio?.r ?? u.r;
  resumirAuto();
}

function resumirAuto() {
  const u = unidadActual();
  const ant = $("antiguedad").selectedOptions[0].dataset.corto;
  $("resumen-auto").textContent =
    `· ${$("cantidad").value} ${u.plural} · ${$("rendimiento").value} km por ${u.sing} · auto ${ant} (cambiar)`;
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
  const turno = (estado.turnoUbicacion = (estado.turnoUbicacion ?? 0) + 1);
  boton.disabled = true;
  boton.textContent = "Buscando tu ubicación…";
  avisar("");
  const terminar = () => { boton.disabled = false; boton.textContent = "📍 Mi ubicación"; };

  navigator.geolocation.getCurrentPosition(
    (pos) => {
      terminar();
      if (turno !== estado.turnoUbicacion) return;        // ya elegiste otro punto mientras tanto
      const punto = [pos.coords.latitude, pos.coords.longitude];
      if (haversineKm(punto, LIMA) > KM_MAX_FUERA_DE_ZONA) {
        return avisar("Parece que estás fuera de Lima y Callao, y por ahora solo cubrimos esa zona. Elige un distrito para explorar.");
      }
      $("distrito").value = "";
      fijarUbicacion(punto, 14, { tipo: "equipo", precision: pos.coords.accuracy });
    },
    (error) => {
      terminar();
      const motivos = {
        1: "No se dio permiso para usar tu ubicación. En iPhone: toca ᴀA o ≡ junto a la dirección → Ajustes del sitio web → Ubicación → Permitir. En Android: candado 🔒 → Permisos → Ubicación. O elige tu distrito.",
        2: "Tu dispositivo no pudo determinar dónde estás (revisa que la localización esté activada). Mientras tanto, elige tu distrito.",
        3: "La ubicación tardó demasiado. Intenta de nuevo o elige tu distrito.",
      };
      avisar(motivos[error.code] ?? "No se pudo obtener tu ubicación. Elige tu distrito o toca el mapa.");
    },
    { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 }
  );
}

function elegirDistrito() {
  const d = estado.datos.distritos.find((x) => x.nombre === $("distrito").value);
  if (!d) return;
  avisar("");
  fijarUbicacion([d.lat, d.lon], 14, { tipo: "distrito", nombre: nombrePropio(d.nombre) });
}

function fijarUbicacion(punto, zoom, origen) {
  estado.turnoUbicacion = (estado.turnoUbicacion ?? 0) + 1;
  estado.ubicacion = punto;
  estado.origen = origen;
  for (const [clave, m] of medidas) if (!m) medidas.delete(clave);   // reintentar las que fallaron
  if (zoom) estado.mapa.setView(punto, zoom, { animate: false });   // sin animar: Safari ignora el encuadre si llega a mitad de otra animación
  estado.encuadrar = true;          // al cambiar de lugar, el mapa muestra tu punto y el Top 3
  actualizar();
}

const PRECISION_BUENA_M = 150;

/** Dice desde dónde se calcula: si el punto está mal, todos los tiempos salen mal. */
function pintarOrigen() {
  const caja = $("origen"), o = estado.origen;
  caja.hidden = !o;
  if (!o) return;
  const margen = (m) => (m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`);
  const dudoso = o.tipo === "distrito" || (o.tipo === "equipo" && o.precision > PRECISION_BUENA_M);
  caja.classList.toggle("dudoso", dudoso);
  caja.textContent = {
    equipo: dudoso
      ? `⚠️ Tu equipo solo sabe dónde estás con un margen de ${margen(o.precision)}. Arrastra el pin azul a tu sitio exacto.`
      : `📍 Calculado desde donde está el pin azul (margen ${margen(o.precision)}). Si no es tu sitio, arrástralo.`,
    distrito: `⚠️ Calculado desde el centro de ${o.nombre}, no desde tu sitio. Arrastra el pin azul adonde estás.`,
    mapa: "📍 Calculado desde el punto que marcaste en el mapa. Si no es tu sitio, arrastra el pin azul.",
  }[o.tipo];
}

/** Pin grande de salida; se puede arrastrar para corregirlo. */
function pinOrigen() {
  const pin = L.marker(estado.ubicacion, {
    pane: "origen", draggable: true, autoPan: true, title: "Arrástrame a tu sitio exacto",
    icon: L.divIcon({ className: "", html: '<div class="pin-origen">📍 Estás aquí</div>', iconSize: [110, 34], iconAnchor: [55, 42] }),
  });
  pin.on("dragend", () => {
    const { lat, lng } = pin.getLatLng();
    $("distrito").value = "";
    fijarUbicacion([lat, lng], undefined, { tipo: "mapa" });
  });
  return pin;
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

const MEDALLAS = ["🥇", "🥈", "🥉"];
// Veredicto en palabras y con la mano: se entiende sin leer números ni distinguir colores.
const VEREDICTO = { verde: "👍 Conviene", ambar: "✋ Más o menos", rojo: "👎 No conviene" };
const veredicto = (g) => (g.medalla === MEDALLAS[0] && g.color === "verde" ? "👍 Anda acá" : VEREDICTO[g.color] ?? "");
const NOMBRE_GRUPO = { verde: "🟢 baratos", ambar: "🟡 de precio medio", rojo: "🔴 caros", gris: "⚪ de precio antiguo" };

const ETIQUETA_CORTA = { verde: "Barato en tu zona", ambar: "Precio medio en tu zona", rojo: "Caro en tu zona" };

const ETIQUETA_COLOR = {
  verde: "Barato en tu zona", ambar: "Precio medio", rojo: "Caro en tu zona", gris: "Precio antiguo",
};

// ---------- Cálculo y resultados ----------

function actualizar() {
  const cod = $("producto").value;
  const radio = Number($("radio").value);
  const cantidad = Number($("cantidad").value) || 0;
  const rendimiento = Number($("rendimiento").value) || 1;
  const valorHora = Math.max(0, Number($("valor-hora").value) || 0);
  const desgasteKm = Math.max(0, Number($("desgaste").value) || 0);
  const extraAntiguedad = Number($("antiguedad").value);       // % de consumo extra
  const diasAntiguo = estado.datos.meta.dias_precio_antiguo;

  estado.capa.clearLayers();
  estado.rutas.clearLayers();
  estado.rutaElegida.clearLayers();
  estado.puntosEtiqueta = [];
  vaciarCajaRutas();
  estado.turnoRutas = (estado.turnoRutas ?? 0) + 1;     // invalida rutas que aún estén cargando
  estado.capasUsuario.forEach((c) => c.remove());
  estado.capasUsuario = [];
  estado.marcas = {};
  estado.calculo = {};
  $("lista").innerHTML = "";
  $("podio-lista").innerHTML = "";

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
  pintarOrigen();
  $("explicacion").hidden = $("leyenda").hidden = $("filtros").hidden = !hayUbicacion;
  $("hero").hidden = $("podio").hidden = $("todos").hidden = $("como").hidden = !hayUbicacion;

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
      .addTo(estado.mapa),
    pinOrigen().addTo(estado.mapa)
  );

  // El radio se mide en línea recta (el círculo del mapa); el ahorro, con km por calles.
  const cerca = conProducto
    .map((g) => {
      const recta = haversineKm(estado.ubicacion, [g.lat, g.lon]);
      return { ...g, recta, km: kmPorCalles(recta) };
    })
    .filter((g) => g.recta <= radio);
  const lejos = conProducto.filter((g) => haversineKm(estado.ubicacion, [g.lat, g.lon]) > radio);
  for (const g of lejos) marcarPunto(g);

  if (cerca.length === 0) {
    $("estado").textContent = `No encontramos grifos con ${productoActual().nombre} a menos de ${radio} km. Prueba con una distancia mayor (paso 3).`;
    $("explicacion").hidden = $("leyenda").hidden = $("filtros").hidden = true;
    $("hero").hidden = $("podio").hidden = $("todos").hidden = $("como").hidden = true;
    return;
  }

  // Antes de recomendar, medir la ruta real a cada grifo del radio.
  const sinMedir = cerca.filter((g) => !medidas.has(claveRuta(g)));
  if (sinMedir.length) {
    $("estado").textContent = "Midiendo las rutas por calles…";
    $("explicacion").hidden = $("leyenda").hidden = $("filtros").hidden = true;
    $("hero").hidden = $("podio").hidden = $("todos").hidden = $("como").hidden = true;
    medirRutas(sinMedir);
    return;
  }
  for (const g of cerca) {
    const m = medidas.get(claveRuta(g));
    if (m) { g.km = m.km; g.minLibre = m.min; }
  }

  // Referencia: el grifo más cercano con precio vigente (si no hay, el más cercano).
  const vigentes = cerca.filter((g) => !g.antiguo);
  const referencia = (vigentes.length ? vigentes : cerca).reduce((a, b) => (a.km <= b.km ? a : b));

  // PRECIO FINAL (como un buscador de vuelos con impuestos incluidos):
  // surtidor + combustible para ir y volver + tu tiempo de ida y vuelta, por galón/m³.
  estado.params = { cantidad, rendimiento, valorHora, desgasteKm, extraAntiguedad };
  // Tráfico en vivo: primero los candidatos más baratos y el más cercano.
  if (claveTomTom()) {
    for (const g of cerca) g.sinTiempo = costear(g.precio, g.km, null).precioFinal;
    const candidatos = [...vigentes].sort((a, b) => a.sinTiempo - b.sinTiempo).slice(0, CANDIDATOS_VIVOS);
    const pendientes = [...new Set([referencia, ...candidatos])].filter(sinConsultar);
    if (pendientes.length) return esperarTrafico(pendientes);
  }
  for (const g of cerca) {
    const v = vivoDe(g);
    g.minVivo = v ? v.min : null;
    if (v) g.km = v.km;
  }
  // A los grifos no consultados se les supone la misma demora que a los medidos. Solo sirve para
  // ordenarlos parejo: ese número nunca se muestra como tiempo de viaje.
  const demoras = cerca.filter((g) => g.minVivo != null && g.minLibre > 0.5).map((g) => g.minVivo / g.minLibre);
  const demora = demoras.length ? mediana(demoras) : null;
  for (const g of cerca) {
    const min = g.minVivo ?? (demora != null && g.minLibre != null ? demora * g.minLibre : null);
    Object.assign(g, costear(g.precio, g.km, min));
    g.minUsado = min;
  }
  for (const g of cerca) {
    g.ahorro = referencia.total - g.total;
    g.esReferencia = g.id === referencia.id;
    g.referencia = referencia;
    estado.calculo[g.id] = g;
  }
  // Colores por tercios del PRECIO FINAL (el mismo criterio del ranking).
  const finales = cerca.filter((g) => !g.antiguo).map((g) => g.precioFinal).sort((a, b) => a - b);
  for (const g of cerca) g.color = g.antiguo ? "gris" : colorPorTercio(g.precioFinal, finales);
  // Primero los de precio vigente, del precio final más bajo al más alto; los antiguos al final.
  cerca.sort((a, b) => (a.antiguo - b.antiguo) || (a.precioFinal - b.precioFinal));

  // Top 3: los que más te convienen (ahorro neto, ya descontando el desvío), con precio vigente.
  cerca.filter((g) => !g.antiguo).slice(0, 3).forEach((g, i) => { g.medalla = MEDALLAS[i]; });
  // Si entró al Top 3 un grifo sin consultar, se consulta y se vuelve a ordenar.
  const porMedir = claveTomTom() ? cerca.filter((g) => g.medalla && sinConsultar(g)) : [];
  if (porMedir.length) return esperarTrafico(porMedir);
  // Puesto de cada grifo (1 = el que más conviene) y puesto dentro de su color.
  const porColor = {};
  cerca.forEach((g, i) => {
    g.puesto = i + 1;
    g.puestoColor = porColor[g.color] = (porColor[g.color] ?? 0) + 1;
  });
  for (const g of cerca) g.totalColor = porColor[g.color];
  estado.totalCerca = cerca.length;

  // Filtro por color
  const filtro = estado.filtro ?? "todos";
  for (const b of document.querySelectorAll("#filtros button")) {
    const f = b.dataset.f;
    b.classList.toggle("activo", f === filtro);
    b.dataset.n = f === "todos" ? cerca.length : (porColor[f] ?? 0);
  }
  for (const b of document.querySelectorAll(".filtros-mapa button")) b.classList.toggle("activo", b.dataset.f === filtro);
  const visibles = filtro === "todos" ? cerca : cerca.filter((g) => g.color === filtro);
  marcarGrupos(visibles);
  if (estado.encuadrar) {
    const puntos = [estado.ubicacion, ...visibles.slice(0, 3).map((g) => [g.lat, g.lon])];
    const chico = window.matchMedia("(max-width: 760px), (max-height: 500px)").matches;   // en celular: más aire y menos zoom para que quepan las etiquetas
    estado.mapa.invalidateSize();   // el alto del mapa cambia con la barra de Safari
    estado.mapa.fitBounds(puntos, {                  // abajo queda sitio para el cuadro de tiempos
      paddingTopLeft: chico ? [60, 60] : [50, 60], paddingBottomRight: chico ? [60, 110] : [50, 50],
      maxZoom: chico ? 15 : 16, animate: false,
    });
    estado.encuadrar = false;
  }
  dibujarRutas(visibles.slice(0, 3));
  const estimados = cerca.filter((g) => g.minLibre === undefined && g.minVivo == null).length;
  $("estado").textContent = `${cerca.length} grifos a menos de ${radio} km, con ${productoActual().nombre}.` +
    (estimados ? ` ⚠️ En ${estimados} no pude medir la ruta: la distancia es aproximada.` : "") +
    (demora == null ? " Sin tráfico en vivo ahora: no muestro minutos ni cobro tu tiempo. Míralo en Google Maps." : "");
  pintarHero(visibles[0], filtro);
  $("hero").hidden = !visibles.length;
  $("podio").hidden = visibles.length < 2;
  $("podio-lista").innerHTML = "";
  for (const g of visibles.slice(0, 3)) $("podio-lista").append(filaPodio(g));
  const mostrados = Math.min(visibles.length, MAX_LISTA);
  $("todos-resumen").textContent = mostrados === visibles.length ? `Ver los ${mostrados} grifos` : `Ver los ${mostrados} más convenientes de ${visibles.length}`;
  $("filtro-estado").textContent = filtro === "todos"
    ? `Mostrando los ${mostrados} más convenientes de ${cerca.length}, de mejor a peor: primero los 🟢, luego los 🟡 y al final los 🔴.`
    : `Mostrando solo los ${NOMBRE_GRUPO[filtro]}: ${mostrados} de ${visibles.length}${visibles.length > mostrados ? " (los más convenientes)" : ""}. Los demás colores están ocultos en la lista y el mapa.`;
  if (!visibles.length) $("lista").innerHTML = `<li>No hay grifos ${NOMBRE_GRUPO[filtro]} a menos de ${radio} km.</li>`;
  for (const g of visibles.slice(0, MAX_LISTA)) $("lista").append(tarjeta(g));
}

function esperarTrafico(grifos) {
  $("estado").textContent = "Consultando el tráfico de ahora…";
  $("explicacion").hidden = $("leyenda").hidden = $("filtros").hidden = true;
  $("hero").hidden = $("podio").hidden = $("todos").hidden = $("como").hidden = true;
  medirVivos(grifos);
}

/** Texto y clase del ahorro neto de un grifo ya calculado. */
function textoAhorro(g) {
  if (g.esReferencia) return ["Es el más cercano", "neutro"];
  if (g.ahorro >= 0.005) return [`Ahorras ${soles(g.ahorro)}`, "positivo"];
  return [`Te cuesta ${soles(g.ahorro)} más`, "negativo"];
}

/** Tarjeta grande con el grifo que más te conviene: lo esencial en una mirada. */
function pintarHero(g, filtro) {
  const hero = $("hero");
  hero.innerHTML = "";
  if (!g) return;
  const u = unidadActual();
  const [ahorro, clase] = textoAhorro(g);
  hero.innerHTML = `
    <div class="hero-etq"></div>
    <div class="hero-nombre"></div>
    <div class="hero-tiempo">🚗 <b></b> <span></span></div>
    <div class="hero-precio"><b>${soles(g.precioFinal)}</b> <small>precio final por ${u.sing}</small></div>
    <div class="ahorro ${clase}"></div>
    <div class="detalle hero-det"></div>
    <div class="fila hero-acc">
      <a class="llegar" target="_blank" rel="noopener"
         href="https://www.google.com/maps/dir/?api=1&travelmode=driving&destination=${g.lat},${g.lon}">Abrir Google Maps ↗</a>
      <button type="button" class="btn-simular btn-ruta">🗺️ Ver ruta aquí</button>
    </div>`;
  hero.querySelector(".hero-etq").textContent = filtro === "todos" ? (g.color === "verde" ? "👍 Anda acá, este te conviene" : "Tu mejor opción por aquí") : `Mejor entre los ${NOMBRE_GRUPO[filtro]}`;
  hero.querySelector(".hero-nombre").textContent = g.nombre;
  hero.querySelector(".ahorro").textContent = clase === "positivo" ? `${ahorro} frente al más cercano` : ahorro;
  const conTiempo = g.minVivo != null;
  hero.querySelector(".hero-tiempo b").textContent = conTiempo ? `${Math.round(g.minVivo)} min` : `${g.km.toFixed(1)} km`;
  hero.querySelector(".hero-tiempo span").textContent = conTiempo
    ? `en auto con el tráfico de ahora, solo ida · ${g.km.toFixed(1)} km`
    : "en auto, solo ida · el tiempo, míralo en Google Maps";
  hero.querySelector(".hero-det").textContent = `${soles(g.precio)} en el surtidor · ${nombrePropio(g.distrito)}`;
  conectarRuta(hero.querySelector(".btn-ruta"), g, "🗺️ Ver ruta aquí");
}

/** Fila corta del podio: puesto, nombre, distancia/tiempo y precio final. */
function filaPodio(g) {
  const li = document.createElement("li");
  li.innerHTML = `<span class="medalla">${g.medalla ?? g.puesto}</span>
    <span class="podio-txt"><b class="podio-nombre"></b><small class="podio-det"></small></span>
    <span class="podio-precio"><b>${soles(g.precioFinal)}</b><small>final</small></span>`;
  li.querySelector(".podio-nombre").textContent = g.nombre;
  li.querySelector(".podio-det").textContent = `🚗 ${g.minVivo != null ? `${Math.round(g.minVivo)} min en auto · ` : ""}${g.km.toFixed(1)} km`;
  li.addEventListener("click", () => {
    estado.mapa.setView([g.lat, g.lon], 16, { animate: false });
    estado.marcas[g.id]?.openPopup();
    if (window.matchMedia("(max-width: 760px) and (min-height: 501px)").matches) $("mapa").scrollIntoView({ behavior: "smooth" });
  });
  return li;
}

/** Botón «Ver ruta y costo»: dibuja la ruta de ese grifo en el mapa. */
function conectarRuta(boton, g, textoInicial) {
  boton.addEventListener("click", async (e) => {
    e.stopPropagation();
    const b = e.currentTarget;
    b.disabled = true; b.textContent = "Calculando ruta…";
    try { await verRuta(g); b.textContent = "✅ Ruta en el mapa"; }
    catch { b.textContent = "No se pudo calcular ahora; intenta de nuevo"; }
    b.disabled = false;
    if (window.matchMedia("(max-width: 760px) and (min-height: 501px)").matches) $("mapa").scrollIntoView({ behavior: "smooth" });
  });
}

function tarjeta(g) {
  const u = unidadActual();
  const [ahorro, clase] = textoAhorro(g);
  const li = document.createElement("li");
  li.innerHTML = `
    <div class="fila">
      <span class="nombre">${g.medalla ? `<span class="medalla">${g.medalla}</span>` : `<span class="num-lista ${g.color}">${g.puesto}</span>`}<span class="txt-nombre"></span></span>
      <span class="precio">${soles(g.precioFinal)} <small>final por ${u.sing}</small></span>
    </div>
    <div class="detalle desglose">${soles(g.precio)} en el surtidor + ${soles(g.precioFinal - g.precio)} por llegar (ida y vuelta)</div>
    <div class="detalle"><span class="txt-lugar"></span></div>
    <div class="detalle puesto">Puesto ${g.puesto} de ${estado.totalCerca} · ${g.puestoColor}.º de ${g.totalColor} ${NOMBRE_GRUPO[g.color]}</div>
    <div class="detalle">≈ ${g.km.toFixed(1)} km por calles · ${textoAntiguedad(g.dias)}${g.antiguo ? " (puede haber cambiado)" : ""}</div>
    <div class="fila" style="margin-top:6px">
      <span class="ahorro ${clase}">${ahorro}</span>
      <a class="llegar" target="_blank" rel="noopener"
         href="https://www.google.com/maps/dir/?api=1&travelmode=driving&destination=${g.lat},${g.lon}">Abrir Google Maps ↗</a>
    </div>
    <div style="margin-top:6px">
      <button type="button" class="btn-simular btn-ruta">🗺️ Ver ruta aquí</button>
    </div>`;
  li.querySelector(".txt-nombre").textContent = g.nombre;            // textContent: sin inyección de HTML
  li.querySelector(".txt-lugar").textContent = `${nombrePropio(g.distrito)} · ${g.direccion}`;
  li.querySelector(".btn-ruta").addEventListener("click", async (e) => {
    e.stopPropagation();
    const b = e.currentTarget;
    b.disabled = true; b.textContent = "Calculando ruta…";
    try { await verRuta(g); b.textContent = "✅ Ruta en el mapa"; }
    catch { b.textContent = "No se pudo calcular ahora; intenta de nuevo"; }
    b.disabled = false;
    if (window.matchMedia("(max-width: 760px) and (min-height: 501px)").matches) $("mapa").scrollIntoView({ behavior: "smooth" });
  });
  li.addEventListener("click", (e) => {
    if (e.target.closest("a, button")) return;
    estado.mapa.setView([g.lat, g.lon], 16, { animate: false });   // sin animación: el globo
    estado.marcas[g.id]?.openPopup();                               // se acomoda dentro del mapa
    if (window.matchMedia("(max-width: 760px) and (min-height: 501px)").matches) $("mapa").scrollIntoView({ behavior: "smooth" });
  });
  return li;
}

/** Desglose tipo "buscador de vuelos": surtidor + traslado = total y precio final. */
function bloqueViaje(g) {
  const u = unidadActual();
  const { cantidad } = estado.params;
  const r = g.referencia;
  let html =
    `📍 <b>Desde tu ubicación:</b> ≈ ${g.km.toFixed(1)} km por calles<br>` +
    (g.minVivo != null
      ? `🚗 Tráfico de ahora: solo ida <b>${Math.round(g.minVivo)} min</b> · ida y vuelta <b>${Math.round(g.minIdaVuelta)} min</b>`
      : "🚗 Tiempo de viaje: míralo en Google Maps") +
    `<table class="cuenta-tabla">
       <tr><td>⛽ ${cantidad} ${u.plural} × ${soles(g.precio)}</td><td>${soles(g.surtidor)}</td></tr>
       <tr><td>➕ Combustible para ir y volver: ${g.kmIdaVuelta.toFixed(1)} km${g.minAtascado >= 1 ? ` + ${Math.round(g.minAtascado)} min atascado` : ""}
           = ${g.galonesViaje.toFixed(2)} ${u.plural}${g.factorConsumo > 1 ? ` (incluye +${Math.round((g.factorConsumo - 1) * 100)}% por antigüedad)` : ""}</td><td>${soles(g.combustibleViaje)}</td></tr>
       <tr><td>➕ Mantenimiento y llantas (${soles(estado.params.desgasteKm)} por km)</td><td>${soles(g.desgaste)}</td></tr>
       ${g.minUsado != null ? `<tr><td>➕ Tu tiempo${g.minVivo != null ? ` (${Math.round(g.minIdaVuelta)} min)` : " (según la demora de la zona)"} a ${soles(estado.params.valorHora)}/hora</td><td>${soles(g.tiempo)}</td></tr>` : ""}
       <tr class="total"><td>= Total</td><td>${soles(g.total)}</td></tr>
       <tr class="total"><td>Precio final por ${u.sing}</td><td>${soles(g.precioFinal)}</td></tr>
     </table>`;
  if (g.esReferencia) return html + "✅ <b>Es el grifo más cercano a ti.</b>";
  const vale = g.ahorro > 0;
  html += `<div class="cuenta ${vale ? "si" : "no"}">🏁 En el más cercano (${r.km.toFixed(1)} km) te sale
    <b>${soles(r.precioFinal)} final por ${u.sing}</b> (total ${soles(r.total)}).<br>
    <b>${vale ? `✅ Aquí ahorras ${soles(g.ahorro)} en total` : `❌ Aquí pagas ${soles(g.ahorro)} más en total`}</b></div>`;
  return html;
}

/** Botón del globo: dibuja la ruta en el mapa. */
function botonSimular(g) {
  const caja = document.createElement("div");
  caja.className = "simulador";
  const b = Object.assign(document.createElement("button"), {
    type: "button", className: "btn-simular", textContent: "🗺️ Ver ruta aquí",
  });
  conectarRuta(b, g);
  caja.append(b);
  return caja;
}

// ---------- Medición de rutas ----------

const MAX_DESTINOS = 90;       // límite de puntos por consulta a OSRM
const medidas = new Map();     // "origen>id" → {km, min} o null si no se pudo medir
const midiendo = new Set();

function claveRuta(g) {
  const [la0, lo0] = estado.ubicacion;
  return `${la0.toFixed(4)},${lo0.toFixed(4)}>${g.id}`;
}

/** Km por calles y minutos sin tráfico desde tu ubicación a varios grifos (una consulta por lote). */
async function medirRutas(grifos) {
  const [la0, lo0] = estado.ubicacion;
  const pendientes = grifos.map((g) => ({ g, clave: claveRuta(g) })).filter((p) => !midiendo.has(p.clave));
  if (!pendientes.length) return;
  for (const p of pendientes) midiendo.add(p.clave);
  for (let i = 0; i < pendientes.length; i += MAX_DESTINOS) {
    const lote = pendientes.slice(i, i + MAX_DESTINOS);
    const puntos = [`${lo0},${la0}`, ...lote.map((p) => `${p.g.lon},${p.g.lat}`)].join(";");
    let metros, segundos;
    try {
      const r = await fetch(`https://router.project-osrm.org/table/v1/driving/${puntos}?sources=0&annotations=distance,duration`,
                            { signal: AbortSignal.timeout(8000) });
      ({ distances: [metros], durations: [segundos] } = await r.json());
    } catch { /* sin servicio: se usa la distancia estimada y se avisa */ }
    lote.forEach((p, n) => {
      const m = metros?.[n + 1], s = segundos?.[n + 1];
      medidas.set(p.clave, m != null && s != null ? { km: m / 1000, min: s / 60 } : null);
      midiendo.delete(p.clave);
    });
  }
  actualizar();
}

// ---------- Rutas en el mapa (como Google Maps / Waze) ----------

// La ruta toma el color del semáforo del grifo: verde conviene, ámbar regular, rojo caro.
const colorRuta = (g) => COLOR[g.color] ?? COLOR.neutro;
const cacheRutas = new Map();

/** Ruta por calles desde tu ubicación (OSRM, gratis, sin tráfico). Se guarda en memoria. */
async function pedirRuta(g) {
  const v = vivoDe(g);
  if (v) return { distance: v.km * 1000, geometry: { coordinates: v.coords } };
  const [la0, lo0] = estado.ubicacion;
  const clave = `${la0.toFixed(4)},${lo0.toFixed(4)}>${g.id}`;
  if (!cacheRutas.has(clave)) {
    const url = `https://router.project-osrm.org/route/v1/driving/${lo0},${la0};${g.lon},${g.lat}` +
                "?overview=full&geometries=geojson";
    const r = await fetch(url);
    const ruta = (await r.json()).routes?.[0];
    if (!ruta) throw new Error("sin ruta");
    cacheRutas.set(clave, ruta);
  }
  return cacheRutas.get(clave);
}

/** Dibuja la ruta con una etiqueta: tiempo (según la hora elegida), km y costo de llegar. */
/** Línea de una ruta (sin etiqueta). Devuelve sus coordenadas [lat, lon]. */
function trazarRuta(ruta, g, color, capa = estado.rutas) {
  const coords = ruta.geometry.coordinates.map(([lon, lat]) => [lat, lon]);
  L.polyline(coords, { color: "#fff", weight: 10, opacity: 0.95 }).addTo(capa);   // borde
  const linea = L.polyline(coords, { color, weight: 6, opacity: 0.9 }).addTo(capa);
  linea.on("click", () => estado.marcas[g.id]?.openPopup());
  return coords;
}

/** Una fila de etiqueta: tiempo con el tráfico de ahora (si lo hay), km y costo de llegar y volver. */
function filaRuta(ruta, g, icono) {
  const v = vivoDe(g);
  const km = v ? v.km : ruta.distance / 1000;
  const c = costear(g.precio, km, v ? v.min : (estado.calculo[g.id]?.minUsado ?? null));
  return `<div class="ruta-fila"><span class="ruta-ic">${icono}</span>` +
         `<b class="ruta-min">🚗 ${v ? `${Math.round(v.min)} min` : `${km.toFixed(1)} km`}</b>` +
         `<small>${v ? `${km.toFixed(1)} km` : ""}<span class="ruta-gasto"> · gasto ${soles(c.total - c.surtidor)}</span></small></div>`;
}

/** Pone la etiqueta sobre la ruta; si ahí taparía tu pin o los precios, va a la esquina del mapa. */
function etiquetar(coords, html, capa = estado.rutas) {
  const filas = html.split('class="ruta-fila"').length - 1, extras = html.split("<br>").length - 1;
  const sitio = puntoParaEtiqueta(coords, 310, 34 + 40 * filas + 20 * extras);
  if (!sitio) {
    const caja = estado.cajaRutas.getContainer();
    caja.insertAdjacentHTML("beforeend", `<div class="ruta-etq">${html}</div>`);
    caja.hidden = false;
    return;
  }
  L.tooltip({ permanent: true, direction: "center", className: "ruta-etq", interactive: true })
    .setLatLng(sitio).setContent(html).addTo(capa);
}

function vaciarCajaRutas() {
  const caja = estado.cajaRutas.getContainer();
  caja.innerHTML = "";
  caja.hidden = true;
}

/** Ruta elegida por el usuario hasta CUALQUIER grifo (verde, ámbar o rojo), con su costo
 *  y la diferencia frente al 🥇. Reemplaza a la ruta elegida antes. */
async function verRuta(g) {
  await pedirVivo(g);
  const ruta = await pedirRuta(g);
  estado.rutaElegida.clearLayers();
  vaciarCajaRutas();
  const coords = trazarRuta(ruta, g, colorRuta(g), estado.rutaElegida);
  const v = vivoDe(g);
  const c = costear(g.precio, v ? v.km : ruta.distance / 1000, v ? v.min : (g.minUsado ?? null));
  const mejor = Object.values(estado.calculo).find((x) => x.medalla === MEDALLAS[0]);
  let comparacion = "";
  if (mejor && mejor.id !== g.id) {
    const m = costear(mejor.precio, mejor.km, mejor.minUsado ?? null);
    const dif = c.total - m.total;
    comparacion = `<br>${dif > 0 ? `🔺 Pagas <b>${soles(dif)} más</b>` : `🔻 Ahorras <b>${soles(dif)}</b>`} en total que en el 🥇`;
  }
  etiquetar(coords, `${SEMAFORO[g.color] ?? "⚪"} <b>${g.puesto ? `Puesto ${g.puesto}` : "Ruta elegida"}</b><br>` +
    filaRuta(ruta, g, "🧭") + `precio final: <b>${soles(c.precioFinal)} por ${unidadActual().sing}</b>` +
    comparacion, estado.rutaElegida);
  estado.mapa.fitBounds([estado.ubicacion, [g.lat, g.lon]], { padding: [60, 60], maxZoom: 16 });
  return ruta;
}

/** Fracción de la ruta B que pasa a menos de 40 m de la ruta A (camino compartido). */
function solapamiento(a, b) {
  const paso = (arr, max) => arr.filter((_, k) => k % Math.ceil(arr.length / max) === 0);
  const A = paso(a, 300), B = paso(b, 120);
  const cerca = B.filter((pb) => A.some((pa) => haversineKm(pa, pb) < 0.04)).length;
  return cerca / B.length;
}

/** Punto de la ruta donde la etiqueta (de `ancho` × `alto` px) no tapa tu pin, los precios ni
 *  otra etiqueta, ni se sale del mapa. Prefiere la mitad de la ruta. null si no hay ninguno. */
function puntoParaEtiqueta(coords, ancho, alto) {
  const mapa = estado.mapa;
  const px = (ll) => mapa.latLngToContainerPoint(ll);
  const tam = mapa.getSize();
  const yo = px(estado.ubicacion);
  const estorbos = [
    { x: yo.x, y: yo.y - 17, w: 120, h: 62 },                     // tu pin y tu punto
    ...estado.puntosEtiqueta.map((e) => ({ ...px(e.ll), w: e.ancho, h: e.alto })),
    ...[...new Set(Object.values(estado.marcas))].filter((m) => m.options.icon?.options.html)
      .map((m) => ({ ...px(m.getLatLng()), w: m.options.icon.options.iconSize[0], h: m.options.icon.options.iconSize[1] })),
  ];
  const libre = (p) =>
    p.x >= ancho / 2 && p.x <= tam.x - ancho / 2 && p.y >= alto / 2 && p.y <= tam.y - alto / 2 &&
    estorbos.every((o) => Math.abs(o.x - p.x) >= (o.w + ancho) / 2 || Math.abs(o.y - p.y) >= (o.h + alto) / 2);
  const fracciones = Array.from({ length: 15 }, (_, i) => 0.15 + i * 0.05).sort((x, y) => Math.abs(x - 0.5) - Math.abs(y - 0.5));
  for (const f of fracciones) {
    const ll = L.latLng(coords[Math.min(coords.length - 1, Math.floor(coords.length * f))]);
    if (libre(px(ll))) {
      estado.puntosEtiqueta.push({ ll, ancho, alto });
      return ll;
    }
  }
  return null;
}

/** Rutas del Top 3 visible, una tras otra (respeta el servidor gratuito). */
async function dibujarRutas(grifos) {
  const turno = estado.turnoRutas;
  const items = [];
  for (const [i, g] of grifos.entries()) {
    try {
      const ruta = await pedirRuta(g);
      if (turno !== estado.turnoRutas) return;            // el usuario ya cambió algo
      items.push({ g, ruta, color: colorRuta(g), icono: g.medalla ?? `${g.puesto}.` });
    } catch { /* sin ruta: el grifo sigue en el mapa */ }
  }
  for (const it of items) it.coords = trazarRuta(it.ruta, it.g, it.color);

  // Rutas que van casi por el mismo camino (≥ 70 %) comparten UNA etiqueta que las compara.
  const grupos = [];
  for (const it of items) {
    const grupo = grupos.find((gr) => solapamiento(gr[0].coords, it.coords) >= 0.7);
    if (grupo) grupo.push(it); else grupos.push([it]);
  }
  // En mapas angostos (celular, tablet) dos cuadros se montan: va uno solo con todos.
  const unir = grupos.length > 1 && estado.mapa.getSize().x < 700;
  if (unir) grupos.splice(0, grupos.length, items);
  for (const gr of grupos) {
    const filas = gr.map((it) => filaRuta(it.ruta, it.g, it.icono));
    const titulo = `<div class="ruta-titulo">${gr.length > 1 && !unir ? `En auto · mismo camino (${gr.length})` : "En auto, solo ida"}</div>`;
    etiquetar(gr[0].coords, titulo + filas.join(""));
  }
}

/** Botón en el mapa para verlo a pantalla completa (oculta las opciones un momento). */
function agregarBotonAmpliar() {
  const Control = L.Control.extend({
    options: { position: "topright" },
    onAdd() {
      const b = L.DomUtil.create("button", "btn-ampliar");
      b.type = "button";
      b.textContent = "⛶ Ampliar mapa";
      L.DomEvent.disableClickPropagation(b);
      b.addEventListener("click", () => {
        const grande = document.body.classList.toggle("mapa-grande");
        b.textContent = grande ? "✕ Ver opciones" : "⛶ Ampliar mapa";
        setTimeout(() => estado.mapa.invalidateSize(), 50);
      });
      return b;
    },
  });
  estado.mapa.addControl(new Control());

  // Filtros flotantes: en mapa ampliado el panel izquierdo se oculta, así que se filtra desde aquí.
  const Filtros = L.Control.extend({
    options: { position: "topleft" },
    onAdd() {
      const caja = L.DomUtil.create("div", "filtros-mapa");
      for (const [f, texto] of [["todos", "Todos"], ["verde", "🟢"], ["ambar", "🟡"], ["rojo", "🔴"]]) {
        const b = L.DomUtil.create("button", "", caja);
        b.type = "button";
        b.dataset.f = f;
        b.textContent = texto;
        b.addEventListener("click", () => { estado.filtro = f; estado.encuadrar = true; $("todos").open = true; actualizar(); });
      }
      L.DomEvent.disableClickPropagation(caja);
      return caja;
    },
  });
  estado.mapa.addControl(new Filtros());
}

// ---------- Mapa ----------

/** Grifo fuera de la zona (o sin ubicación): punto pequeño y neutro. */
function marcarPunto(g) {
  const m = L.circleMarker([g.lat, g.lon], { radius: 5, color: "#fff", weight: 1, fillColor: COLOR.neutro, fillOpacity: 0.8 });
  m.bindPopup(() => globo(g), { maxWidth: 300, maxHeight: 340, autoPanPadding: [10, 10] }).addTo(estado.capa);
  estado.marcas[g.id] = m;
}

const JUNTOS_KM = 0.09;      // más cerca que esto, los marcadores se tapan

/** Junta los grifos pegados: un solo marcador que dice cuántos hay y el precio de cada uno. */
function marcarGrupos(grifos) {
  const grupos = [];
  for (const g of grifos) {                    // vienen ordenados: el primero del grupo es el mejor
    const grupo = grupos.find((gr) => haversineKm([gr[0].lat, gr[0].lon], [g.lat, g.lon]) < JUNTOS_KM);
    if (grupo) grupo.push(g); else grupos.push([g]);
  }
  for (const [g, ...otros] of grupos) marcarPrecio(g, otros);
}

/** Globo de un marcador con varios grifos: el elegido y botones para ver los demás. */
function globoGrupo(grupo, elegido, marcador) {
  const div = globo(elegido);
  const caja = document.createElement("div");
  caja.className = "globo-juntos";
  caja.append(`📍 Aquí hay ${grupo.length} grifos:`);
  for (const g of grupo) {
    const b = Object.assign(document.createElement("button"), {
      type: "button", className: g.id === elegido.id ? "activo" : "",
      textContent: `${g.medalla ?? g.puesto} ${g.nombre} · ${soles(g.precioFinal)}`,
    });
    b.addEventListener("click", (e) => {
      L.DomEvent.stop(e);
      marcador.getPopup().setContent(() => globoGrupo(grupo, g, marcador));
    });
    caja.append(b);
  }
  div.prepend(caja);
  return div;
}

/** Grifo dentro de la zona: etiqueta con su precio, del color del semáforo. */
function marcarPrecio(g, otros = []) {
  const juntos = otros.length
    ? `<span class="pin-juntos">${otros.length + 1} grifos aquí · ${otros.map((o) => soles(o.precioFinal)).join(", ")}</span>` : "";
  const icono = L.divIcon({
    className: "",
    html: (g.medalla
      ? `<div class="pin top ${g.color}${g.medalla === MEDALLAS[0] ? "" : " menor"}"><span class="pin-med">${g.medalla}</span><span class="pin-txt">${g.medalla === MEDALLAS[0] ? `<small>${veredicto(g)}</small>` : `${veredicto(g).split(" ")[0]} `}${g.precioFinal.toFixed(2)}</span></div>`
      : `<div class="pin ${g.color}${g.esReferencia ? " cercano" : ""}"><b class="num">${g.color === "rojo" ? "👎" : g.puesto}</b>${g.precioFinal.toFixed(2)}</div>`) + juntos,
    iconSize: !g.medalla ? [66, 20] : g.medalla === MEDALLAS[0] ? [126, 42] : [100, 31],
    iconAnchor: !g.medalla ? [33, 10] : g.medalla === MEDALLAS[0] ? [63, 21] : [50, 15], popupAnchor: [0, -10],
  });
  const m = L.marker([g.lat, g.lon], {
    icon: icono, riseOnHover: true, title: `${g.puesto}. ${g.nombre}`,
    zIndexOffset: (estado.totalCerca - g.puesto + 1) * 1000,   // los mejores quedan encima
  });
  const contenido = otros.length ? () => globoGrupo([g, ...otros], g, m) : () => globo(g);
  m.bindPopup(contenido, { maxWidth: 300, maxHeight: 340, autoPanPadding: [10, 10] }).addTo(estado.capa);
  for (const x of [g, ...otros]) estado.marcas[x.id] = m;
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
  const km = estado.ubicacion
    ? ` · ≈ ${(estado.calculo[g.id]?.km ?? kmPorCalles(haversineKm(estado.ubicacion, [g.lat, g.lon]))).toFixed(1)} km por calles` : "";
  sub.textContent = nombrePropio(g.distrito) + km;
  const ultima = Object.values(g.precios).map((x) => x.fecha).sort().at(-1);
  const act = document.createElement("div");
  act.className = "globo-act";
  act.textContent = `🗓️ Última actualización de este grifo: ${fechaCorta(ultima)}`;
  const ir = Object.assign(document.createElement("a"), {
    className: "llegar globo-ir", target: "_blank", rel: "noopener", textContent: "Abrir Google Maps ↗",
    href: `https://www.google.com/maps/dir/?api=1&travelmode=driving&destination=${g.lat},${g.lon}`,
  });
  div.append(titulo, sub, act, ir);

  // Combustible elegido, destacado
  const prod = productoActual();
  const u = unidadActual();
  const p = g.precios[elegido];
  const destacado = document.createElement("div");
  if (p) {
    const calc = estado.calculo[g.id];
    const color = calc ? calc.color : colorDe(g, elegido);
    const [ahorro, clase] = calc ? textoAhorro(calc) : ["", ""];
    destacado.className = `globo-destacado borde-${color}`;
    destacado.innerHTML = `
      <div class="fila"><span>${prod.nombre}</span><span class="chip ${color}">${ETIQUETA_COLOR[color]}</span></div>
      ${calc ? `<div class="globo-puesto">🏆 Puesto <b>${calc.puesto}</b> de ${estado.totalCerca} en tu zona ·
        ${calc.puestoColor}.º de ${calc.totalColor} ${NOMBRE_GRUPO[calc.color]}</div>` : ""}
      <div class="globo-precio">${soles(calc ? calc.precioFinal : p.precio)} <small>${calc ? "final " : ""}por ${u.sing}</small></div>
      ${calc ? `<div class="desglose">${soles(p.precio)} en el surtidor + ${soles(calc.precioFinal - p.precio)} por llegar</div>` : ""}
      <div class="fila"><small>${textoAntiguedad(diasDesde(p.fecha))} (${fechaCorta(p.fecha)})</small>
        ${ahorro ? `<span class="ahorro ${clase}">${ahorro}</span>` : ""}</div>
      ${calc ? `<div class="viaje">${bloqueViaje(calc)}</div>` : ""}`;
    if (calc && !calc.esReferencia) destacado.append(botonSimular(calc));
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
  tabla.innerHTML = `<caption>Todo lo que vende este grifo (comparado con los grifos de tu zona)</caption>` + vende.map((x) => {
    const c = colorDe(g, x.codigo);
    const un = (UNIDADES[x.unidad] ?? UNIDADES["Galones"]).sing;
    const marca = x.codigo === elegido ? ' class="elegido"' : "";
    const dias = diasDesde(g.precios[x.codigo].fecha);
    const etiqueta = c === "gris" ? "Precio antiguo, puede haber cambiado" : ETIQUETA_CORTA[c];
    const cuando = dias === 0 ? "hoy" : dias === 1 ? "ayer" : `hace ${dias} días`;
    return `<tr${marca}><td>${SEMAFORO[c]} ${x.nombre}<br>
              <span class="etq etq-${c}">${etiqueta}</span>
              <span class="etq-fecha">· actualizado ${cuando} (${fechaCorta(g.precios[x.codigo].fecha)})</span></td>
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
    className: "llegar", target: "_blank", rel: "noopener", textContent: "Abrir Google Maps ↗",
    href: `https://www.google.com/maps/dir/?api=1&travelmode=driving&destination=${g.lat},${g.lon}`,
  });
  pie.append(dir);
  div.append(pie);
  return div;
}

/** Lo reemplaza el workflow «Publicar web» con la hora de la publicación; en local queda el texto tal cual. */
const WEB_ACTUALIZADA = "__FECHA_WEB__";

function pintarPie() {
  const m = estado.datos.meta;
  const f = (iso) => (iso ? new Date(iso).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short", timeZone: "America/Lima" }) : "—");
  const fuentes = m.fuentes.map((x) => `<a href="${x.url}" target="_blank" rel="noopener">${x.nombre}</a>`).join(" · ");
  $("pie").innerHTML =
    `Precios oficiales publicados por Osinergmin el <b>${f(m.archivo_fuente_modificado)}</b> · ` +
    `revisado por última vez el ${f(m.ultima_corrida)} · ` +
    (WEB_ACTUALIZADA.startsWith("__") ? "" : `Web actualizada el ${f(WEB_ACTUALIZADA)} · `) +
    `Tiempos: tráfico en vivo de TomTom cuando está disponible; confirma en el camino, y el precio en el grifo. · Fuentes: ${fuentes} · ` +
    `<a href="https://github.com/poncoy/radar-combustible-peru" target="_blank" rel="noopener">Cómo está hecho</a>`;
}

iniciar().catch((e) => { $("pie").textContent = "No se pudieron cargar los datos: " + e.message; });
