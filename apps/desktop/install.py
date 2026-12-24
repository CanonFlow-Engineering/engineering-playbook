"""Install the native launcher for the current user."""

from hashlib import sha256
import os
from pathlib import Path
import shutil
import tempfile

from gi.repository import GLib


def desktop_argument(value: Path) -> str:
    escaped = str(value).replace("\\", "\\\\").replace("%", "%%")
    for character in ('"', "$", chr(96)):
        escaped = escaped.replace(character, "\\" + character)
    return '"' + escaped + '"'


def install() -> Path:
    source = Path(__file__).resolve().parent
    data = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))
    if not data.is_absolute():
        raise ValueError("XDG_DATA_HOME requires an absolute path.")
    target = data / "canonflow/engineering-desktop"
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = tuple(Path(name) for name in ("app.py", "urls.py", "domain/__init__.py", "domain/workspace.py"))
    release_digest = sha256()
    for part in payload:
        release_digest.update(sha256((source / part).read_bytes()).digest())
    release = target / ("app-" + release_digest.hexdigest()[:16])
    if not release.is_dir():
        with tempfile.TemporaryDirectory(prefix=".install-", dir=target) as staging:
            app = Path(staging) / "app"
            (app / "domain").mkdir(parents=True)
            for part in payload:
                shutil.copyfile(source / part, app / part)
            app.rename(release)

    entries = data / "applications"
    entries.mkdir(mode=0o700, parents=True, exist_ok=True)
    desktop = GLib.KeyFile()
    values = {
        "Type": "Application",
        "Name": "Engineering Playbook",
        "Comment": "Forgejo, Multica and the CanonFlow engineering tools",
        "Exec": f"/usr/bin/python3 {desktop_argument(release / 'app.py')}",
        "Icon": "applications-development",
        "Categories": "Development;",
    }
    for key, value in values.items():
        desktop.set_string("Desktop Entry", key, value)
    desktop.set_boolean("Desktop Entry", "Terminal", False)
    entry = entries / "org.canonflow.EngineeringPlaybook.desktop"
    with tempfile.NamedTemporaryFile(dir=entries, prefix=".playbook-", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        desktop.save_to_file(str(temporary))
        temporary.replace(entry)
    finally:
        temporary.unlink(missing_ok=True)
    return entry


if __name__ == "__main__":
    print(install())
