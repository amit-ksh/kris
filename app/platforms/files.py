"""File tools, limited to the user's everyday folders. Never overwrites; deletes go to the bin."""
import os
import pathlib
import shutil
import sys

NAMES = {"downloads": "{374DE290-123F-4565-9164-39C4925E467B}", "documents": "Personal", "desktop": "Desktop",
         "pictures": "My Pictures", "videos": "My Video", "music": "My Music"}

class FileError(Exception):
    pass

def known_folders() -> dict:
    home = pathlib.Path.home()
    found = {name: home / name.capitalize() for name in NAMES}
    found["videos"] = home / ("Movies" if sys.platform == "darwin" else "Videos")
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                for name, value in NAMES.items():
                    try:
                        found[name] = pathlib.Path(os.path.expandvars(winreg.QueryValueEx(key, value)[0]))
                    except OSError:
                        pass
        except OSError:
            pass
    return found

class Files:
    def __init__(self, roots: dict | None = None, trash=None):
        self.roots = roots or known_folders()
        self.trash = trash
        self.undo_log: list[tuple] = []

    def resolve(self, text: str) -> pathlib.Path:
        text = str(text).strip().replace("\\", "/")
        head, _, rest = text.partition("/")
        if head.lower() in self.roots:
            path = self.roots[head.lower()] / rest
        else:
            path = pathlib.Path(os.path.expanduser(text))
            if not path.is_absolute():
                raise FileError(f"Start the path with one of: {', '.join(self.roots)}.")
        path = path.resolve()
        for root in self.roots.values():
            if path == root.resolve() or root.resolve() in path.parents:
                return path
        raise FileError("I only work inside your Downloads, Documents, Desktop, Pictures, Videos and Music folders.")

    def listing(self, folder: str) -> str:
        path = self.resolve(folder)
        if not path.is_dir():
            raise FileError("That folder does not exist.")
        entries = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        lines = [f"{p.name}/" if p.is_dir() else f"{p.name}  ({p.stat().st_size // 1024} KB)" for p in entries if not p.name.startswith(".")]
        more = f"\n…and {len(lines) - 200} more" if len(lines) > 200 else ""
        return "\n".join(lines[:200]) + more if lines else "(empty folder)"

    def move(self, moves: list) -> str:
        plan = []
        for item in moves:
            source, target = self.resolve(item["from"]), self.resolve(item["to"])
            if not source.exists():
                raise FileError(f"{item['from']} does not exist.")
            if source in [r.resolve() for r in self.roots.values()]:
                raise FileError("A main folder cannot be moved.")
            if target.is_dir():
                target = target / source.name
            if target.exists() or target in [t for _, t in plan]:
                raise FileError(f"{target.name} already exists, so I did not move anything.")
            plan.append((source, target))
        done = []
        for source, target in plan:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))
            done.append((source, target))
        self.undo_log = done
        return f"Moved {len(done)} item(s)."

    def undo(self) -> str:
        count = 0
        for source, target in reversed(self.undo_log):
            if target.exists() and not source.exists():
                shutil.move(str(target), str(source))
                count += 1
        self.undo_log = []
        return f"I put back {count} item(s)."

    def delete(self, paths: list) -> str:
        if self.trash is None:
            from send2trash import send2trash
            self.trash = send2trash
        targets = [self.resolve(p) for p in paths]
        for target in targets:
            if not target.exists():
                raise FileError(f"{target.name} does not exist.")
            if target in [r.resolve() for r in self.roots.values()]:
                raise FileError("A main folder cannot be deleted.")
        for target in targets:
            self.trash(str(target))
        return f"Moved {len(targets)} item(s) to the Recycle Bin."
