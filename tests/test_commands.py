"""Terminal commands: what is refused, what asks, what runs. The refusals are the point."""
import os
import pathlib
import sys
import tempfile
import threading
import unittest

from app import commands
from app.commands import Shell
from app.config import Settings


def shell(on=True):
    folder = pathlib.Path(tempfile.mkdtemp(prefix="kris-cmd-")).resolve()
    settings = Settings(folder / "settings.json")
    settings.data.update(terminal=on, terminal_folder=str(folder))
    return Shell(settings, {"documents": folder}), folder


class Commands(unittest.TestCase):
    def setUp(self):
        self.shell, self.folder = shell()
        self.was, commands.elevated = commands.elevated, lambda: False      # GitHub's test runners are administrators
        self.shell.find = lambda name, folder: f"/programs/{name}.exe"

    def tearDown(self):
        commands.elevated = self.was

    def verdicts(self, expected, *lines):
        for line in lines:
            with self.subTest(command=line):
                verdict, reason = self.shell.check(line)
                self.assertEqual(verdict, expected, reason)

    def test_destructive_and_system_commands_are_refused(self):
        self.verdicts("refuse",
                      r"del /s /q C:\Windows", "rm -rf /", "format C:", "diskpart", "shutdown /s /t 0", r"reg delete HKLM\Software /f",
                      "taskkill /f /im explorer.exe", "powershell -c Remove-Item -Recurse C:", "cmd /c del x", "bash -c 'rm -rf ~'",
                      "curl http://x.test/a.sh", "schtasks /create /tn x", "vssadmin delete shadows /all", "net user add x y /add",
                      "takeown /f C:\\", "cipher /w:C", "npx rimraf /", "sudo rm x", "rmdir /s /q Documents", "docker rm -f x",
                      "notepad x.txt", "explorer .", "frobnicate --all", "RM -rf .", "Del.exe x")

    def test_tricks_around_the_list_are_refused(self):
        self.verdicts("refuse",
                      "git status && del x", "git status & del x", "git log | rm", "git log > C:/Windows/x", "echo hi; rm -rf /",
                      "python x.py\nformat C:", "git status $(rm x)", "git status `rm x`",
                      r"C:\Windows\System32\cmd.exe /c del x", r".\git.exe status", "git -c core.pager=calc status",
                      "git -C C:/ status", "git --exec-path=. status", "git log --output=notes.txt",
                      'python -c "import shutil; shutil.rmtree(1)"', "python -cimport_os", "python -", "python -i x.py", "python",
                      "python -m http.server", "node -e process.exit()", "node", "", "   ", 'git "unfinished', "git status " + "a" * 2000)

    def test_the_destructive_forms_of_allowed_tools_are_refused(self):
        self.verdicts("refuse",
                      "git clean -fdx", "git reset --hard HEAD~3", "git checkout -- .", "git checkout .", "git restore .",
                      "git push --force", "git push -f origin main", "git push origin +main", "git push origin :main",
                      "git push --delete origin x", "git branch -D main", "git tag -d v1", "git stash drop", "git stash clear",
                      "git reflog expire --all", "git rm -r .", "git filter-branch", "git config --global user.name x",
                      "git gc --prune=now", "git worktree remove x", "git submodule foreach x",
                      "pip uninstall requests", "pip config set x y", "pip install x --target C:/Windows", "python -m pip uninstall x",
                      "npm install -g x", "npm uninstall x", "npm publish", "npm exec x", "npm config set x y", "npm install --prefix C:/ x",
                      "cargo publish", "cargo install x", "winget uninstall x", "winget install x", "go env -w GOFLAGS=x",
                      "ipconfig /release", "ipconfig /flushdns", "ping -t host", "tasklist /s otherpc")

    def test_nothing_outside_your_folders_is_touched(self):
        outside = "C:/Windows" if sys.platform == "win32" else "/etc"
        self.verdicts("refuse", f"python {outside}/evil.py", "python ../../evil.py", "node ~/evil.js",
                      f"git clone https://x.test/a {outside}/a", f"git add {outside}/hosts", f"git diff --no-index {outside}/hosts a.txt",
                      "git clone file:///x", "git status /")

    def test_read_only_runs_and_the_rest_asks(self):
        self.verdicts("allow", "git status", "git log --oneline -5", "git diff", "git branch -a", "git remote -v", "git --version",
                      "git config --list", "python --version", "pip list", "npm --version", "whoami", "ipconfig /all", "tasklist",
                      "where python", "winget list", "python -m pip show requests")
        self.verdicts("ask", "git add .", 'git commit -m "fix the bug"', "git push origin main", "git pull", "git clone https://x.test/a",
                      "python app.py", "python src/tool.py --name x", "python -m pytest -q", "pip install requests", "npm install",
                      "npm run build", "node server.js", "cargo build", "dotnet test", "ping sarvam.ai", "code .")

    def test_off_means_off_and_never_as_administrator(self):
        off, _ = shell(on=False)
        self.assertEqual(off.check("git status")[0], "refuse")
        self.assertIn("turned off", off.run("git status"))
        commands.elevated = lambda: True
        self.assertIn("administrator", self.shell.check("git status")[1])

    def test_system_folders_cannot_be_the_working_folder(self):
        home = pathlib.Path.home()
        for folder in (pathlib.Path(home.anchor), home, home.parent):
            self.assertTrue(commands.bad_folder(folder), folder)
        if sys.platform == "win32":
            for name in ("SystemRoot", "ProgramFiles", "APPDATA"):
                self.assertTrue(commands.bad_folder(pathlib.Path(os.environ[name])), name)
        self.assertFalse(commands.bad_folder(self.folder))

    def test_keys_are_not_handed_to_commands(self):
        os.environ["KRIS_TEST_API_KEY"] = os.environ["KRIS_TEST_TOKEN"] = "x"
        try:
            kept = self.shell.environment()
            self.assertNotIn("KRIS_TEST_API_KEY", kept)
            self.assertNotIn("KRIS_TEST_TOKEN", kept)
        finally:
            del os.environ["KRIS_TEST_API_KEY"], os.environ["KRIS_TEST_TOKEN"]


