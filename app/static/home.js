const stage = document.querySelector(".stage");
const art = document.querySelector(".art");
const tilt = matchMedia("(hover: hover) and (prefers-reduced-motion: no-preference)");
stage.addEventListener("pointermove", event => {
  if (!tilt.matches || event.pointerType === "touch") return;
  const box = stage.getBoundingClientRect();
  art.style.setProperty("--x", 2 * (event.clientX - box.left) / box.width - 1);
  art.style.setProperty("--y", 2 * (event.clientY - box.top) / box.height - 1);
});
stage.addEventListener("pointerleave", () => {
  art.style.removeProperty("--x");
  art.style.removeProperty("--y");
});

const modes = document.querySelectorAll(".switch button");
modes.forEach(button => button.addEventListener("click", () => {
  for (const mode of modes) {
    mode.setAttribute("aria-pressed", mode === button);
    document.getElementById(mode.getAttribute("aria-controls")).hidden = mode !== button;
  }
}));

for (const guide of document.querySelectorAll(".guide")) {
  const example = guide.querySelector(".example");
  const steps = guide.querySelectorAll(".step");
  let page = 0;
  function show(index) {
    page = (index + steps.length) % steps.length;
    steps.forEach((step, i) => {
      step.setAttribute("aria-pressed", i === page);
      document.getElementById(step.getAttribute("aria-controls")).hidden = i !== page;
    });
    example.dataset.page = String(page + 1);
    example.querySelector(".leaf-controls b").textContent = page + 1;
  }
  steps.forEach((step, index) => step.addEventListener("click", () => show(index)));
  guide.querySelectorAll("[data-move]").forEach(button => {
    button.addEventListener("click", () => show(page + Number(button.dataset.move)));
  });
}
