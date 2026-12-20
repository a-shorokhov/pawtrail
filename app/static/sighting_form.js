import {setupForm} from "./forms.js";
import {createMap} from "./map.js";

const form = document.querySelector(".sighting");
const date = form.querySelector("[type=date]");
const time = form.querySelector("[type=time]");
const shortcuts = form.querySelectorAll("[data-minutes]");

function fillTime(minutes) {
  const local = new Date(Date.now() - minutes * 60000);
  const two = n => String(n).padStart(2, "0");
  date.value = [local.getFullYear(), two(local.getMonth() + 1), two(local.getDate())].join("-");
  time.value = two(local.getHours()) + ":" + two(local.getMinutes());
  date.dispatchEvent(new Event("input", {bubbles: true}));
  shortcuts.forEach(button => button.setAttribute("aria-pressed", Number(button.dataset.minutes) === minutes));
}
for (const input of [date, time]) {
  input.oninput = () => shortcuts.forEach(button => button.setAttribute("aria-pressed", "false"));
}
shortcuts.forEach(button => button.onclick = () => fillTime(Number(button.dataset.minutes)));
function startForm() {
  fillTime(0);
  setupForm(form, null, () => {
    const value = new Date(date.value + "T" + time.value);
    return date.value && time.value && Number.isFinite(value.getTime()) ? value : null;
  });
}

const listing = document.getElementById("listing");
if (listing) {
  const element = listing.querySelector(".map");
  const {lat, lng, zoom} = element.dataset;
  const center = [+lat, +lng];
  const map = createMap(element, center, +zoom);
  L.circle(center, {radius: 700, color: "#095642", weight: 2, fillOpacity: .12}).addTo(map);
  const direct = document.getElementById("direct");
  const start = document.getElementById("start");
  let ready = false;
  start.onclick = () => {
    listing.hidden = true;
    direct.hidden = false;
    if (!ready) startForm();
    ready = true;
    direct.querySelector("h1").focus({preventScroll: true});
    direct.scrollIntoView();
  };
  document.getElementById("return").onclick = () => {
    direct.hidden = true;
    listing.hidden = false;
    start.focus({preventScroll: true});
    listing.scrollIntoView();
  };
} else {
  startForm();
}
