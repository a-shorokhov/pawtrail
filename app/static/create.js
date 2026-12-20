import {copyButton} from "./base.js";
import {setupForm} from "./forms.js";

const form = document.querySelector("#editor form");
setupForm(form, (result, data) => {
  const note = document.getElementById("publication");
  if (result.message) {
    document.querySelector("#success h1").textContent = "Объявление создано";
    note.textContent = "Не удалось проверить все ранние фото. Сохраните личную ссылку на карту.";
  } else if (data.has("lost_at")) {
    note.textContent = "Проверили снимки очевидцев. Возможные совпадения появятся на личной карте. Сохраните ссылку на неё.";
  }
  for (const type of ["public", "manage"]) {
    const section = document.querySelector(".share." + type);
    const input = section.querySelector("input");
    input.value = new URL(result[type + "_url"], location.origin).href;
    section.querySelector("a").href = input.value;
    copyButton(section.querySelector("button"), input);
  }
});
