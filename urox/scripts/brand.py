"""Generate Linux branding and a mozconfig fragment from one product name."""
from filecmp import cmp
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory


NAME = "Urox"
PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT.parent / "browser/branding/unofficial"
BRANDING = PROJECT / "branding"


def generate():
    """Replace only changed files. New timestamps would force a full rebuild."""
    with TemporaryDirectory() as directory:
        new = Path(directory)
        render(new)
        for source in filter(Path.is_file, new.rglob("*")):
            target = BRANDING / source.relative_to(new)
            if not target.is_file() or not cmp(source, target, shallow=False):
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(source, target)


def render(output):
    from PIL import Image

    for folder in ("content", "locales/en-US", "pref"):
        (output / folder).mkdir(parents=True, exist_ok=True)
    for path in ("content/jar.mn", "content/moz.build", "content/aboutDialog.css",
                 "locales/jar.mn", "locales/moz.build", "pref/firefox-branding.js"):
        copyfile(SOURCE / path, output / path)

    with (output / "content/jar.mn").open("a") as jar:
        for ext in ("html", "css", "js"):
            jar.write(f"  content/branding/home.{ext} (/urox/start/home.{ext})\n")
        jar.write("  content/branding/UroxHome.sys.mjs (/urox/start/UroxHome.sys.mjs)\n")
        jar.write("  content/branding/toolbar.css (/urox/start/toolbar.css)\n")
        for name in ("bookmark", "bookmark-filled"):
            jar.write(f"  content/branding/{name}.svg (/urox/icons/{name}.svg)\n")

    build = (SOURCE / "moz.build").read_text()
    (output / "moz.build").write_text(
        build.replace("../branding-common.mozbuild", "/browser/branding/branding-common.mozbuild")
        + '\nJS_PREFERENCE_FILES += ["/urox/desktop.js"]\n'
        + 'FINAL_TARGET_FILES[".."].distribution += ["/urox/policies.json"]\n'
    )
    (output / "configure.sh").write_text(f"MOZ_APP_DISPLAYNAME={NAME}\n")
    (output / "mozconfig").write_text(
        "ac_add_options --enable-urox\n"
        "ac_add_options --with-branding=urox/branding\n"
        f"ac_add_options --with-app-basename={NAME}\n"
    )
    locale = output / "locales/en-US"
    terms = ["brand-shorter-name", "brand-short-name", "brand-shortcut-name",
             "brand-full-name", "brand-product-name", "vendor-short-name"]
    (locale / "brand.ftl").write_text(
        "".join(f"-{term} = {NAME}\n" for term in terms) + 'trademarkInfo = { " " }\n'
    )
    (locale / "brand.properties").write_text(
        "".join(f"{key}={NAME}\n" for key in ("brandShorterName", "brandShortName", "brandFullName"))
    )
    content = output / "content"
    for filename in ("about-logo.svg", "document_pdf.svg"):
        copyfile(PROJECT / "icons/urox.svg", content / filename)
    wordmark = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 88">'
                '<text x="5" y="68" font-family="sans-serif" font-size="76" '
                f'font-weight="bold" fill="#ffffff">{NAME}</text></svg>')
    for filename in ("about-wordmark.svg", "firefox-wordmark.svg"):
        (content / filename).write_text(wordmark)

    # The icon has hand-drawn small sizes. Scale only sizes it does not contain.
    icon = Image.open(PROJECT / "icons/urox.ico")
    sizes = {size[0] for size in icon.info["sizes"]}
    for size in (16, 22, 24, 32, 48, 64, 128, 256):
        source = size if size in sizes else 48
        image = icon.ico.getimage((source, source)).convert("RGBA")
        if source != size:
            image = image.resize((size, size), Image.Resampling.LANCZOS)
        image.save(output / f"default{size}.png")
    copyfile(PROJECT / "icons/urox.ico", output / "document.ico")
    copyfile(output / "default128.png", content / "about-logo.png")
    copyfile(output / "default256.png", content / "about-logo@2x.png")


if __name__ == "__main__":
    generate()
