"""Put the Windows app together: one Kestrel.exe with the whole built site inside.

    cmake --build build-app --config Release --target kestrel_app
    python -m kestrel_tools.app --exe build-app/Release/Kestrel.exe --site site --out dist/Kestrel.exe

A zip is read from its end, so it may follow anything, here the program that reads it. See docs/APP.md.
"""

from __future__ import annotations

import argparse
import shutil
import zipfile
from pathlib import Path

# The app opens at the station. Only the landing page, which it leaves to the network, plays these films.
SKIP = ("live/assets/home/*.mp4",)


def pack(exe: Path, site: Path, out: Path) -> int:
    """Append the site to the program, uncompressed, so that it can use the files where they lie. Returns how many."""
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(exe, out)
    files = sorted(f for f in site.rglob("*") if f.is_file() and not any(f.relative_to(site).match(s) for s in SKIP))
    with zipfile.ZipFile(out, "a", zipfile.ZIP_STORED) as z:
        for f in files:
            z.write(f, f.relative_to(site).as_posix())
    return len(files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Put the Windows app together.")
    parser.add_argument("--exe", type=Path, required=True, help="the program that CMake has built")
    parser.add_argument("--site", type=Path, default=Path("site"), help="what kestrel_tools.dashboard has built")
    parser.add_argument("--out", type=Path, default=Path("dist/Kestrel.exe"))
    args = parser.parse_args(argv)
    for page in ("live/index.html", "live/kestrel_live.wasm", "live/station.js"):
        if not (args.site / page).is_file():
            parser.error(f"{args.site / page} is missing: build the site first")
    print(f"{pack(args.exe, args.site, args.out)} files in {args.out}, {args.out.stat().st_size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
