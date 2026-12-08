"""Fetch pinned KOReader Lua frontend code for tests; never fetch user settings."""
from hashlib import sha256
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/koreader/koreader/releases/download/v2026.07.1/koreader-kobo-v2026.07.1.zip"
SHA256 = "0f36a62ce73b12516f969e4ad7862cc06920afb03c7bd4db29a0d990bdd84b2f"


def main():
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    archive = cache / "koreader-kobo-v2026.07.1.zip"
    if not archive.exists() or sha256(archive.read_bytes()).hexdigest() != SHA256:
        with urlopen(URL, timeout=60) as response:
            data = response.read(150 * 1024 * 1024)
        if sha256(data).hexdigest() != SHA256:
            raise SystemExit("KOReader archive checksum mismatch; nothing extracted")
        archive.write_bytes(data)
    target = cache / "koreader/frontend"
    extracted = 0
    with ZipFile(archive) as bundle:
        for member in bundle.infolist():
            path = PurePosixPath(member.filename)
            if member.is_dir() or path.is_absolute() or ".." in path.parts:
                continue
            if "frontend" not in path.parts or path.suffix != ".lua":
                continue
            relative = path.parts[path.parts.index("frontend") + 1:]
            destination = target.joinpath(*relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(bundle.read(member))
            extracted += 1
    if not (target / "apps/reader/modules/readermenu.lua").is_file():
        raise SystemExit("Archive did not contain the expected KOReader frontend")
    print(f"Verified KOReader v2026.07.1; extracted {extracted} Lua files to {target}")


if __name__ == "__main__":
    main()