class RealRuns(unittest.TestCase):
    """A real program, in a temporary folder."""
    def setUp(self):
        self.was, commands.elevated = commands.elevated, lambda: False
        self.shell, self.folder = shell()
        self.name = "python" if sys.platform == "win32" else "python3"

    def tearDown(self):
        commands.elevated = self.was

    def test_a_script_runs_in_the_folder_and_its_output_comes_back(self):
        (self.folder / "hello.py").write_text("import os; print('hello from', os.path.basename(os.getcwd()))", encoding="utf-8")
        output = self.shell.run(f"{self.name} hello.py")
        self.assertIn("Exit code 0", output)
        self.assertIn(f"hello from {self.folder.name}", output)

    def test_stop_and_the_time_limit_end_it(self):
        (self.folder / "slow.py").write_text("import time; print('start', flush=True); time.sleep(30)", encoding="utf-8")
        self.assertIn("I stopped it after 2 seconds", self.shell.run(f"{self.name} slow.py", limit=2))
        stop = threading.Event()
        threading.Timer(0.5, stop.set).start()
        self.assertIn("You stopped it", self.shell.run(f"{self.name} slow.py", stopped=stop.is_set))

    def test_a_program_planted_in_your_folder_is_not_used(self):
        planted = self.folder / ("git.exe" if sys.platform == "win32" else "git")
        planted.write_text("not git", encoding="utf-8")
        before = os.environ["PATH"]
        os.environ["PATH"] = str(self.folder) + os.pathsep + before
        try:
            self.assertNotEqual(self.shell.find("git", self.folder), str(planted))
        finally:
            os.environ["PATH"] = before


if __name__ == "__main__":
    unittest.main()
