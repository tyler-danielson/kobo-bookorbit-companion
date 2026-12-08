"""Build an account-independent, reproducible install ZIP from an allowlist."""
from hashlib import sha256
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = (
    "koreader/plugins/bookorbitrequests.koplugin/_meta.lua",
    "koreader/plugins/bookorbitrequests.koplugin/main.lua",
    "koreader/plugins/bookorbitrequests.koplugin/bookorbit_requests_api.lua",
    "koreader/plugins/bookorbitrequests.koplugin/bookorbit_requests_search.lua",
    "koreader/patches/2-reading-controls.lua",
    "koreader/patches/2-reading-toolbar.lua",
    "koreader/patches/2-reading-text.lua",
)
DOCUMENTATION = ("README.md", "docs/SETUP.md", "docs/DEVELOPMENT.md", "LICENSE", "NOTICE", "CHANGELOG.md", "VERSION")


def build(output=None):
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("VERSION must be major.minor.patch")
    output = Path(output) if output is not None else ROOT / "dist"
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"kobo-bookorbit-companion-v{version}.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
        for name in sorted(PAYLOAD + DOCUMENTATION):
            path = ROOT / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Expected a regular source file: {name}")
            data = path.read_bytes().replace(b"\r\n", b"\n")
            if re.search(rb"\bbok_[A-Za-z0-9_-]{20,}", data):
                raise ValueError(f"Possible API key in {name}; release refused")
            info = ZipInfo(name, date_time=(2026, 12, 7, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = ZIP_DEFLATED
            bundle.writestr(info, data)
    checksum = sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{checksum}  {archive.name}\n", encoding="ascii")
    return archive


if __name__ == "__main__":
    print(build())
