"""Running terminal commands: only when you switch it on, and never ones that could damage the computer.

Plain code decides. Nothing on the screen or from the model can change it.
  1. Off unless switched on in Settings, which neither the model nor the phone can reach.
  2. No shell: one program with its arguments. No pipes, redirects or chaining.
  3. Only programs listed here. Everything else is refused, so a tool nobody thought of does not run.
  4. The destructive forms of the listed programs are refused.
  5. No path outside your own folders and the folder commands run in.
  6. Anything not plainly read-only waits for your approval, showing the exact command.
  7. Never as administrator; no keyboard input; a time limit; keys and tokens removed from the environment.
An approved script or package can still do anything your account can: read what you approve.
"""
import ctypes
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import threading
import time

from .platforms.files import known_folders
from .safety import ALLOW, ASK, REFUSE

LIMIT, OUTPUT = 120, 6000                       # seconds, characters
OPERATORS = re.compile(r"[|&<>;`\n\r]|\$\(|\$\{")
BATCH_UNSAFE = re.compile(r'[%^!"()]')          # cmd.exe would read these again in a .cmd file such as npm
SECRET_NAME = re.compile(r"key|token|secret|passw|credential|auth|cookie", re.I)
NEVER = {"del", "erase", "rm", "rmdir", "rd", "format", "diskpart", "fdisk", "mkfs", "dd", "reg", "regedit", "shutdown", "restart-computer",
         "taskkill", "kill", "sc", "net", "netsh", "bcdedit", "cipher", "takeown", "icacls", "chmod", "chown", "vssadmin", "wmic",
         "powershell", "pwsh", "cmd", "bash", "sh", "zsh", "wsl", "curl", "wget", "ssh", "scp", "ftp", "robocopy", "xcopy", "move",
         "ren", "rename", "attrib", "schtasks", "crontab", "msiexec", "rundll32", "regsvr32", "certutil", "bitsadmin", "mshta",
         "cscript", "wscript", "sudo", "su", "runas", "npx", "pipx", "docker", "kubectl", "mountvol", "fsutil", "compact", "sdelete"}


class Refused(Exception):
    pass


def refuse(reason):
    raise Refused(reason)


def elevated() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin()) if sys.platform == "win32" else os.geteuid() == 0
    except Exception:
        return True             # if it cannot be told, assume the worst


def split(command: str) -> list:
    if OPERATORS.search(command):
        refuse("Kris runs one program at a time: no pipes, redirects or chaining.")
    words = shlex.shlex(command, posix=True)
    words.whitespace_split, words.escape, words.commenters = True, "", ""      # backslashes are Windows paths
    try:
        argv = list(words)
    except ValueError:
        refuse("That command has an unfinished quote.")
    if not argv:
        refuse("No command was given.")
    return argv


# ----- what each program may do -----
def read_only_if(ok):
    return ALLOW if ok else ASK


def git(args):
    if args in ([], ["--version"], ["version"]):
        return ALLOW
    sub, rest = args[0], args[1:]
    if sub.startswith("-"):
        refuse("Git options before the command can run other programs, so they are not allowed.")
    flags = {a.split("=", 1)[0] for a in rest if a.startswith("-")}
    letters = set("".join(a[1:] for a in rest if re.fullmatch(r"-[a-zA-Z]+", a)))
    if flags & {"--output", "--exec", "--upload-pack", "--receive-pack", "--ext-diff", "--textconv", "--open-files-in-pager"}:
        refuse("That git option can write files or run other programs.")
    if sub in ("clean", "rm", "filter-branch", "filter-repo", "update-ref", "prune", "restore", "difftool", "mergetool", "bisect", "gc"):
        refuse(f"git {sub} can destroy work or run other programs. Do that one yourself.")
    if sub == "reset" and flags & {"--hard", "--merge", "--keep"}:
        refuse("git reset --hard throws away work. Do that one yourself.")
    if sub in ("checkout", "switch") and (flags & {"--force", "--discard-changes"} or "f" in letters or "--" in rest or "." in rest):
        refuse("That would overwrite your changes. Do that one yourself.")
    if sub == "push" and (flags & {"--force", "--force-with-lease", "--force-if-includes", "--delete", "--mirror", "--prune"}
                          or letters & {"f", "d"} or any(a.startswith(("+", ":")) for a in rest)):
        refuse("Force-pushing or deleting on the server is not allowed.")
    if sub == "branch" and (letters & {"d", "D", "M"} or flags & {"--delete", "--force"}):
        refuse("Deleting or forcing branches is not allowed.")
    if sub == "tag" and (letters & {"d", "f"} or flags & {"--delete", "--force"}):
        refuse("Deleting or moving tags is not allowed.")
    if sub in ("stash", "reflog", "worktree", "remote", "submodule") and set(rest) & {"drop", "clear", "expire", "delete", "remove", "prune", "deinit", "foreach"}:
        refuse(f"That git {sub} command removes things. Do that one yourself.")
    if sub == "config":
        if set(rest) & {"--get", "--list", "-l", "--get-all"} and not flags & {"--add", "--unset", "--replace-all", "--edit"}:
            return ALLOW
        refuse("Changing git settings is not allowed.")
    if sub in ("status", "log", "show", "diff", "blame", "shortlog", "describe", "rev-parse", "ls-files"):
        return ALLOW
    if sub == "branch":
        return read_only_if(all(a in ("-a", "-r", "-v", "-vv", "--list", "--all") for a in rest))
    if sub == "remote":
        return read_only_if(rest in ([], ["-v"]))
    if sub in ("add", "commit", "push", "pull", "fetch", "clone", "init", "checkout", "switch", "merge", "rebase", "stash",
               "tag", "reset", "revert", "cherry-pick", "mv", "submodule", "worktree", "reflog"):
        return ASK
    refuse(f"git {sub} is not on the list.")


