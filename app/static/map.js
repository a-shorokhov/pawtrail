const motion = !matchMedia("(prefers-reduced-motion: reduce)").matches;

export function createMap(element, center, zoom) {
  const map = L.map(element, {
    scrollWheelZoom: false, zoomAnimation: motion, fadeAnimation: motion,
    markerZoomAnimation: motion, maxZoom: 19, minZoom: 2,
  }).setView(center, zoom);
  map.attributionControl.setPrefix(false);
  const warning = element.parentElement.querySelector("[data-tile-warning]");
  const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    maxZoom: 19,
  });
  tiles.on("load", () => {
    warning.hidden = !element.querySelector(".leaflet-tile:not(.leaflet-tile-loaded)");
  }).on("tileerror", () => { warning.hidden = false; }).addTo(map);
  new ResizeObserver(() => map.invalidateSize({pan: false})).observe(element);
  return map;
}

export function marker(map, point, title, type = "place", number = "") {
  const icon = L.divIcon({
    className: "map-pin " + type, html: `<span>${number}</span>`,
    iconSize: [32, 32], iconAnchor: [16, 36], popupAnchor: [0, -34],
  });
  return L.marker(point, {icon, title, alt: title}).addTo(map);
}

export function locationPicker(form) {
  const element = form.querySelector(".map");
  const {lat, lng, zoom, prefix} = element.dataset;
  const map = createMap(element, [+lat, +lng], +zoom);
  const output = form.querySelector("[data-location]");
  let pin;
  let revision = 0;
  function select(point) {
    revision++;
    const {lat, lng} = point.wrap();
    if (pin) pin.setLatLng(point);
    else pin = marker(map, point, "Выбранное место");
    form.elements[prefix + "lat"].value = lat.toFixed(6);
    form.elements[prefix + "lng"].value = lng.toFixed(6);
    output.textContent = "Точка выбрана";
    element.removeAttribute("aria-invalid");
    form.querySelector('[data-error="location"]').textContent = "";
  }
  map.on("click", event => select(event.latlng));
  element.addEventListener("keydown", event => {
    if (event.target === element && event.key === "Enter") {
      event.preventDefault();
      select(map.getCenter());
    }
  });
  const locate = form.querySelector("[data-locate]");
  locate.hidden = !navigator.geolocation;
  locate.onclick = () => {
    const initial = revision;
    locate.disabled = true;
    output.textContent = "Определяем место…";
    navigator.geolocation.getCurrentPosition(({coords}) => {
      locate.disabled = false;
      if (initial !== revision) return;
      const point = L.latLng(coords.latitude, coords.longitude);
      map.setView(point, 16, {animate: false});
      select(point);
      output.textContent = "Проверьте точку на карте";
    }, () => {
      locate.disabled = false;
      if (initial !== revision) return;
      output.textContent = "Геопозиция недоступна. Выберите место вручную.";
    }, {timeout: 10000, enableHighAccuracy: true});
  };
  return map;
}
