import argparse
import hashlib
import json
import re
import stat
import subprocess
import sys
import time
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / ".github/pages-baseline.json"
REQUIRED = {
    "index.html",
    "wheel/index.html",
    "grandpa/index.html",
    "llm101/index.html",
    "cv.pdf",
}
SITE_SUFFIXES = {
    ".html",
    ".css",
    ".js",
    ".mjs",
    ".json",
    ".md",
    ".pdf",
    ".txt",
    ".xml",
    ".svg",
    ".ico",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".avif",
    ".woff",
    ".woff2",
    ".ttf",
    ".mp3",
    ".ogg",
    ".mp4",
    ".webm",
    ".wasm",
}


def describe(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def check_path(path):
    if (
        any(not part or part.startswith(".") for part in path.split("/"))
        or "\\" in path
        or any(ord(char) < 32 or ord(char) == 127 for char in path)
    ):
        raise ValueError(f"Invalid site path {path!r}")


def read_site(root):
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    files = {}
    for path in sorted(set(tracked.decode("utf-8").split("\0")) - {""}):
        if path in {"AGENTS.md", "LICENSE"} or any(
            part.startswith(".") for part in path.split("/")
        ):
            continue
        check_path(path)
        if PurePosixPath(path).suffix.lower() not in SITE_SUFFIXES:
            raise ValueError(f"Git-tracked path has no publishing rule: {path}")
        file = root / path
        if file.is_symlink() or file.resolve() != file or not file.is_file():
            raise ValueError(f"Site path must be a regular file: {path}")
        files[path] = file.read_bytes()
    if missing := REQUIRED - files.keys():
        raise ValueError(f"Required site files missing: {', '.join(sorted(missing))}")
    return files


def baseline_bytes(files):
    data = {
        "version": 1,
        "files": {path: describe(content) for path, content in files.items()},
    }
    return (
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def load_baseline(path):
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Unsupported Pages baseline version")
    files = data.get("files")
    if not isinstance(files, dict) or "index.html" not in files:
        raise ValueError("Pages baseline must include index.html")
    for name, entry in files.items():
        check_path(name)
        if (
            not isinstance(entry, dict)
            or entry.keys() != {"bytes", "sha256"}
            or type(entry["bytes"]) is not int
            or entry["bytes"] < 0
            or not isinstance(entry["sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
        ):
            raise ValueError(f"Invalid baseline entry for {name}")
    return files


class SiteDocument(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.links = []
        self.anchors = set()
        self.feed(content.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        for attr, value in attrs:
            if not value:
                continue
            if attr == "id" or (tag == "a" and attr == "name"):
                self.anchors.add(value)
            if attr in {"href", "src", "poster"}:
                self.links.append(value.strip())


def check_site(files):
    pages = {
        path: SiteDocument(data)
        for path, data in files.items()
        if path.lower().endswith(".html")
    }
    for path, page in pages.items():
        for link in page.links:
            target = urlsplit(urljoin(f"/{quote(path)}", link))
            if target.netloc or target.scheme:
                continue
            destination = unquote(target.path).lstrip("/")
            if not destination or destination.endswith("/"):
                destination += "index.html"
            elif destination not in files and f"{destination}/index.html" in files:
                destination += "/index.html"
            if destination not in files:
                raise ValueError(f"Broken local link in {path}: {link}")
            anchor = unquote(target.fragment)
            if (
                destination in pages
                and anchor
                and anchor not in pages[destination].anchors
            ):
                raise ValueError(f"Missing link target in {path}: {link}")
    for path, data in files.items():
        if path.lower().endswith(".pdf") and not data.startswith(b"%PDF-"):
            raise ValueError(f"Invalid PDF header: {path}")


def build(root, baseline, archive):
    files = read_site(root)
    expected = load_baseline(baseline)
    mismatches = set(expected) ^ set(files)
    mismatches.update(
        path
        for path in expected.keys() & files.keys()
        if describe(files[path]) != expected[path]
    )
    if mismatches:
        raise ValueError(f"Pages baseline mismatch: {', '.join(sorted(mismatches))}")
    check_site(files)
    with ZipFile(archive, "x") as bundle:
        for path, content in sorted(files.items()):
            entry = ZipInfo(path)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            bundle.writestr(entry, content)
    return len(files)


def restore(baseline, archive, destination):
    expected = load_baseline(baseline)
    files = {}
    with ZipFile(archive) as bundle:
        if sorted(bundle.namelist()) != sorted(expected):
            raise ValueError("Archive entries do not match the Pages baseline")
        for path, entry in expected.items():
            info = bundle.getinfo(path)
            if info.file_size != entry["bytes"] or stat.S_ISLNK(
                info.external_attr >> 16
            ):
                raise ValueError(f"Invalid archive entry: {path}")
            content = bundle.read(info)
            if describe(content) != entry:
                raise ValueError(
                    f"Archive content differs from the Pages baseline: {path}"
                )
            files[path] = content
    destination.mkdir()
    for name, content in files.items():
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            file.write(content)
    return len(files)


def smoke(baseline, url, attempts):
    expected = load_baseline(baseline)
    if attempts < 1:
        raise ValueError("At least one smoke check attempt is required")
    for attempt in range(attempts):
        failed = []
        for name, entry in expected.items():
            path = (
                name.removesuffix("index.html")
                if PurePosixPath(name).name == "index.html"
                else name
            )
            probe = f"{url.rstrip('/')}/{quote(path)}?pages-check={time.time_ns()}"
            try:
                request = Request(probe, headers={"Accept-Encoding": "identity"})
                with urlopen(request, timeout=10) as response:
                    if describe(response.read(entry["bytes"] + 1)) != entry:
                        failed.append(f"/{path}")
            except OSError:
                failed.append(f"/{path}")
        if not failed:
            return len(expected)
        if attempt + 1 < attempts:
            time.sleep(5)
    raise ValueError(f"Published bytes differ or are unavailable: {', '.join(failed)}")


def main():
    parser = argparse.ArgumentParser(
        description="Build and verify GitHub Pages snapshots"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("update-baseline")
    pack = commands.add_parser("build")
    pack.add_argument("archive", type=Path)
    unpack = commands.add_parser("restore")
    unpack.add_argument("baseline", type=Path)
    unpack.add_argument("archive", type=Path)
    unpack.add_argument("destination", type=Path)
    verify = commands.add_parser("smoke")
    verify.add_argument("baseline", type=Path)
    verify.add_argument("url")
    verify.add_argument("--attempts", type=int, default=1)
    args = parser.parse_args()

    try:
        if args.command == "update-baseline":
            files = read_site(ROOT)
            check_site(files)
            BASELINE.write_bytes(baseline_bytes(files))
            print(f"Recorded {len(files)} files in .github/pages-baseline.json")
        elif args.command == "build":
            count = build(ROOT, BASELINE, args.archive)
            print(f"Verified and packaged {count} files")
        elif args.command == "restore":
            count = restore(args.baseline, args.archive, args.destination)
            print(f"Verified and restored {count} files")
        else:
            count = smoke(args.baseline, args.url, args.attempts)
            print(f"Verified {count} published routes")
    except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
