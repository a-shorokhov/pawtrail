const sample = document.querySelector(".sample");
const buttons = document.querySelectorAll(".switch button");
buttons.forEach(button => button.onclick = () => {
  buttons.forEach((option, index) => {
    sample.querySelectorAll(".sample-post")[index].hidden = option !== button;
    option.setAttribute("aria-pressed", button === option);
    document.getElementById(option.getAttribute("aria-controls")).hidden = option !== button;
  });
});

const hero = document.querySelector(".hero");
const allowTilt = matchMedia("(hover: hover) and (prefers-reduced-motion: no-preference)");
function updateTilt() {
  if (!allowTilt.matches) {
    hero.onpointermove = hero.onpointerleave = null;
    hero.style.removeProperty("--tilt");
    return;
  }
  hero.onpointermove = event => {
    const x = event.clientX / hero.offsetWidth - .5;
    const y = event.clientY / hero.offsetHeight - .5;
    hero.style.setProperty("--tilt", (x * 3 + y * 1.6) + "deg");
  };
  hero.onpointerleave = () => hero.style.setProperty("--tilt", "0deg");
}
updateTilt();
allowTilt.addEventListener("change", updateTilt);

const observer = new IntersectionObserver(([entry]) => {
  if (!entry.isIntersecting) return;
  sample.classList.add("visible");
  observer.disconnect();
}, {threshold: .35});
observer.observe(sample);
