const motion = !matchMedia("(prefers-reduced-motion: reduce)").matches;

export function createMap(element, center, zoom) {
  const map = L.map(element, {
    scrollWheelZoom: false, zoomAnimation: motion, fadeAnimation: motion,
    markerZoomAnimation: motion, maxZoom: 19, minZoom: 2,
  }).setView(center, zoom);
  map.attributionControl.setPrefix(false);
  const warning = element.parentElement.querySelector("[data-tile-warning]");
  const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    // OSM requires a referring site. Never send the path or query of a private map.
    referrerPolicy: "strict-origin",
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

function addressSearch(box, onChoose) {
  const input = box.querySelector("input");
  const button = box.querySelector(".find");
  const results = box.querySelector(".addresses");
  const status = box.querySelector("[role=status]");
  let pending, debounce;

  function close() {
    clearTimeout(debounce);
    pending?.abort();
    pending = null;
    button.disabled = false;
    results.hidden = true;
    results.replaceChildren();
    status.textContent = "";
  }

  async function search() {
    const query = input.value.trim();
    if (pending) return;
    close();
    if (!query) return input.focus();
    const request = new AbortController();
    pending = request;
    const timeout = setTimeout(() => request.abort(), 9000);
    button.disabled = true;
    status.textContent = "Ищем адрес…";
    try {
      const params = new URLSearchParams({q: query, limit: 6, lang: "default"});
      const response = await fetch("https://photon.komoot.io/api/?" + params, {
        signal: request.signal, referrerPolicy: "no-referrer", credentials: "omit",
      });
      if (!response.ok) throw new Error();
      const {features} = await response.json();
      if (pending !== request) return;
      const seen = new Set();
      for (const {geometry, properties: place} of features) {
        const [lng, lat] = geometry.coordinates;
        if (!Number.isFinite(lat) || Math.abs(lat) > 90 || !Number.isFinite(lng) || Math.abs(lng) > 180) continue;
        const street = [place.street, place.housenumber].filter(Boolean).join(", ");
        const parts = [street, place.housenumber && place.street ? null : place.name,
          place.city, place.state, place.country];
        const address = [...new Set(parts.filter(Boolean))].join(", ");
        if (!address || seen.has(address)) continue;
        seen.add(address);
        const option = document.createElement("button");
        option.type = "button";
        option.textContent = address;
        option.onclick = () => {
          onChoose(L.latLng(lat, lng), place.housenumber ? 18 : 16);
          input.value = address;
        };
        results.append(option);
      }
      results.hidden = !results.childElementCount;
      status.textContent = results.hidden ? "Адрес не найден. Уточните город и улицу." : "Выберите адрес";
    } catch {
      if (pending === request) status.textContent = "Поиск недоступен. Попробуйте ещё раз или отметьте точку на карте.";
    } finally {
      clearTimeout(timeout);
      if (pending === request) {
        button.disabled = false;
        pending = null;
      }
    }
  }

  button.onclick = search;
  input.oninput = event => {
    close();
    if (!event.isComposing && input.value.trim().length >= 4) {
      debounce = setTimeout(search, 650);
    }
  };
  box.addEventListener("keydown", event => {
    if (event.isComposing) return;
    if (event.key === "Enter" && event.target === input) {
      event.preventDefault();
      search();
    } else if (event.key === "Escape") {
      event.preventDefault();
      close();
      input.focus();
    } else if (!results.hidden && ["ArrowUp", "ArrowDown"].includes(event.key)) {
      event.preventDefault();
      const down = event.key === "ArrowDown";
      const next = down ? event.target.nextElementSibling : event.target.previousElementSibling;
      if (results.contains(next)) next.focus();
      else (down ? results.firstElementChild : results.lastElementChild).focus();
    }
  });
  function dismiss(event) {
    if (!box.contains(event.target)) close();
  }
  document.addEventListener("pointerdown", dismiss);
  document.addEventListener("focusin", dismiss);
  return () => {
    close();
    input.value = "";
  };
}

export function locationPicker(form) {
  const element = form.querySelector(".map");
  const {lat, lng, zoom, prefix} = element.dataset;
  const map = createMap(element, [+lat, +lng], +zoom);
  const output = form.querySelector("[data-location]");
  let pin;
  let revision = 0;
  const resetSearch = addressSearch(form.querySelector(".address"), (point, zoom) => {
    map.setView(point, zoom, {animate: false});
    select(point);
    output.textContent = "Проверьте точку. Нажмите на карту, чтобы уточнить место.";
  });
  function select(point) {
    resetSearch();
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
