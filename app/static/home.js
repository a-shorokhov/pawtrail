const sample = document.querySelector(".sample");
const buttons = document.querySelectorAll(".switch button");
buttons.forEach(button => button.onclick = () => {
  buttons.forEach((option, index) => {
    sample.querySelectorAll(".sample-post")[index].hidden = option !== button;
    option.setAttribute("aria-pressed", button === option);
    document.getElementById(option.getAttribute("aria-controls")).hidden = option !== button;
  });
});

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

const observer = new IntersectionObserver(([entry]) => {
  if (!entry.isIntersecting) return;
  sample.classList.add("visible");
  observer.disconnect();
}, {threshold: .35});
observer.observe(sample);
