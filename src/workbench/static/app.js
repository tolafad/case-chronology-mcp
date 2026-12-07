// Everything from the server is document-derived and untrusted: it only ever reaches the page
// through textContent / text nodes, never as markup.
"use strict";

const byId = (id) => document.getElementById(id);

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("The workbench is not reachable.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body && typeof body.detail === "string" ? body.detail : "request failed";
    throw new Error(`${detail} (${response.status})`);
  }
  return body;
}

async function loadDocuments() {
  const status = byId("documents-status");
  try {
    const { documents } = await api("/documents");
    for (const doc of documents) {
      const row = element("tr");
      row.append(element("td", doc.doc_id), element("td", doc.doc_type), element("td", doc.title));
      byId("documents-body").append(row);
    }
    status.textContent = `${documents.length} documents.`;
  } catch (error) {
    status.textContent = `Could not load documents: ${error.message}`;
  }
}

function dateText(version) {
  if (version.date === null) return "Undated";
  const flags = [];
  if (version.approximate) flags.push("approximate");
  if (version.ambiguous) flags.push("ambiguous date");
  if (version.precision !== "day") flags.push(`precision: ${version.precision}`);
  const suffix = flags.length ? ` (${flags.join(", ")})` : "";
  return `${version.date}${suffix}, written “${version.date_raw}”`;
}

// One cell holding every version, stacked in the same order in every column: none is preferred.
function versionsCell(entry, render) {
  const cell = element("td");
  for (const version of entry.versions) {
    const block = element("div", undefined, "version");
    render(version, block);
    cell.append(block);
  }
  return cell;
}

function statusCell(entry) {
  const cell = element("td");
  const label = entry.status === "CONFLICT" ? "CONFLICT – needs lawyer review" : entry.status;
  cell.append(element("span", label, "flag"));
  if (entry.related_entry_ids.length) {
    cell.append(element("span", `Related: ${entry.related_entry_ids.join(", ")}`, "quote"));
  }
  if (entry.notes) cell.append(element("span", entry.notes, "quote"));
  cell.append(element("span", `#${entry.entry_id}`, "quote"));
  return cell;
}

function entryRow(entry) {
  const row = element("tr");
  row.dataset.status = entry.status;
  row.append(
    versionsCell(entry, (v, block) => { block.textContent = dateText(v); }),
    statusCell(entry),
    versionsCell(entry, (v, block) => { block.textContent = v.description; }),
    versionsCell(entry, (v, block) => { block.textContent = v.people.join(", "); }),
    versionsCell(entry, (v, block) => {
      block.append(
        element("span", `${v.source.doc_id} ${v.source.location}`),
        element("span", `“${v.source.quote}”`, "quote"),
      );
    }),
  );
  return row;
}

async function buildChronology() {
  const button = byId("build");
  const status = byId("status");
  button.disabled = true;
  status.textContent = "Building the chronology…";
  // Clear first, so a failed rebuild never leaves an old table looking current.
  byId("result").hidden = true;
  byId("chronology-body").replaceChildren();
  try {
    const data = await api("/chronology/rows", { method: "POST" });
    byId("chronology-body").append(...data.entries.map(entryRow));
    byId("undated").textContent = data.undated_text;
    byId("flagged").textContent = data.flagged_text;
    byId("source-key").textContent = data.source_key;
    byId("result").hidden = false;
    status.textContent = data.entries.length
      ? `${data.entries.length} entries, ${data.stats.conflicts} in conflict.`
      : "No dated entries found.";
  } catch (error) {
    status.textContent = `Could not build the chronology: ${error.message}`;
  } finally {
    button.disabled = false;
  }
}

byId("build").addEventListener("click", buildChronology);
loadDocuments();
