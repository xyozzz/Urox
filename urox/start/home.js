const $ = id => document.getElementById(id);
const clock = $("clock");
const nav = document.querySelector("nav");
const siteDialog = $("site-dialog");
const panel = $("panel");
const widgetDialog = $("widget-dialog");
const GITHUB = "M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z";
// Rough averages per blocked request. Shown as estimates.
const BYTES_PER_BLOCK = 58000;
const SECONDS_PER_BLOCK = 0.05;
let timer;
let config;
let defaults;
let isPrivate = false;
let imageId = "";
let editing = null;
let saveTimer;
let waiting = false;

const send = (name, detail = "") =>
  document.dispatchEvent(new CustomEvent(name, { detail }));

function time(timeZone) {
  return new Intl.DateTimeFormat(undefined, {
    hour: "2-digit", minute: "2-digit", timeZone,
    hourCycle: config?.clock24 === false ? "h12" : "h23",
  }).format(new Date());
}

function tick() {
  clearTimeout(timer);
  if (document.hidden) {
    return;
  }
  const now = new Date();
  clock.textContent = time();
  for (const node of document.querySelectorAll("[data-zone]")) {
    node.textContent = time(node.dataset.zone);
  }
  for (const node of document.querySelectorAll("[data-date]")) {
    node.textContent = countdown(node.dataset.date);
  }
  timer = setTimeout(tick, 60000 - (now.getTime() % 60000));
}

function scale(value, units) {
  let i = 0;
  while (i < units.length - 1 && value >= units[i][1]) {
    value /= units[i++][1];
  }
  const digits = i && value < 100 ? 1 : 0;
  return [value.toLocaleString(undefined, { maximumFractionDigits: digits }), units[i][0]];
}

function icon(host) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS(svg.namespaceURI, "path");
  const github = host == "github.com";
  svg.setAttribute("viewBox", github ? "0 0 16 16" : "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.toggle("solid", github);
  path.setAttribute("d", github ? GITHUB :
    "M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20ZM2 12h20M12 2c-6 6-6 14 0 20 6-6 6-14 0-20Z");
  svg.append(path);
  return svg;
}

