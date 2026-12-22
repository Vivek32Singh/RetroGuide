"use strict";

const $ = selector => document.querySelector(selector);
const examples = new Map([
  ["CC(=O)Oc1ccccc1C(=O)O", "Aspirin"],
  ["Cn1c(=O)c2c(ncn2C)n(C)c1=O", "Caffeine"],
  ["CC(C)Cc1ccc(C(C)C(=O)O)cc1", "Ibuprofen"],
  ["CC(=O)Nc1ccc(O)cc1", "Paracetamol"],
]);
const input = $("#smiles");
const detail = $("#detail");
let current;

function setTheme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  $("#theme use").setAttribute("href", dark ? "#sun" : "#moon");
  $("#theme").setAttribute("aria-pressed", String(dark));
}
setTheme(localStorage.getItem("retrox-theme") === "dark");
$("#theme").onclick = () => {
  const dark = !document.documentElement.classList.contains("dark");
  localStorage.setItem("retrox-theme", dark ? "dark" : "light");
  setTheme(dark);
};
$("#help").onclick = () => $("#guide").showModal();
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.querySelector(".dismiss").onclick = () => dialog.close();
  dialog.onclick = event => {
    if (event.target === dialog) dialog.close();
  };
}

function moleculeCard(molecule) {
  const card = $("#molecule-card").content.cloneNode(true);
  const find = selector => card.querySelector(selector);
  find("img").src = molecule.image;
  find(".enlarge").onclick = () => inspect(molecule);
  const name = examples.get(molecule.smiles);
  find("h3").hidden = !name;
  if (name) find("h3").textContent = name;
  find(".formula").textContent = molecule.formula;
  find(".weight").textContent = molecule.weight.toFixed(2) + " g/mol";
  find("code").textContent = molecule.smiles;
  const copy = find(".copy");
  copy.onclick = async () => {
    const icon = copy.firstElementChild;
    try {
      await navigator.clipboard.writeText(molecule.smiles);
      copy.textContent = "Copied";
    } catch {
      copy.textContent = "Select text to copy";
    }
    setTimeout(() => copy.replaceChildren(icon), 1600);
  };
  return card;
}

function inspect(molecule) {
  $("#detail-content").replaceChildren(moleculeCard(molecule));
  detail.showModal();
}

function render(data) {
  $("#query").replaceChildren(moleculeCard(data));
  $("#canonical").textContent = data.canonical_cxsmiles;
  $("#inchikey").textContent = data.inchikey || "Unavailable";
  $("#components").textContent = data.components;
  $("#component-warning").hidden = data.components === 1;
}

async function run(smiles) {
  const status = $("#status");
  const controls = document.querySelectorAll("form input, form button, #examples button");
  controls.forEach(control => control.disabled = true);
  input.value = smiles;
  document.querySelectorAll("#examples button").forEach(button => {
    button.setAttribute("aria-pressed", String(button.textContent === examples.get(smiles)));
  });
  $("#workspace").hidden = true;
  status.hidden = false;
  status.className = "";
  status.textContent = "Preparing structure…";
  try {
    const response = await fetch("/api/target", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({smiles}),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the SMILES string.");
    render(data);
    current = data;
    status.hidden = true;
    $("#workspace").hidden = false;
  } catch (error) {
    status.className = "error";
    status.textContent = error instanceof TypeError || error instanceof SyntaxError
      ? "Check that the RetroX server is running and try again." : error.message;
  } finally {
    controls.forEach(control => control.disabled = false);
  }
}

function download(name, blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("#save-target").onclick = () => {
  const {image, ...target} = current;
  download("retrox-target.json", new Blob([JSON.stringify(target, null, 2)], {type: "application/json"}));
};
$("#target-form").onsubmit = event => {
  event.preventDefault();
  run(input.value.trim());
};
$("#clear").onclick = () => {
  input.value = "";
  input.focus();
};
for (const [smiles, name] of examples) {
  const button = document.createElement("button");
  button.textContent = name;
  button.onclick = () => run(smiles);
  $("#examples").append(button);
}
run(examples.keys().next().value);