def pip(args):
    if not args or args[0] in ("--version", "list", "show", "freeze", "check"):
        return ALLOW
    if args[0] == "install":
        outside = ("--target", "-t", "--prefix", "--root", "--global-option", "--install-option", "--break-system-packages")
        if any(a.split("=")[0] in outside for a in args):
            refuse("Installing outside the environment is not allowed.")
        return ASK
    refuse(f"pip {args[0]} is not allowed. Removing or reconfiguring packages is yours to do.")


def python(args):
    if args in (["--version"], ["-V"]):
        return ALLOW
    rest = list(args)
    while rest and rest[0] in ("-u", "-B", "-3", "-I", "-E", "-s"):
        rest.pop(0)
    if not rest or rest[0] == "-" or rest[0].startswith(("-c", "-i", "-x")):
        refuse("Code typed straight into Python is not allowed. Save it as a file you can read first.")
    if rest[0].startswith("-m"):
        module, after = (rest[0][2:], rest[1:]) if len(rest[0]) > 2 else (rest[1] if len(rest) > 1 else "", rest[2:])
        if module == "pip":
            return pip(after)
        if module in ("pytest", "unittest", "venv", "build"):
            return ASK
        refuse(f"python -m {module} is not on the list.")
    if rest[0].startswith("-") or not rest[0].lower().endswith((".py", ".pyw")):
        refuse("Give Python a .py file to run.")
    return ASK


def node(args):
    if args in (["--version"], ["-v"]):
        return ALLOW
    if not args or args[0].startswith("-") or not args[0].lower().endswith((".js", ".mjs", ".cjs")):
        refuse("Give Node a script file to run. Code typed straight in is not allowed.")
    return ASK


def npm(args):
    if args in (["--version"], ["-v"], ["ls"], ["list"], ["outdated"]):
        return ALLOW
    if any(a in ("-g", "--global") or a.startswith(("--prefix", "--location", "--script-shell", "--userconfig", "--globalconfig")) for a in args):
        refuse("Changing anything outside the project is not allowed.")
    if args and args[0] in ("install", "i", "ci", "run", "test", "start", "init", "build", "view", "audit") and "--force" not in args:
        return ASK
    refuse("Only installing, building, running and listing are allowed with npm.")


def only(words, ask=()):
    """A program allowed with a few sub-commands."""
    def rule(args):
        if args and args[0] in words:
            return ALLOW
        if args and args[0] in ask:
            return ASK
        refuse("Only these are allowed: " + ", ".join([*words, *ask]) + ".")
    return rule


def switches(allowed):
    """Windows tools whose options start with a slash, which are not paths."""
    def rule(args):
        if any(a.lower() not in allowed for a in args):
            refuse("Only these options are allowed: " + (", ".join(sorted(allowed)) or "none") + ".")
        return ALLOW
    return rule


def network(args):
    if any(a in ("-t", "/t", "-f") for a in args):
        refuse("Endless or flooding options are not allowed.")
    return ASK                  # a name looked up leaves the computer, so you see it first


