"""Generate Linux branding and a mozconfig fragment from one product name."""
from pathlib import Path
from shutil import copyfile


NAME = "Urox"
PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT.parent / "browser/branding/unofficial"
OUTPUT = PROJECT / "branding"


def generate():
    from PIL import Image

    for folder in ("content", "locales/en-US", "pref"):
        (OUTPUT / folder).mkdir(parents=True, exist_ok=True)
    for path in ("content/jar.mn", "content/moz.build", "content/aboutDialog.css",
                 "locales/jar.mn", "locales/moz.build", "pref/firefox-branding.js"):
        copyfile(SOURCE / path, OUTPUT / path)

    with (OUTPUT / "content/jar.mn").open("a") as jar:
        for ext in ("html", "css", "js"):
            jar.write(f"  content/branding/home.{ext} (/urox/start/home.{ext})\n")
        for name in ("bookmark", "bookmark-filled"):
            jar.write(f"  content/branding/{name}.svg (/urox/icons/{name}.svg)\n")

    build = (SOURCE / "moz.build").read_text()
    (OUTPUT / "moz.build").write_text(
        build.replace("../branding-common.mozbuild", "/browser/branding/branding-common.mozbuild")
        + '\nJS_PREFERENCE_FILES += ["/urox/desktop.js"]\n'
        + 'FINAL_TARGET_FILES[".."].distribution += ["/urox/policies.json"]\n'
    )
    (OUTPUT / "configure.sh").write_text(f"MOZ_APP_DISPLAYNAME={NAME}\n")
    (OUTPUT / "mozconfig").write_text(
        "ac_add_options --enable-urox\n"
        "ac_add_options --with-branding=urox/branding\n"
        f"ac_add_options --with-app-basename={NAME}\n"
    )
    locale = OUTPUT / "locales/en-US"
    terms = ["brand-shorter-name", "brand-short-name", "brand-shortcut-name",
             "brand-full-name", "brand-product-name", "vendor-short-name"]
    (locale / "brand.ftl").write_text(
        "".join(f"-{term} = {NAME}\n" for term in terms) + 'trademarkInfo = { " " }\n'
    )
    (locale / "brand.properties").write_text(
        "".join(f"{key}={NAME}\n" for key in ("brandShorterName", "brandShortName", "brandFullName"))
    )
    content = OUTPUT / "content"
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
        image.save(OUTPUT / f"default{size}.png")
    copyfile(PROJECT / "icons/urox.ico", OUTPUT / "document.ico")
    copyfile(OUTPUT / "default128.png", content / "about-logo.png")
    copyfile(OUTPUT / "default256.png", content / "about-logo@2x.png")


if __name__ == "__main__":
    generate()
