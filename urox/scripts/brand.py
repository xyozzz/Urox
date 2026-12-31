"""Generate Linux branding and a mozconfig fragment from one product name."""
from pathlib import Path
from shutil import copyfile


NAME = "Urox"
PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT.parent / "browser/branding/unofficial"
OUTPUT = PROJECT / "branding"


def generate():
    from PIL import Image, ImageDraw

    for folder in ("content", "locales/en-US", "pref"):
        (OUTPUT / folder).mkdir(parents=True, exist_ok=True)
    for path in ("content/jar.mn", "content/moz.build", "content/aboutDialog.css",
                 "locales/jar.mn", "locales/moz.build", "pref/firefox-branding.js"):
        copyfile(SOURCE / path, OUTPUT / path)

    with (OUTPUT / "content/jar.mn").open("a") as jar:
        for ext in ("html", "css", "js"):
            jar.write(f"  content/branding/home.{ext} (/urox/start/home.{ext})\n")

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
    mark = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            '<rect width="64" height="64" rx="15" fill="#101826"/>'
            '<rect x="15" y="15" width="34" height="34" rx="5" fill="none" '
            'stroke="#89ead5" stroke-width="6"/></svg>')
    for filename in ("about-logo.svg", "document_pdf.svg"):
        (content / filename).write_text(mark)
    wordmark = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 88">'
                '<text x="5" y="68" font-family="sans-serif" font-size="76" '
                f'font-weight="bold" fill="#89ead5">{NAME}</text></svg>')
    for filename in ("about-wordmark.svg", "firefox-wordmark.svg"):
        (content / filename).write_text(wordmark)

    icon = Image.new("RGBA", (512, 512))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((0, 0, 511, 511), radius=120, fill="#101826")
    draw.rounded_rectangle((96, 96, 415, 415), radius=64, outline="#89ead5", width=48)
    for size in (16, 22, 24, 32, 48, 64, 128, 256):
        icon.resize((size, size), Image.Resampling.LANCZOS).save(OUTPUT / f"default{size}.png")
    icon.save(OUTPUT / "document.ico")
    copyfile(OUTPUT / "default128.png", content / "about-logo.png")
    copyfile(OUTPUT / "default256.png", content / "about-logo@2x.png")


if __name__ == "__main__":
    generate()
