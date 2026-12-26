"""Builds the Android app without Gradle.

    python android/build.py test          the logic, on this computer
    python android/build.py test --live   also two real Sarvam calls with a made-up screen
    python android/build.py               build/kris.apk, signed with a debug key made here

Needs a JDK 17 and the Android SDK (platform 35, build-tools 35.0.0) in ANDROID_HOME, or in an
`android-sdk` folder next to the project.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE / "build"
SDK = pathlib.Path(os.environ.get("ANDROID_HOME") or HERE.parents[1] / "android-sdk")
TOOLS, PLATFORM = SDK / "build-tools" / "35.0.0", SDK / "platforms" / "android-35" / "android.jar"
WINDOWS = os.name == "nt"


def java(name: str) -> str:
    home = os.environ.get("JAVA_HOME")
    return str(pathlib.Path(home) / "bin" / name) if home else shutil.which(name) or name


def tool(name: str, script: bool = False) -> str:
    return str(TOOLS / (name + ((".bat" if script else ".exe") if WINDOWS else "")))


def run(*command):
    done = subprocess.run([str(part) for part in command])
    if done.returncode:
        sys.exit(done.returncode)


def fresh(folder: pathlib.Path) -> pathlib.Path:
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


def test(live: bool):
    out = fresh(BUILD / "test")
    plain = [HERE / "src/ai/kris" / f"{name}.java" for name in ("Json", "Core", "Sarvam")]
    run(java("javac"), "-encoding", "utf-8", "-d", out, *plain, HERE / "test/ai/kris/CoreTest.java")
    if live and not os.environ.get("SARVAM_API_KEY"):
        sys.path.insert(0, str(HERE.parent))
        from app.secrets import env_key
        os.environ["SARVAM_API_KEY"] = env_key()
    run(java("java"), "-Dstdout.encoding=utf-8", "-cp", out, "ai.kris.CoreTest", *(["--live"] if live else []))


def apk():
    if not PLATFORM.is_file():
        sys.exit(f"Android SDK not found at {SDK}. Set ANDROID_HOME.")
    fresh(BUILD / "gen"), fresh(BUILD / "classes"), fresh(BUILD / "dex")
    base, aligned, final = BUILD / "base.apk", BUILD / "aligned.apk", BUILD / "kris.apk"
    run(tool("aapt2"), "compile", "--dir", HERE / "res", "-o", BUILD / "res.zip")
    run(tool("aapt2"), "link", "-o", base, "-I", PLATFORM, "--manifest", HERE / "AndroidManifest.xml", "--java", BUILD / "gen",
        "--min-sdk-version", "26", "--target-sdk-version", "35", BUILD / "res.zip")
    sources = [*(HERE / "src").rglob("*.java"), *(BUILD / "gen").rglob("*.java")]
    run(java("javac"), "-encoding", "utf-8", "--release", "11", "-Xlint:-options", "-classpath", PLATFORM, "-d", BUILD / "classes", *sources)
    run(tool("d8", script=True), "--release", "--lib", PLATFORM, "--min-api", "26", "--output", BUILD / "dex", *(BUILD / "classes").rglob("*.class"))
    with zipfile.ZipFile(base, "a", zipfile.ZIP_DEFLATED) as package:
        package.write(BUILD / "dex" / "classes.dex", "classes.dex")
    run(tool("zipalign"), "-f", "4", base, aligned)
    key = BUILD / "debug.keystore"
    if not key.is_file():               # a throwaway key for side-loading; a public release needs your own
        run(java("keytool"), "-genkeypair", "-keystore", key, "-storepass", "android", "-keypass", "android", "-alias", "debug",
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=Kris debug")
    run(tool("apksigner", script=True), "sign", "--ks", key, "--ks-pass", "pass:android", "--out", final, aligned)
    run(tool("apksigner", script=True), "verify", final)
    print(f"Built {final} ({final.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    test("--live" in sys.argv) if "test" in sys.argv else apk()
