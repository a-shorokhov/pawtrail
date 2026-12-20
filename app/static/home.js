const buttons = document.querySelectorAll(".switch button");
buttons.forEach(button => button.onclick = () => {
  buttons.forEach(option => {
    option.setAttribute("aria-pressed", button === option);
    document.getElementById(option.getAttribute("aria-controls")).hidden = option !== button;
  });
});

const hero = document.querySelector(".hero");
if (matchMedia("(hover: hover) and (prefers-reduced-motion: no-preference)").matches) {
  hero.onpointermove = event => {
    const x = event.clientX / hero.offsetWidth - .5;
    const y = event.clientY / hero.offsetHeight - .5;
    hero.style.setProperty("--tilt", (x * 3 + y * 1.6) + "deg");
  };
  hero.onpointerleave = () => hero.style.setProperty("--tilt", "0deg");
}
