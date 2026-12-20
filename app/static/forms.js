import {locationPicker} from "./map.js";

function photoPicker(form) {
  const input = form.elements.photo;
  const label = input.closest("label");
  const preview = label.querySelector("img");
  const remove = form.querySelector(".remove");
  const caption = label.querySelector("strong");
  function update() {
    const file = input.files[0];
    if (preview.src) URL.revokeObjectURL(preview.src);
    preview.hidden = remove.hidden = !file;
    label.querySelector(".icon").toggleAttribute("hidden", !!file);
    caption.textContent = file ? "Заменить фото" : "Добавить фото";
    if (file) preview.src = URL.createObjectURL(file);
    const message = file && validationError("photo", input);
    form.querySelector('[data-error="photo"]').textContent = message || "";
  }
  input.addEventListener("change", update);
  remove.onclick = () => {
    input.value = "";
    input.removeAttribute("aria-invalid");
    update();
    input.focus();
  };
}

function validationError(field, input) {
  if (field === "species" && !input.value) return "Выберите кошку или собаку.";
  if (field === "description" && !input.value.trim()) return "Укажите приметы.";
  if (field === "location" && !input.value) return "Выберите точку на карте.";
  if (field === "photo") {
    const file = input.files[0];
    if (!file && input.required) return "Добавьте фото питомца.";
    if (file?.size > 10 * 1024 ** 2) return "Выберите фото до 10 МБ.";
    if (file?.type && !["image/jpeg","image/png","image/webp"].includes(file.type)) {
      return "Выберите фото JPEG, PNG или WebP.";
    }
  }
}

export function setupForm(form, onSuccess, readTime) {
  const map = locationPicker(form);
  photoPicker(form);
  const submit = form.querySelector("[type=submit]");
  const content = [...submit.childNodes];
  const key = crypto.randomUUID?.();
  const fields = form.elements;
  function show(field, message) {
    const group = form.querySelector(`[data-error="${field}"]`) || form.querySelector('[data-error="form"]');
    const target = field === "location" ? form.querySelector(".map")
      : field === "species" ? fields.species[0]
      : field === "seen_at" ? form.querySelector("input[type=date]") : fields.namedItem(field);
    if (target?.closest("details")) target.closest("details").open = true;
    group.textContent = message;
    if (target) {
      target.setAttribute("aria-invalid", "true");
      target.focus({preventScroll: true});
    }
    (target || group).scrollIntoView({block: "center"});
  }
  form.addEventListener("input", event => {
    const name = event.target.name;
    const field = ["date", "time"].includes(event.target.type) ? "seen_at" : name;
    const group = form.querySelector(`[data-error="${field}"]`);
    if (group) group.textContent = "";
    if (field === "species") fields.species[0].removeAttribute("aria-invalid");
    if (field === "seen_at") form.querySelector("input[type=date]").removeAttribute("aria-invalid");
    event.target.removeAttribute("aria-invalid");
  });
  form.onsubmit = async event => {
    event.preventDefault();
    if (submit.disabled) return;
    form.querySelectorAll("[data-error]").forEach(node => { node.textContent = ""; });
    form.querySelectorAll("[aria-invalid]").forEach(node => node.removeAttribute("aria-invalid"));
    const data = new FormData(form);
    for (const field of ["species", "photo", "description", "location"]) {
      const input = field === "location" ? (fields.lat || fields.area_lat) : fields.namedItem(field);
      const error = input && validationError(field, input);
      if (error) return show(field, error);
    }
    if (!fields.photo.files.length) data.delete("photo");
    if (fields.lost_at) {
      const input = fields.lost_at;
      if (input.validity.badInput) return show("lost_at", "Укажите дату и время полностью.");
      if (input.value) {
        const lost = new Date(input.value);
        if (!Number.isFinite(lost.getTime()) || lost > new Date()) {
          return show("lost_at", "Укажите дату и время не в будущем.");
        }
        data.set("lost_at", lost.toISOString());
      } else {
        data.delete("lost_at");
      }
    }
    if (readTime) {
      const time = readTime();
      if (!time || time > new Date()) return show("seen_at", "Укажите дату и время не в будущем.");
      data.set("seen_at", time.toISOString());
    }
    submit.disabled = true;
    submit.textContent = data.has("lost_at") ? "Публикуем и проверяем фото…"
      : fields.allow_future ? "Сравниваем фото…" : "Отправляем…";
    form.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(form.action, {
        method: "POST", body: data, headers: key ? {"Idempotency-Key": key} : {},
      });
      const result = await response.json();
      if (!response.ok) {
        const field = ["area_lat","area_lng","lat","lng"].includes(result.field) ? "location" : result.field;
        return show(field || "form", result.detail);
      }
      const success = document.getElementById("success");
      const heading = success.querySelector("h1");
      heading.textContent = result.message || "Объявление создано";
      onSuccess?.(result, data);
      document.getElementById("editor").remove();
      success.hidden = false;
      heading.focus({preventScroll: true});
      window.scrollTo({top: 0, behavior: "instant"});
    } catch {
      show("form", "Не удалось получить ответ. Проверьте соединение и попробуйте ещё раз.");
    } finally {
      submit.disabled = false;
      submit.replaceChildren(...content);
      form.removeAttribute("aria-busy");
    }
  };
  submit.disabled = false;
  return map;
}
