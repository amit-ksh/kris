"""Zip the built app for a release, after checking that nothing private is inside it.

    build.bat                                   # makes dist/Kris
    .venv\\Scripts\\python tools/package.py       # checks it and makes dist/Kris-windows.zip

It looks for your API key, your user folder path, your git email and any .env or settings file, both in
the files as they are and inside the compressed code packed into the program.
"""
import getpass
import marshal
import pathlib
import subprocess
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUILT, OUT = ROOT / "dist" / "Kris", ROOT / "dist" / "Kris-windows.zip"
FORBIDDEN_NAMES = (".env", "settings.json", "history.json", "usage.json", "phones.json", "key.pem", "routines.json", "schedules.json")


def trim(folder: pathlib.Path) -> int:
    """Drop Qt's web developer tools and debug files: large, and Kris never opens them."""
    dropped = 0
    for pattern in ("qtwebengine_devtools_resources*.pak", "*.debug.pak", "*.debug.bin"):
        for path in folder.rglob(pattern):
            dropped += path.stat().st_size
            path.unlink()
    return dropped // 1048576


def private_strings() -> list:
    """What must not ship, as (what it is, the text). The values themselves are never printed."""
    sys.path.insert(0, str(ROOT))
    from app.secrets import env_key

    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()

    user = getpass.getuser()          # as part of a folder path: a short name alone turns up inside ordinary words
    found = [("the API key", env_key()), ("your user folder", f"Users\\{user}"), ("your user folder", f"Users/{user}"),
             ("your git email", git("config", "--global", "user.email")), ("your git email", git("config", "user.email"))]
    return [(what, value) for what, value in found if len(value) >= 6]


def packed(program: pathlib.Path):
    """(name, bytes) of everything compressed inside the program."""
    from PyInstaller.archive.readers import CArchiveReader

    outer = CArchiveReader(str(program))
    for name, entry in outer.toc.items():
        if entry[-1] == "z":
            inner = outer.open_embedded_archive(name)
            for module in inner.toc:
                code = inner.extract(module)
                if code is not None:
                    yield f"{program.name}:{module}", code if isinstance(code, bytes) else marshal.dumps(code)
        else:
            yield f"{program.name}:{name}", outer.extract(name)


def check(folder: pathlib.Path, secrets: list) -> list:
    problems = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        if path.name.lower() in FORBIDDEN_NAMES:
            problems.append(f"{path.relative_to(folder)} should not be there")
        contents = [(str(path.relative_to(folder)), path.read_bytes())]
        if path.suffix.lower() == ".exe" and path.parent == folder:
            contents += list(packed(path))
        for name, data in contents:
            for what, value in secrets:
                if value.encode() in data or value.encode("utf-16-le") in data:
                    problems.append(f"{name} contains {what}")
    return problems


def main():
    if not (BUILT / "Kris.exe").is_file():
        sys.exit("Run build.bat first.")
    print(f"Removed {trim(BUILT)} MB of developer tools.")
    problems = check(BUILT, private_strings())
    if problems:
        sys.exit("Not packaged:\n  " + "\n  ".join(sorted(set(problems))))
    OUT.unlink(missing_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as package:
        for path in sorted(BUILT.rglob("*")):
            if path.is_file():
                package.write(path, pathlib.Path("Kris") / path.relative_to(BUILT))
    print(f"Checked {sum(p.is_file() for p in BUILT.rglob('*'))} files. Made {OUT} ({OUT.stat().st_size // 1048576} MB)")


if __name__ == "__main__":
    main()
