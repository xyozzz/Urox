/* Start page settings. Kept in a profile file, because preferences are shared
 * with every content process. All input comes from a content process. */

const lazy = {};
ChromeUtils.defineESModuleGetters(lazy, {
  SearchService: "moz-src:///toolkit/components/search/SearchService.sys.mjs",
});

const COLORS = {
  page: "#5b5c63",
  text: "#ffffff",
  tile: "#a0a1a8",
  card: "#3b3b3f",
  field: "#222222",
  accent: "#6b6ff2",
};
const STATS = ["count", "data", "saved"];
const WIDGETS = ["note", "links", "countdown", "clock", "html"];
const MAX_IMAGE = 6 * 1024 * 1024;

const text = (value, length) =>
  typeof value == "string" ? value.slice(0, length) : "";
const flag = (value, fallback) =>
  typeof value == "boolean" ? value : fallback;
const number = (value, low, high, fallback) =>
  Number.isFinite(value) ? Math.min(high, Math.max(low, value)) : fallback;
const list = value => (Array.isArray(value) ? value : []);

function clean(raw) {
  const data = raw && typeof raw == "object" ? raw : {};
  const colors = {};
  for (const [name, fallback] of Object.entries(COLORS)) {
    const value = data.colors?.[name];
    colors[name] = /^#[0-9a-f]{6}$/i.test(value) ? value : fallback;
  }
  return {
    clock: flag(data.clock, true),
    clock24: flag(data.clock24, true),
    shortcuts: flag(data.shortcuts, true),
    search: flag(data.search, true),
    stats: flag(data.stats, true),
    show: Array.isArray(data.show)
      ? STATS.filter(name => data.show.includes(name))
      : STATS,
    colors,
    dim: number(data.dim, 0, 80, 0),
    sites: list(data.sites)
      .slice(0, 12)
      .map(site => ({
        name: text(site?.name, 40),
        url: URL.parse(text(site?.url, 2000)),
      }))
      .filter(({ url }) => ["http:", "https:"].includes(url?.protocol))
      .map(({ name, url }) => ({ name, url: url.href })),
    widgets: list(data.widgets)
      .slice(0, 24)
      .filter(widget => WIDGETS.includes(widget?.type))
      .map(widget => ({
        type: widget.type,
        title: text(widget.title, 60),
        value: text(widget.value, 20000),
        wide: flag(widget.wide, false),
        height: number(widget.height, 60, 600, 160),
      })),
  };
}

export const UroxHome = {
  _queue: Promise.resolve(),

  _path(name) {
    return PathUtils.join(PathUtils.profileDir, name);
  },

  /** Run file operations in order, so a read sees every earlier save. */
  _next(task) {
    const result = this._queue.then(task);
    this._queue = result.catch(console.error);
    return result;
  },

  async _read() {
    let data;
    try {
      data = await IOUtils.readJSON(this._path("urox-home.json"));
    } catch (error) {
      if (error.name != "NotFoundError") {
        console.error("Start page settings are unreadable", error);
      }
      data = {};
    }
    if (!data.sites) {
      try {
        data.sites = JSON.parse(Services.prefs.getStringPref("urox.sites", "[]"));
      } catch {}
    }
    return clean(data);
  },

  /** @param {string} knownImage The image version the page already has. */
  async load(isPrivate, knownImage) {
    const result = await this._next(async () => {
      const config = await this._read();
      const path = this._path("urox-home.jpg");
      let image = null;
      let imageId = "";
      try {
        imageId = String((await IOUtils.stat(path)).lastModified);
        if (imageId != knownImage) {
          image = (await IOUtils.read(path)).toBase64();
        }
      } catch (error) {
        if (error.name != "NotFoundError") {
          console.error(error);
        }
      }
      return { config, defaults: { colors: COLORS }, image, imageId, isPrivate };
    });
    try {
      const engine = isPrivate
        ? await lazy.SearchService.getDefaultPrivate()
        : await lazy.SearchService.getDefault();
      result.engine = engine.id;
      result.engines = (await lazy.SearchService.getVisibleEngines()).map(
        ({ id, name }) => ({ id, name })
      );
    } catch (error) {
      console.error(error);
      result.engines = [];
    }
    return result;
  },

  save(json) {
    const config = clean(JSON.parse(json));
    return this._next(async () => {
      const path = this._path("urox-home.json");
      await IOUtils.writeJSON(path, config, { tmpPath: path + ".tmp" });
      Services.prefs.clearUserPref("urox.sites");
    });
  },

  /** @param {string} data Base64 JPEG, or empty to remove the image. */
  saveImage(data) {
    const path = this._path("urox-home.jpg");
    if (!data) {
      return this._next(() => IOUtils.remove(path, { ignoreAbsent: true }));
    }
    if (typeof data != "string" || data.length > (MAX_IMAGE * 4) / 3) {
      throw new Error("Background image is too large");
    }
    const bytes = Uint8Array.fromBase64(data);
    if (bytes[0] != 0xff || bytes[1] != 0xd8 || bytes[2] != 0xff) {
      throw new Error("Background image is not a JPEG");
    }
    return this._next(() => IOUtils.write(path, bytes, { tmpPath: path + ".tmp" }));
  },

  async setEngine(id) {
    const engine = (await lazy.SearchService.getVisibleEngines()).find(
      other => other.id == id
    );
    if (engine) {
      await lazy.SearchService.setDefault(
        engine,
        lazy.SearchService.CHANGE_REASON.USER
      );
    }
  },

  async search(browser, query, isPrivate) {
    const words = text(query, 2000).trim();
    if (!words) {
      return;
    }
    const engine = isPrivate
      ? await lazy.SearchService.getDefaultPrivate()
      : await lazy.SearchService.getDefault();
    const { uri, postData } = engine.getSubmission(words);
    browser.loadURI(uri, {
      postData,
      triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal(),
    });
  },
};
