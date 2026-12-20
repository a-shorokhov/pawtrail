import {copyButton} from "./base.js";
import {setupForm} from "./forms.js";

setupForm(document.querySelector("#editor form"), result => {
  for (const type of ["public", "manage"]) {
    const section = document.querySelector(".share." + type);
    const input = section.querySelector("input");
    input.value = new URL(result[type + "_url"], location.origin).href;
    section.querySelector("a").href = input.value;
    copyButton(section.querySelector("button"), input);
  }
});
