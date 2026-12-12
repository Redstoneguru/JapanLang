// The tutor's Prospects table: Tabulator (MIT) with sorting, paging, group tick boxes
// and a search box. Names and emails come from the public booking form, so they're
// always added as text, never as HTML.
import {
  Tabulator, FormatModule, SortModule, FilterModule, PageModule, ResizeTableModule, ResponsiveLayoutModule,
} from "tabulator-tables";
import "tabulator-tables/dist/css/tabulator_simple.css";

Tabulator.registerModule([FormatModule, SortModule, FilterModule, PageModule, ResizeTableModule, ResponsiveLayoutModule]);

const DATE = { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" };

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// Times in the tutor's zone from their booking settings, like the rest of the site.
function when(iso) {
  return new Date(iso).toLocaleString(undefined, { ...DATE, timeZone: document.body.dataset.showZone || undefined });
}

function nameCell(cell) {
  const { name, email, url } = cell.getRow().getData();
  const box = el("div");
  const link = el("a", name);
  link.href = url;
  box.append(link, el("div", email, "faint"));
  return box;
}

const trialCell = (cell) => (cell.getValue() ? el("span", when(cell.getValue())) : el("span", "—", "faint"));
const groupCell = (cell) => el("span", cell.getRow().getData().group_label, `tag group-${cell.getValue()}`);
const statusCell = (cell) => el("span", cell.getValue(), cell.getRow().getData().is_new ? "tag accent" : "tag");

// Empty trial times always sort last.
function byTime(a, b, aRow, bRow, column, dir) {
  if (!a || !b) return (!a - !b) * (dir === "asc" ? 1 : -1);
  return Date.parse(a) - Date.parse(b);
}

const COLUMNS = [
  { title: "Name", field: "name", formatter: nameCell, minWidth: 200, widthGrow: 3, responsive: 0 },
  { title: "Group", field: "group", formatter: groupCell, minWidth: 190, widthGrow: 2, responsive: 1 },
  { title: "Trial", field: "trial", formatter: trialCell, sorter: byTime, minWidth: 190, widthGrow: 2, responsive: 0 },
  { title: "Level", field: "level", minWidth: 150, widthGrow: 2, responsive: 3 },
  { title: "Status", field: "status", formatter: statusCell, minWidth: 150, responsive: 2 },
];

function matcher(controls) {
  const shown = new Set([...controls.groups].filter((box) => box.checked).map((box) => box.value));
  const words = controls.search.value.trim().toLowerCase();
  return (row) => shown.has(row.group) && (!words || `${row.name} ${row.email}`.toLowerCase().includes(words));
}

export function mountProspectTable(target, rows, controls) {
  const table = new Tabulator(target, {
    data: rows, columns: COLUMNS, layout: "fitColumns", responsiveLayout: "hide",
    pagination: true, paginationSize: 50, paginationCounter: "rows",
    placeholder: "Nobody here. Tick another group above to see more.",
  });
  const refilter = () => table.setFilter(matcher(controls));
  table.on("tableBuilt", refilter);
  controls.groups.forEach((box) => box.addEventListener("change", refilter));
  controls.search.addEventListener("input", refilter);
  return table;
}