def go(args):
    if args[:1] == ["env"] and "-w" not in args and "-u" not in args:
        return ALLOW
    return only(("version",), ask=("build", "test", "run", "mod", "fmt", "vet", "init"))(args)


def java(args):
    if args in (["-version"], ["--version"]):
        return ALLOW
    if not args or args[0] == "-e" or any(a.startswith(("-J", "@", "-agent", "-XX:OnError")) for a in args):
        refuse("Give Java a file or jar in your folders to run.")
    return ASK


def editor(args):
    if any(a.startswith("-") and a not in ("-n", "-r", "--version") for a in args):
        refuse("VS Code options are not allowed.")
    return ASK


def program_name(args):
    if not args or not all(re.fullmatch(r"[\w.+-]+", a) for a in args):
        refuse("Give just a program name.")
    return ALLOW


RULES = {
    "git": git, "python": python, "python3": python, "py": python, "pip": pip, "pip3": pip, "node": node, "npm": npm,
    "go": go, "java": java, "javac": java, "code": editor, "where": program_name,
    "cargo": only(("--version", "-V"), ask=("build", "test", "check", "run", "new", "init", "fmt", "clippy")),
    "dotnet": only(("--version", "--info"), ask=("build", "test", "run", "new", "restore")),
    "winget": only(("list", "show", "--version"), ask=("search",)),
    "whoami": switches({"/user", "/groups"}), "hostname": switches(set()), "systeminfo": switches(set()),
    "ipconfig": switches({"/all"}), "tasklist": switches({"/v", "/svc"}), "netstat": switches({"-a", "-n", "-o", "-an", "-ano"}),
    "ping": network, "nslookup": network, "tracert": network,
}
PLAIN_SWITCHES = {"whoami", "hostname", "systeminfo", "ipconfig", "tasklist", "netstat"}


def inside(path: pathlib.Path, root: pathlib.Path) -> bool:
    return path == root or root in path.parents


