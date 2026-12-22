"use strict";

const $ = selector => document.querySelector(selector);
const examples = new Map([
  ["CC(=O)Oc1ccccc1C(=O)O", "Aspirin"],
  ["CCO", "Ethanol"],
  ["Cn1c(=O)c2c(ncn2C)n(C)c1=O", "Caffeine"],
  ["CC(C)Cc1ccc(C(C)C(=O)O)cc1", "Ibuprofen"],
  ["CC(=O)Nc1ccc(O)cc1", "Paracetamol"],
]);
// Examples with the same molecular formula. Always let the user choose the structure.
const sugars = new Map([
  ["OC[C@H]1OC(O)[C@H](O)[C@@H](O)[C@@H]1O", "D-glucose"],
  ["OC[C@H]1O[C@](O)(CO)[C@@H](O)[C@@H]1O", "β-D-fructofuranose (fructose)"],
]);
const input = $("#smiles");
const detail = $("#detail");
let current;

function setTheme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  $("#theme use").setAttribute("href", dark ? "#sun" : "#moon");
  $("#theme").setAttribute("aria-pressed", String(dark));
}
// Preserve the theme selected before the rename.
if (localStorage.getItem("retroguide-theme") === null) {
  const previous = localStorage.getItem("retrox-theme");
  if (previous !== null) localStorage.setItem("retroguide-theme", previous);
}
setTheme(localStorage.getItem("retroguide-theme") === "dark");
$("#theme").onclick = () => {
  const dark = !document.documentElement.classList.contains("dark");
  localStorage.setItem("retroguide-theme", dark ? "dark" : "light");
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
  const name = molecule.name || examples.get(molecule.smiles) || sugars.get(molecule.smiles);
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
  $("#dialog-title").textContent = molecule.name || examples.get(molecule.smiles) || sugars.get(molecule.smiles) || "Molecular structure";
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

function node(tag, className, text) {
  const element = document.createElement(tag);
  element.className = className;
  if (text != null) element.textContent = text;
  return element;
}

function side(molecules, label) {
  const group = node("div", "side");
  group.append(node("div", "role", label));
  const items = node("div", "molecules");
  molecules.forEach((mol, index) => {
    if (index) items.append(node("span", "plus", "+"));
    const card = node("button", "compound");
    const image = node("img", "");
    image.src = mol.image;
    image.alt = "";
    card.append(image, node("span", "", mol.name || mol.formula));
    card.append(node("code", "", mol.smiles));
    card.title = "Inspect " + mol.smiles;
    card.setAttribute("aria-label", "Inspect " + (mol.name || mol.smiles));
    card.onclick = () => inspect(mol);
    items.append(card);
  });
  group.append(items);
  return group;
}

function scheme(step, source) {
  const box = node("div", "step");
  const equation = node("div", "equation");
  equation.append(side(step.reactants, "Reactants"), node("span", "arrow", "→"), side(step.products, "Products"));
  box.append(equation);
  if (step.agents.length) box.append(node("code", "agents", "Agents: " + step.agents.join(" + ")));
  const changes = node("div", "changes");
  if (step.bond_changes === null) {
    changes.textContent = "Matching atom labels are needed to compare bonds.";
  } else if (!step.bond_changes.length) {
    changes.textContent = "No bond changes among the mapped atoms.";
  } else {
    for (const change of step.bond_changes) {
      const atoms = change.atoms.map(n => step.shared_atoms[n] + n).join(" – ");
      const label = change.kind === "order changed" ? change.before + " → " + change.after : change.kind;
      const chip = node("span", change.kind.split(" ")[0]);
      chip.append(node("strong", "", label), document.createTextNode(atoms));
      changes.append(chip);
    }
  }
  box.append(changes);
  const details = node("details", "record");
  const inferred = step.mapping_source === "alkene-hydration-v1" || source === "rule";
  const mapping = (inferred ? "inferred · " : "") + step.mapping + " mapping";
  details.append(node("summary", "", "Reaction details · " + mapping));
  if (step.mapping === "partial") details.append(node("p", "", "Only pairs with labels on both sides were compared."));
  details.append(node("code", "", step.mapped_reaction_smiles || step.reaction_smiles));
  box.append(details);
  return box;
}

function renderReactions(data) {
  const labels = {rule:"Rule-based suggestion", dataset:"USPTO-50K",
    precedent:"Exact training match",
    input:"Your reaction", none:"No match"};
  $("#source").textContent = labels[data.source];
  $("#scheme").replaceChildren(...data.steps.map(step => scheme(step, data.source)));
  $("#note").textContent = data.note;
  $("#paging").hidden = data.source !== "dataset";
  $("#previous").hidden = data.row <= 1;
  $("#next").hidden = data.row >= data.total;
  $("#previous").onclick = () => run("", data.row - 1);
  $("#next").onclick = () => run("", data.row + 1);
}

async function run(smiles, row = null) {
  const status = $("#status");
  const controls = document.querySelectorAll("form input, form button, #examples button, #training, #paging button");
  controls.forEach(control => control.disabled = true);
  input.value = smiles;
  $("#training").setAttribute("aria-pressed", String(row !== null));
  document.querySelectorAll("#examples button").forEach(button => {
    button.setAttribute("aria-pressed", String(button.textContent === examples.get(smiles)));
  });
  $("#workspace").hidden = true;
  status.hidden = false;
  status.className = "";
  status.textContent = "Preparing structures…";
  const isReaction = row !== null || smiles.includes(">>") || smiles.split(">").length === 3;
  const url = isReaction ? "/api/reaction" : "/api/target?include_reactions=true";
  try {
    const formula = smiles.normalize("NFKC");
    if (!isReaction && /^c6h12o6$/i.test(formula)) {
      status.className = "choices";
      status.textContent = "C₆H₁₂O₆ gives the atom counts. Several structures share this formula. Choose an example or paste the exact SMILES.";
      const buttons = node("span", "sugar-options");
      for (const [structure, name] of sugars) {
        const button = node("button", "", name);
        button.onclick = () => run(structure);
        buttons.append(button);
      }
      status.append(buttons);
      return;
    }
    const response = row ? await fetch("/api/training?row=" + row) : await fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({smiles}),
    });
    const data = await response.json();
    if (response.status === 400 && !isReaction && /\d/.test(formula) && /^(?:[A-Z][a-z]?\d*)+$/.test(formula)) {
      throw new Error("This looks like a molecular formula. Enter a SMILES string showing the atom connections, such as CCO for ethanol.");
    }
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the SMILES string.");
    $("#workspace").classList.toggle("reaction-only", isReaction);
    $("#workspace aside").hidden = isReaction;
    $("#identity-panel").hidden = isReaction;
    if (row) input.value = data.steps[0].reaction_smiles;
    if (isReaction) {
      renderReactions(data);
      current = null;
    } else {
      const {reactions, ...target} = data;
      render(target);
      current = target;
      renderReactions(reactions);
    }
    status.hidden = true;
    $("#workspace").hidden = false;
  } catch (error) {
    status.className = "error";
    status.textContent = error instanceof TypeError || error instanceof SyntaxError
      ? "Check that the RetroGuide server is running and try again." : error.message;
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
  download("retroguide-target.json", new Blob([JSON.stringify(target, null, 2)], {type: "application/json"}));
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
$("#training").onclick = () => run("", 1);
run(examples.keys().next().value);
