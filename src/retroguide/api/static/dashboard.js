"use strict";

const $ = selector => document.querySelector(selector);
const examples = new Map([
  ["CC(=O)Oc1ccccc1C(=O)O", "Aspirin"],
  ["Cn1c(=O)c2c(ncn2C)n(C)c1=O", "Caffeine"],
  ["CC(C)Cc1ccc(C(C)C(=O)O)cc1", "Ibuprofen"],
  ["CC(=O)Nc1ccc(O)cc1", "Paracetamol"],
]);
const input = $("#smiles");
const limit = $("#limit");
const detail = $("#detail");
const percent = n => (n * 100).toFixed(2) + "%";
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

function inspect(molecule, rank) {
  $("#dialog-title").textContent = rank ? "Match " + rank + " · " + percent(molecule.score) : "Query molecule";
  $("#detail-content").replaceChildren(moleculeCard(molecule));
  $("#reuse").hidden = !rank;
  $("#reuse").onclick = () => {
    detail.close();
    run(molecule.smiles);
    window.scrollTo(0, 0);
  };
  detail.showModal();
}

function render(data) {
  $("#record-count").textContent = data.count.toLocaleString("en-US") + " records";
  $("#query").replaceChildren(moleculeCard(data.query));
  $("#total").textContent = data.matches.length;
  $("#empty").hidden = data.matches.length > 0;
  $("#export").disabled = data.matches.length === 0;
  const rows = data.matches.map((match, index) => {
    const row = $("#match-row").content.firstElementChild.cloneNode(true);
    row.querySelector(".rank").textContent = index + 1;
    row.querySelector("img").src = match.image;
    row.querySelector(".formula").textContent = match.formula;
    row.querySelector("strong").textContent = percent(match.score);
    row.querySelector(".track div").style.width = percent(match.score);
    row.querySelector("button").setAttribute("aria-label", "Inspect match " + (index + 1));
    row.onclick = () => inspect(match, index + 1);
    return row;
  });
  $("#matches").replaceChildren(...rows);
}

async function run(smiles) {
  const status = $("#status");
  const controls = document.querySelectorAll("form input, form button, form select, #examples button");
  controls.forEach(control => control.disabled = true);
  input.value = smiles;
  document.querySelectorAll("#examples button").forEach(button => {
    button.setAttribute("aria-pressed", String(button.textContent === examples.get(smiles)));
  });
  $("#workspace").hidden = true;
  status.hidden = false;
  status.className = "";
  status.textContent = "Searching the local dataset…";
  try {
    const response = await fetch("/api/search", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({smiles, top_k: Number(limit.value)}),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the SMILES and result count.");
    render(data);
    current = data;
    status.hidden = true;
    $("#workspace").hidden = false;
  } catch (error) {
    status.className = "error";
    status.textContent = error instanceof TypeError || error instanceof SyntaxError
      ? "Search unavailable. Check that the RetroX server is running and try again." : error.message;
  } finally {
    controls.forEach(control => control.disabled = false);
  }
}

$("#export").onclick = () => {
  const rows = current.matches.map((m, i) => [i + 1, m.formula, percent(m.score), m.smiles]);
  rows.unshift(["Rank", "Molecular formula", "Similarity score", "SMILES"]);
  const csv = rows.map(row => row.map(v => '"' + String(v).replaceAll('"', '""') + '"').join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], {type: "text/csv;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "retrox-matches.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

$("#search-form").onsubmit = event => {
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
