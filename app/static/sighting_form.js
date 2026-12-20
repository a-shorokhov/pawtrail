import {setupForm} from "./forms.js";
import {createMap} from "./map.js";

const form = document.querySelector(".sighting");
const date = form.querySelector("[type=date]");
const time = form.querySelector("[type=time]");
const shortcuts = form.querySelectorAll("[data-minutes]");

const week = 7 * 24 * 60 * 60 * 1000;
const consent = form.elements.allow_future;
const help = document.getElementById("future-help");
const terms = help?.textContent;
function meeting() {
  return new Date(date.value + "T" + time.value);
}

function fillTime(minutes) {
  const local = new Date(Date.now() - minutes * 60000);
  const two = n => String(n).padStart(2, "0");
  date.value = [local.getFullYear(), two(local.getMonth() + 1), two(local.getDate())].join("-");
  time.value = two(local.getHours()) + ":" + two(local.getMinutes());
  date.dispatchEvent(new Event("input", {bubbles: true}));
  shortcuts.forEach(button => button.setAttribute("aria-pressed", Number(button.dataset.minutes) === minutes));
}
for (const input of [date, time]) {
  input.oninput = () => {
    shortcuts.forEach(button => button.setAttribute("aria-pressed", "false"));
    if (!consent) return;
    consent.disabled = meeting().getTime() <= Date.now() - week;
    if (consent.disabled) consent.checked = false;
    help.textContent = consent.disabled
      ? "С момента встречи прошло 7 дней. Сравним фото только с текущими объявлениями."
      : terms;
  };
}
shortcuts.forEach(button => button.onclick = () => fillTime(Number(button.dataset.minutes)));
function showOutcome(result, data) {
  const note = document.getElementById("outcome");
  if (!result.status) {
    note.textContent = "Место и время встречи появятся на личной карте владельца.";
    return;
  }
  const matched = result.status === "matched";
  const heading = document.querySelector("#success h1");
  heading.textContent = matched ? "Отклик передан" : "Совпадений пока нет";
  note.textContent = matched
    ? "Владельцы похожих питомцев смогут проверить фотографию на своей карте."
    : "Среди активных объявлений поблизости похожих питомцев не нашли.";
  if (data.has("allow_future")) {
    const until = new Date(Date.parse(data.get("seen_at")) + week);
    if (until > new Date()) {
      const end = until.toLocaleString("ru-RU", {day: "numeric", month: "long", hour: "2-digit", minute: "2-digit"});
      note.textContent += " До " + end + " снимок может участвовать в проверке новых объявлений.";
    }
  }
}

function startForm() {
  fillTime(0);
  setupForm(form, showOutcome, () => {
    const value = meeting();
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