def bad_folder(folder: pathlib.Path) -> bool:
    """Too broad, or part of the system, to run commands in."""
    folder = folder.resolve()
    home = pathlib.Path.home().resolve()
    if folder == pathlib.Path(folder.anchor) or inside(home, folder):       # a drive, your home, or above it
        return True
    temp = os.environ.get("TEMP") or os.environ.get("TMPDIR")
    if temp and inside(folder, pathlib.Path(temp).resolve()):
        return False
    system = [os.environ.get(v) for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA")]
    system += ["/System", "/usr", "/bin", "/sbin", "/etc", "/Library", home / "Library", home / ".ssh"]
    return any(root and inside(folder, pathlib.Path(root).resolve()) for root in system)


class Shell:
    def __init__(self, settings, roots: dict | None = None):
        self.settings = settings
        self.roots = [pathlib.Path(p).resolve() for p in (roots or known_folders()).values()]

    def on(self) -> bool:
        return bool(self.settings["terminal"])

    def folder(self) -> pathlib.Path:
        chosen = self.settings["terminal_folder"]
        return pathlib.Path(chosen).resolve() if chosen else known_folders()["documents"].resolve()

    def _check_paths(self, name: str, args: list, folder: pathlib.Path):
        if name in PLAIN_SWITCHES:
            return
        for arg in args:
            value = arg.split("=", 1)[1] if arg.startswith("-") and "=" in arg else arg
            if re.match(r"(?i)[a-z][\w+.-]*://", value):
                if value.lower().startswith("file:"):
                    refuse("file: addresses are not allowed.")
                continue
            if not re.search(r"[\\/]|^\.\.|^~|^[A-Za-z]:", value):
                continue
            path = pathlib.Path(os.path.expanduser(value))
            path = (path if path.is_absolute() else folder / path).resolve()
            if not any(inside(path, root) for root in [folder, *self.roots]):
                refuse(f"“{value[:80]}” is outside your folders, so I will not touch it.")

    def find(self, name: str, folder: pathlib.Path):
        """The program from PATH, never one lying in your own folders where anything could have put it."""
        extensions = [".exe", ".cmd", ".bat", ".com"] if sys.platform == "win32" else [""]
        for entry in os.environ.get("PATH", "").split(os.pathsep):
            place = pathlib.Path(entry.strip('"'))
            if not entry or not place.is_absolute():
                continue
            if any(inside(place.resolve(), root) for root in [folder, *self.roots]):
                continue
            for extension in extensions:
                program = place / (name + extension)
                if program.is_file():
                    return str(program)
        return None

    def plan(self, command: str) -> tuple:
        """(verdict, reason, argv, folder). A refusal is a verdict, never an exception."""
        try:
            if not self.on():
                refuse("Running commands is turned off in Settings.")
            if elevated():
                refuse("Kris is running as administrator, so it will not run commands.")
            command = str(command).strip()
            if len(command) > 1000:
                refuse("That command is too long to check.")
            argv = split(command)
            if re.search(r"[\\/:]", argv[0]):
                refuse("Name the program alone, without a folder.")
            name = argv[0].lower().removesuffix(".exe").removesuffix(".cmd")
            if name in NEVER:
                refuse(f"“{name}” can delete, change the system, or fetch and run things, so Kris never runs it.")
            rule = RULES.get(name)
            if rule is None:
                refuse(f"“{name}” is not on the list of programs Kris may run.")
            folder = self.folder()
            if not folder.is_dir() or bad_folder(folder):
                refuse("Commands cannot run in that folder. Choose another in Settings.")
            args = argv[1:]
            verdict = rule(args)
            self._check_paths(name, args, folder)
            program = self.find(name, folder)
            if not program:
                refuse(f"“{name}” is not installed.")
            if program.lower().endswith((".cmd", ".bat")) and any(BATCH_UNSAFE.search(a) for a in args):
                refuse("Those characters are not safe for that program.")
            if name == "git":
                args = self._tame_git(args, verdict)
            reason = f"Run this command? {command[:200]}" if verdict == ASK else ""
            return verdict, reason, [program, *args], folder
        except Refused as error:
            return REFUSE, str(error), None, None

    @staticmethod
    def _tame_git(args, verdict):
        """A repository's own settings must not be able to start other programs on a read."""
        if args[:1] and args[0] in ("diff", "show", "log"):
            args = [args[0], "--no-ext-diff", "--no-textconv", *args[1:]]
        if verdict == ALLOW:
            args = ["-c", "core.fsmonitor=false", "-c", "core.pager=cat", "-c", "core.hooksPath=" + os.devnull, *args]
        return args

    def check(self, command: str) -> tuple:
        return self.plan(command)[:2]

    def detail(self, command: str) -> list:
        """What the approval card shows: the command, where, and for a package script what it really runs."""
        folder = self.plan(command)[3]
        lines = [str(command)] + ([f"in {folder}"] if folder else [])
        words = str(command).split()
        if words[:1] == ["npm"] and len(words) > 1 and folder:
            script = words[2] if words[1] == "run" and len(words) > 2 else words[1]
            try:
                runs = json.loads((folder / "package.json").read_text(encoding="utf-8"))["scripts"][script]
                lines.append(f"package.json says this runs: {str(runs)[:300]}")
            except (OSError, ValueError, KeyError, TypeError):
                pass
        return lines

    def environment(self) -> dict:
        kept = {k: v for k, v in os.environ.items() if not SECRET_NAME.search(k)}
        kept.update(GIT_TERMINAL_PROMPT="0", GIT_PAGER="cat", PAGER="cat", NO_COLOR="1", PYTHONIOENCODING="utf-8")
        return kept

    def run(self, command: str, stopped=lambda: False, limit: float = LIMIT) -> str:
        """Checked again here, so nothing can run it past the rules. Returns what it printed."""
        verdict, reason, argv, folder = self.plan(command)
        if verdict == REFUSE:
            return f"Refused: {reason}"
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        process = subprocess.Popen(argv, cwd=folder, env=self.environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, creationflags=flags, start_new_session=sys.platform != "win32")
        printed = bytearray()

        def read():
            for block in iter(lambda: process.stdout.read(4096), b""):
                printed.extend(block)
                del printed[:-OUTPUT * 4]

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        started, why = time.time(), ""
        while process.poll() is None:
            if stopped() or time.time() - started > limit:
                why = " Stopped by you." if stopped() else f" Stopped after {int(limit)} seconds."
                end(process)
                break
            time.sleep(0.05)
        code = process.wait()
        reader.join(3)
        if not reader.is_alive():
            process.stdout.close()
        text = printed.decode("utf-8", errors="replace").strip()[-OUTPUT:]
        return f"Exit code {code}.{why}\n{text or '(it printed nothing)'}"


def end(process):
    """The program Kris started, and whatever that started."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        import signal
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            process.kill()
