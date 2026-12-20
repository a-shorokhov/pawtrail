import {createMap, marker} from "./map.js";
import {copyButton} from "./base.js";

const element = document.querySelector(".overview .map");
const {lat, lng, zoom} = element.dataset;
const center = [+lat, +lng];
const map = createMap(element, center, +zoom);
const points = [center];
marker(map, center, "Место пропажи").bindPopup("Место пропажи");
const formatter = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit",
});

document.querySelectorAll(".entry").forEach((entry, index) => {
  const {lat, lng} = entry.dataset;
  const point = [+lat, +lng];
  points.push(point);
  const time = entry.querySelector("time");
  time.textContent = formatter.format(new Date(time.dateTime));
  const info = entry.querySelector(".info");
  const type = entry.classList.contains("suggestion") ? "suggestion" : "direct";
  const pin = marker(map, point, info.querySelector("h3").textContent, type, index + 1);
  pin.bindPopup(() => info.cloneNode(true), {
    maxWidth: Math.min(290, element.clientWidth - 64), maxHeight: 180,
  });
  pin.on("popupopen", () => entry.classList.add("current"));
  pin.on("popupclose", () => entry.classList.remove("current"));
  const markerElement = pin.getElement();
  for (const [source, target] of [[entry, markerElement], [markerElement, entry]]) {
    source.addEventListener("mouseenter", () => target.classList.add("highlight"));
    source.addEventListener("mouseleave", () => target.classList.remove("highlight"));
  }
  entry.querySelector(".point").onclick = () => {
    element.scrollIntoView({block: "center"});
    map.setView(point, Math.max(map.getZoom(), 16), {animate: false});
    pin.openPopup();
  };
});
if (points.length > 1) {
  function fit() {
    map.fitBounds(points, {padding: [40, 50], maxZoom: 16, animate: false});
  }
  fit();
  map.on("resize", fit);
}

document.addEventListener("click", event => {
  const button = event.target.closest(".thumb");
  if (button) {
    const dialog = document.getElementById("photo-dialog");
    dialog.querySelector("img").src = button.querySelector("img").src;
    dialog.showModal();
  }
});
document.getElementById("reload").onclick = () => location.reload();

async function post(path, body, panel, done) {
  const error = panel.querySelector("[role=alert]");
  error.textContent = "";
  const buttons = panel.querySelectorAll("button");
  buttons.forEach(button => { button.disabled = true; });
  try {
    const response = await fetch(location.pathname + path, {method: "POST", body});
    const result = await response.json();
    if (response.ok) done(result);
    else error.textContent = result.detail;
  } catch {
    error.textContent = "Нет ответа от сервера. Проверьте соединение и повторите.";
  } finally {
    buttons.forEach(button => { button.disabled = false; });
  }
}

document.querySelectorAll(".verdict").forEach(panel => {
  panel.querySelectorAll("button").forEach(option => {
    option.onclick = () => {
      const body = new URLSearchParams({verdict: option.value});
      post("/matches/" + panel.dataset.match, body, panel, result => {
        panel.querySelectorAll("button").forEach(button => {
          button.setAttribute("aria-pressed", button.value === result.owner_verdict);
        });
        panel.querySelector("small").textContent = "Оценка сохранена";
      });
    };
  });
});

const finish = document.getElementById("finish");
if (finish) {
  const link = document.getElementById("public");
  link.value = new URL(link.value, location.origin).href;
  copyButton(document.getElementById("share"), link);
  document.getElementById("cancel").onclick = () => finish.close();
  document.getElementById("close-search").onclick = () => {
    post("/close", null, finish, () => location.reload());
  };
}
