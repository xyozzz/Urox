"""Use the locally built app metadata with the upstream Linux artifact."""
import argparse
from pathlib import Path

from brand import NAME


def install(objdir):
    binary_dir = objdir.resolve() / "dist/bin"
    metadata = (binary_dir / "application.ini").read_text()
    if f"Name={NAME}\n" not in metadata or not (binary_dir / "firefox").is_file():
        raise ValueError("Expected a branded Linux artifact build")
    target = binary_dir / "browser/application.ini"
    target.write_text(metadata.replace("Vendor=Mozilla\n", f"Vendor={NAME} Project\n"))
    launcher = binary_dir / NAME.lower()
    if launcher.exists() and not launcher.read_bytes().startswith(b"#!/bin/sh\n# Artifact launcher"):
        raise FileExistsError(launcher)
    launcher.write_text("""#!/bin/sh
# Artifact launcher
set -eu
bin=$(dirname "$(realpath "$0")")
exec "$bin/firefox" -app "$bin/browser/application.ini" "$@"
""")
    launcher.chmod(0o755)
    print(launcher)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("objdir", type=Path)
    install(parser.parse_args().objdir)
