const $ = id => document.getElementById(id);
const clock = document.querySelector("time");
const nav = document.querySelector("nav");
const dialog = document.querySelector("dialog");
const hours = new Intl.DateTimeFormat(undefined, {
  hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const GITHUB = "M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z";
// Rough averages per blocked request. Shown as estimates.
const BYTES_PER_BLOCK = 58000;
const SECONDS_PER_BLOCK = 0.05;
let timer;
let sites = [];

function tick() {
  clearTimeout(timer);
  if (document.hidden) {
    return;
  }
  const now = new Date();
  clock.textContent = hours.format(now);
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

function save() {
  document.dispatchEvent(new CustomEvent("UroxSaveSites", { detail: JSON.stringify(sites) }));
}

function render() {
  nav.querySelectorAll(".site").forEach(node => node.remove());
  for (const site of sites) {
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
      sites = sites.filter(other => other != site);
      save();
      render();
      $("add").focus();
    });
    item.append(link, remove);
    nav.insertBefore(item, $("add"));
  }
  $("add").hidden = sites.length >= 12;
}

document.addEventListener("UroxData", event => {
  const { sites: list, blocked } = JSON.parse(event.detail);
  sites = list;
  render();
  if (blocked === null) {
    return;
  }
  $("count").textContent = blocked.toLocaleString();
  [$("data").textContent, $("data-unit").textContent] = scale(
    blocked * BYTES_PER_BLOCK, [["B", 1000], ["KB", 1000], ["MB", 1000], ["GB"]]);
  [$("saved").textContent, $("saved-unit").textContent] = scale(
    blocked * SECONDS_PER_BLOCK, [["Seconds", 60], ["Minutes", 60], ["Hours"]]);
  $("stats").hidden = false;
});

$("add").addEventListener("click", () => {
  dialog.querySelector("form").reset();
  $("site-error").textContent = "";
  dialog.showModal();
});
$("cancel").addEventListener("click", () => dialog.close());
$("settings").addEventListener("click", () =>
  document.dispatchEvent(new CustomEvent("UroxSettings")));
dialog.querySelector("form").addEventListener("submit", event => {
  event.preventDefault();
  const text = $("site-url").value.trim();
  const url = URL.parse(/^[a-z][a-z\d+.-]*:\/\//i.test(text) ? text : `https://${text}`);
  const name = $("site-name").value.trim();
  if (!name || !url || !["http:", "https:"].includes(url.protocol)) {
    $("site-error").textContent = "Enter a name and a web address.";
    return;
  }
  sites.push({ name, url: url.href });
  save();
  render();
  dialog.close();
});
document.addEventListener("visibilitychange", tick);
tick();
