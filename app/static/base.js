const toggle = document.querySelector(".mobile-toggle");
function menu(open) {
  toggle.setAttribute("aria-expanded", open);
  document.getElementById("nav").classList.toggle("open", open);
}
document.addEventListener("click", event => {
  const open = toggle.contains(event.target) && toggle.getAttribute("aria-expanded") !== "true";
  menu(open);
  if (open) document.querySelector("#nav a").focus();
  const opener = event.target.closest("[data-dialog]");
  if (opener) document.getElementById(opener.dataset.dialog).showModal();
  if (event.target.closest(".dismiss")) event.target.closest("dialog").close();
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
    menu(false);
    toggle.focus();
  }
});

const access = document.getElementById("open-map");
access.closest("dialog").onclose = () => {
  access.reset();
  access.querySelector("[role=alert]").textContent = "";
};
access.onsubmit = event => {
  event.preventDefault();
  const link = access.querySelector("input").value.trim();
  const path = link.startsWith(location.origin) ? link.slice(location.origin.length) : link;
  if (/^\/manage\/[a-zA-Z0-9_-]+$/.test(path)) {
    location.assign(path);
  } else {
    access.querySelector("[role=alert]").textContent = "Проверьте ссылку. Нужна личная ссылка на карту с этого сайта.";
  }
};

export function copyButton(button, input) {
  const label = button.querySelector("span");
  const original = label.textContent;
  let timer;
  button.onclick = async () => {
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(input.value);
      label.textContent = "Скопировано";
    } catch {
      input.focus();
      input.select();
      label.textContent = "Скопируйте выделенную ссылку";
    }
    timer = setTimeout(() => { label.textContent = original; }, 3000);
  };
}
