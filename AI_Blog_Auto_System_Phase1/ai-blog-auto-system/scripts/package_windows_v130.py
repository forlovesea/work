"""Package and checksum the v1.3.0 Windows one-folder build."""
import hashlib
import json
import shutil
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "v1.3.0-self-test-final"
RELEASE = ROOT / "release" / "v1.3.0"
APP = ROOT / "dist" / "AI-Blog-Auto"
EXE = APP / "AI-Blog-Auto.exe"
PYTEST_JUNIT = ROOT / "build" / "pytest-v1.3.0.xml"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    self_test_path = BUILD / "result.json"
    if not EXE.is_file() or not self_test_path.is_file() or not PYTEST_JUNIT.is_file():
        raise RuntimeError("Run the full tests, PyInstaller build, and frozen --self-test first.")
    self_test = json.loads(self_test_path.read_text(encoding="utf-8"))
    if not self_test.get("passed") or self_test.get("version") != "1.3.0":
        raise RuntimeError("Frozen EXE self-test did not pass for version 1.3.0.")
    test_suites = ET.parse(PYTEST_JUNIT).getroot().iter("testsuite")
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for suite in test_suites:
        for field in totals:
            totals[field] += int(suite.attrib.get(field, "0"))
    if totals["tests"] == 0 or totals["failures"] or totals["errors"]:
        raise RuntimeError("The recorded pytest suite is empty or contains failures.")
    if RELEASE.exists():
        raise FileExistsError(f"Release directory already exists: {RELEASE}")

    RELEASE.mkdir(parents=True)
    shutil.copytree(APP, RELEASE / "AI-Blog-Auto")
    validation = {
        "version": "1.3.0",
        "built_at": datetime.now(timezone.utc).isoformat(),
        "pytest": totals,
        "frozen_exe_self_test": self_test,
        "live_ai_generation": "not tested",
        "live_news_feed_access": "not tested",
        "naver_publication": "manual only; not tested",
    }
    (RELEASE / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    archive_path = RELEASE / "AI-Blog-Auto-Windows-v1.3.0-x64.zip"
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((RELEASE / "AI-Blog-Auto").rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink in release: {path}")
            if path.is_file():
                archive.write(path, path.relative_to(RELEASE).as_posix())
        archive.write(ROOT / "MANUAL.MD", "MANUAL.MD")
        archive.write(RELEASE / "validation.json", "validation.json")
    with zipfile.ZipFile(archive_path) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Release ZIP integrity check failed.")
        if "AI-Blog-Auto/AI-Blog-Auto.exe" not in archive.namelist():
            raise RuntimeError("Release ZIP does not contain the executable.")
        if "MANUAL.MD" not in archive.namelist():
            raise RuntimeError("Release ZIP does not contain the manual.")
    hashes = [
        {"file": "AI-Blog-Auto/AI-Blog-Auto.exe", "size": (RELEASE / "AI-Blog-Auto" / "AI-Blog-Auto.exe").stat().st_size,
         "sha256": sha256(RELEASE / "AI-Blog-Auto" / "AI-Blog-Auto.exe")},
        {"file": archive_path.name, "size": archive_path.stat().st_size, "sha256": sha256(archive_path)},
    ]
    (RELEASE / "SHA256SUMS.json").write_text(
        json.dumps(hashes, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"release": str(RELEASE), "validation": validation, "artifacts": hashes},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