function countdown(date) {
  const now = new Date();
  const [year, month, day] = date.split("-").map(Number);
  const days = Math.round((Date.UTC(year, month - 1, day) -
    Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000);
  if (!days) {
    return "Today";
  }
  const unit = Math.abs(days) == 1 ? "day" : "days";
  return days > 0 ? `${days} ${unit}` : `${-days} ${unit} ago`;
}

function webAddress(text) {
  const url = URL.parse(/^[a-z][a-z\d+.-]*:\/\//i.test(text) ? text : `https://${text}`);
  return ["http:", "https:"].includes(url?.protocol) ? url : null;
}

function flush() {
  if (waiting) {
    clearTimeout(saveTimer);
    waiting = false;
    send("UroxSave", JSON.stringify(config));
  }
}

function save() {
  if (isPrivate) {
    return;
  }
  clearTimeout(saveTimer);
  waiting = true;
  saveTimer = setTimeout(flush, 250);
}

/** Static HTML only. The page policy and the sandbox also block scripts. */
function safeHtml(source) {
  const doc = new DOMParser().parseFromString(source, "text/html");
  doc.querySelectorAll("script, link, meta, base, iframe, frame, object, embed")
    .forEach(node => node.remove());
  return '<!doctype html><meta http-equiv="x-dns-prefetch-control" content="off">' +
    `<style>:root{color-scheme:dark}body{margin:0;color:${config.colors.text};font:13px sans-serif}</style>` +
    doc.documentElement.outerHTML;
}

function widgetBody(widget) {
  const { type, value } = widget;
  if (type == "note") {
    const node = document.createElement("textarea");
    node.value = value;
    node.maxLength = 20000;
    node.placeholder = "Write here";
    node.setAttribute("aria-label", widget.title || "Note");
    node.addEventListener("input", () => {
      widget.value = node.value;
      save();
    });
    return node;
  }
  if (type == "links") {
    const node = document.createElement("div");
    for (const line of value.split("\n")) {
      const words = line.trim().split(/\s+/);
      const url = words[0] && webAddress(words.pop());
      if (url) {
        const link = document.createElement("a");
        link.href = url.href;
        link.textContent = words.join(" ") || url.hostname;
        node.append(link);
      }
    }
    return node;
  }
  if (type == "html") {
    const node = document.createElement("iframe");
    node.setAttribute("sandbox", "");
    node.title = widget.title || "Custom widget";
    node.style.height = `${widget.height}px`;
    node.srcdoc = safeHtml(value);
    return node;
  }
  const node = document.createElement("strong");
  node.dataset[type == "clock" ? "zone" : "date"] = value;
  return node;
}

function renderWidgets() {
  const box = $("widgets");
  box.replaceChildren(...config.widgets.map(widget => {
    const card = document.createElement("div");
    card.className = "widget";
    card.classList.toggle("wide", widget.wide);
    if (widget.title) {
      const title = document.createElement("h2");
      title.textContent = widget.title;
      card.append(title);
    }
    card.append(widgetBody(widget));
    return card;
  }));
  box.hidden = !config.widgets.length;
  tick();
}

function applyStyle() {
  const { style } = document.documentElement;
  for (const [name, value] of Object.entries(config.colors)) {
    style.setProperty(`--${name}`, value);
  }
  style.setProperty("--dim", config.dim / 100);
}

function applyVisibility() {
  clock.hidden = !config.clock;
  nav.hidden = !config.shortcuts;
  $("search").hidden = !config.search;
  $("stats").hidden = isPrivate || !config.stats || !config.show.length;
  for (const node of document.querySelectorAll("[data-stat]")) {
    node.hidden = !config.show.includes(node.dataset.stat);
  }
  tick();
}

function fillPanel() {
  for (const node of panel.querySelectorAll("[data-flag]")) {
    node.checked = config[node.dataset.flag];
  }
  for (const node of panel.querySelectorAll("[data-show]")) {
    node.checked = config.show.includes(node.dataset.show);
    node.disabled = !config.stats;
  }
  for (const node of panel.querySelectorAll("[data-color]")) {
    node.value = config.colors[node.dataset.color];
  }
  panel.querySelector('[data-flag="clock24"]').disabled = !config.clock &&
    !config.widgets.some(widget => widget.type == "clock");
  $("dim").value = config.dim;
  $("dim").disabled = $("remove-image").disabled = !imageId;
  $("widget-list").replaceChildren(...config.widgets.map((widget, index) => {
    const item = document.createElement("li");
    const name = document.createElement("span");
    const type = $("widget-type").querySelector(`[value="${widget.type}"]`).textContent;
    name.textContent = widget.title || type;
    const button = (label, title, action, disabled = false) => {
      const node = document.createElement("button");
      node.type = "button";
      node.textContent = label;
      node.disabled = disabled;
      node.setAttribute("aria-label", `${title} ${name.textContent}`);
      node.addEventListener("click", action);
      return node;
    };
    const change = () => {
      save();
      renderWidgets();
      fillPanel();
    };
    item.append(name,
      button("↑", "Move up", () => {
        config.widgets.splice(index - 1, 0, ...config.widgets.splice(index, 1));
        change();
      }, !index),
      button("Edit", "Edit", () => openWidget(widget)),
      button("×", "Remove", () => {
        if (confirm(`Remove "${name.textContent}"?`)) {
          config.widgets.splice(index, 1);
          change();
        }
      }));
    return item;
  }));
  $("add-widget").disabled = config.widgets.length >= 24;
}

function showFields() {
  const type = $("widget-type").value;
  for (const node of widgetDialog.querySelectorAll("[data-for]")) {
    node.hidden = !node.dataset.for.split(" ").includes(type);
  }
  $("widget-label").textContent = {
    note: "Text",
    links: "One link per line: name, then address",
    html: "HTML and CSS. Scripts, links and online content are blocked.",
  }[type] ?? "";
}

function openWidget(widget) {
  editing = widget;
  widgetDialog.querySelector("form").reset();
  $("widget-error").textContent = "";
  if (!$("widget-zone").length) {
    $("widget-zone").append(...Intl.supportedValuesOf("timeZone").map(zone =>
      new Option(zone.replaceAll("_", " "), zone)));
  }
  $("widget-zone").value = Intl.DateTimeFormat().resolvedOptions().timeZone;
  $("widget-height").value = widget?.height ?? 160;
  if (widget) {
    $("widget-type").value = widget.type;
    $("widget-title").value = widget.title;
    $("widget-wide").checked = widget.wide;
    $({ countdown: "widget-date", clock: "widget-zone" }[widget.type] ?? "widget-text")
      .value = widget.value;
  }
  $("widget-type").disabled = !!widget;
  showFields();
  widgetDialog.showModal();
}

/** Resize and re-encode, which also removes the photo's metadata. */
async function encodeImage(file) {
  const bitmap = await createImageBitmap(file);
  const ratio = Math.min(1, 2560 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bitmap.width * ratio));
  canvas.height = Math.max(1, Math.round(bitmap.height * ratio));
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", 0.85).split(",")[1];
}

function render() {
  nav.querySelectorAll(".site").forEach(node => node.remove());
  for (const site of config.sites) {
    const item = document.createElement("div");
    const link = document.createElement("a");
    const tile = document.createElement("span");
    const remove = document.createElement("button");
    item.className = "site";
    tile.className = "tile";
    tile.append(icon(new URL(site.url).hostname));
    link.href = site.url;
    link.append(tile, site.name);
    remove.type = "button";
    remove.textContent = "×";
    remove.setAttribute("aria-label", `Remove ${site.name}`);
    remove.addEventListener("click", () => {
      config.sites = config.sites.filter(other => other != site);
      save();
      render();
      $("add").focus();
    });
    item.append(link, remove);
    nav.insertBefore(item, $("add"));
  }
  $("add").hidden = config.sites.length >= 12;
}

document.addEventListener("UroxData", event => {
  const data = JSON.parse(event.detail);
  // Keep edits made while this reply was on its way.
  if (!waiting) {
    config = data.config;
  }
  defaults = data.defaults;
  isPrivate = data.isPrivate;
  if (data.image) {
    document.documentElement.style.setProperty(
      "--image", `url("data:image/jpeg;base64,${data.image}")`);
  }
  imageId = data.imageId;
  document.documentElement.toggleAttribute("data-image", !!imageId);
  $("engine").replaceChildren(...data.engines.map(({ id, name }) =>
    new Option(name, id, false, id == data.engine)));
  const engine = data.engines.find(({ id }) => id == data.engine)?.name;
  document.querySelector("#search input").setAttribute(
    "aria-label", engine ? `Search ${engine}` : "Search the web");
  if (data.blocked !== null) {
    $("count").textContent = data.blocked.toLocaleString();
    [$("data").textContent, $("data-unit").textContent] = scale(
      data.blocked * BYTES_PER_BLOCK, [["B", 1000], ["KB", 1000], ["MB", 1000], ["GB"]]);
    [$("saved").textContent, $("saved-unit").textContent] = scale(
      data.blocked * SECONDS_PER_BLOCK, [["Seconds", 60], ["Minutes", 60], ["Hours"]]);
  }
  applyStyle();
  applyVisibility();
  render();
  renderWidgets();
  fillPanel();
});

for (const dialog of document.querySelectorAll("dialog")) {
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
}
$("search").addEventListener("submit", event => {
  event.preventDefault();
  flush();
  send("UroxSearch", event.target.elements.q.value);
});
$("add").addEventListener("click", () => {
  siteDialog.querySelector("form").reset();
  $("site-error").textContent = "";
  siteDialog.showModal();
});
siteDialog.querySelector("form").addEventListener("submit", event => {
  event.preventDefault();
  const url = webAddress($("site-url").value.trim());
  const name = $("site-name").value.trim();
  if (!name || !url) {
    $("site-error").textContent = "Enter a name and a web address.";
    return;
  }
  config.sites.push({ name, url: url.href });
  save();
  render();
  siteDialog.close();
});

// Private windows never save, so they only link to the browser settings.
$("settings").addEventListener("click", () => {
  if (isPrivate) {
    send("UroxSettings");
  } else if (config) {
    fillPanel();
    panel.showModal();
  }
});
$("browser-settings").addEventListener("click", () => send("UroxSettings"));
panel.addEventListener("input", ({ target }) => {
  const { flag, show, color } = target.dataset;
  if (flag) {
    config[flag] = target.checked;
  } else if (show) {
    config.show = target.checked ? [...config.show, show] :
      config.show.filter(name => name != show);
  } else if (color) {
    config.colors[color] = target.value;
  } else if (target.id == "dim") {
    config.dim = Number(target.value);
  } else {
    return;
  }
  save();
  applyStyle();
  applyVisibility();
  if (color == "text") {
    renderWidgets();
  }
  if (flag) {
    fillPanel();
  }
});
$("reset-colors").addEventListener("click", () => {
  config.colors = { ...defaults.colors };
  save();
  applyStyle();
  renderWidgets();
  fillPanel();
});
$("engine").addEventListener("change", () => send("UroxEngine", $("engine").value));
$("pick-image").addEventListener("click", () => $("image-file").click());
$("remove-image").addEventListener("click", () => send("UroxImage"));
$("image-file").addEventListener("change", async () => {
  const [file] = $("image-file").files;
  $("image-file").value = "";
  $("image-error").textContent = "";
  if (file) {
    try {
      send("UroxImage", await encodeImage(file));
    } catch {
      $("image-error").textContent = "This image could not be opened.";
    }
  }
});

$("add-widget").addEventListener("click", () => openWidget(null));
$("widget-type").addEventListener("change", showFields);
widgetDialog.querySelector("form").addEventListener("submit", event => {
  event.preventDefault();
  const type = $("widget-type").value;
  const value = $({ countdown: "widget-date", clock: "widget-zone" }[type] ??
    "widget-text").value;
  if (!value && type != "note") {
    $("widget-error").textContent = "Fill in the widget first.";
    return;
  }
  const widget = {
    type, value,
    title: $("widget-title").value.trim(),
    wide: $("widget-wide").checked,
    height: Math.min(600, Math.max(60, Number($("widget-height").value) || 160)),
  };
  if (editing) {
    Object.assign(editing, widget);
  } else {
    config.widgets.push(widget);
  }
  save();
  renderWidgets();
  fillPanel();
  widgetDialog.close();
});

// Another tab may have changed the page. Never replace text being typed.
function refresh() {
  if (config && !document.hidden && !waiting &&
      !document.querySelector("dialog[open]") &&
      document.activeElement?.localName != "textarea") {
    send("UroxLoad", imageId);
  }
}
window.addEventListener("focus", refresh);
window.addEventListener("pagehide", flush);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    flush();
  }
  tick();
  refresh();
});
tick();
