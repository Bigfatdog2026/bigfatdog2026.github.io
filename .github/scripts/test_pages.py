import subprocess
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zipfile import ZipFile

import pages


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


class PagesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.source = self.directory / "source"
        self.source.mkdir()
        self.baseline = self.directory / "baseline.json"
        self.files = {
            "index.html": b'<a href="wheel/#spin">Play</a><a href="cv.pdf">CV</a>',
            "wheel/index.html": b'<a href="../" id="spin">Home</a>',
            "grandpa/index.html": b'<a href="../">Home</a>',
            "llm101/index.html": b'<a href="../">Home</a>',
            "cv.pdf": b"%PDF-1.7\n",
        }
        for name, content in self.files.items():
            path = self.source / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(content)
        self.git("init", "-q")
        self.git("add", ".")
        self.baseline.write_bytes(pages.baseline_bytes(self.files))

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.source, check=True, capture_output=True)

    def archive(self, name="site.zip", baseline=None):
        archive = self.directory / name
        pages.build(self.source, baseline or self.baseline, archive)
        return archive

    def test_build_has_stable_bytes(self):
        self.assertEqual(
            self.archive().read_bytes(), self.archive("again.zip").read_bytes()
        )

    def test_rejects_source_changes_without_a_reviewed_baseline(self):
        archive = self.directory / "site.zip"
        (self.source / "index.html").write_bytes(self.files["index.html"] + b"changed")
        with self.assertRaisesRegex(ValueError, "baseline mismatch: index.html"):
            self.archive()
        self.assertFalse(archive.exists())

    def test_rejects_added_tracked_files(self):
        (self.source / "new.css").write_text("body {}", encoding="utf-8")
        self.git("add", "new.css")
        with self.assertRaisesRegex(ValueError, "baseline mismatch: new.css"):
            self.archive()

    def test_rejects_removed_required_files(self):
        (self.source / "cv.pdf").rename(self.directory / "removed.pdf")
        self.git("add", "-u")
        with self.assertRaisesRegex(ValueError, "Required site files missing: cv.pdf"):
            self.archive()

    def test_rejects_broken_links_even_with_an_updated_baseline(self):
        self.files["index.html"] = b'<a href="wheel/#absent">Play</a>'
        (self.source / "index.html").write_bytes(self.files["index.html"])
        self.baseline.write_bytes(pages.baseline_bytes(self.files))
        with self.assertRaisesRegex(ValueError, "Missing link target"):
            self.archive()

    def test_rejects_archives_with_a_different_inventory_or_content(self):
        replaced = self.files | {"index.html": b"!" * len(self.files["index.html"])}
        cases = [
            (
                "extra.zip",
                self.files | {"extra.html": b"extra"},
                "entries do not match",
            ),
            (
                "missing.zip",
                {"index.html": self.files["index.html"]},
                "entries do not match",
            ),
            ("changed.zip", replaced, "content differs"),
        ]
        for name, files, message in cases:
            with self.subTest(name=name):
                archive = self.directory / name
                with ZipFile(archive, "w") as bundle:
                    for path, content in files.items():
                        bundle.writestr(path, content)
                target = self.directory / "unpacked"
                with self.assertRaisesRegex(ValueError, message):
                    pages.restore(self.baseline, archive, target)
                self.assertFalse(target.exists())

    def test_publish_next_version_and_rollback_to_exact_bytes(self):
        original = self.archive()
        updated = self.files | {
            "index.html": self.files["index.html"] + b"<p>New version</p>"
        }
        (self.source / "index.html").write_bytes(updated["index.html"])
        second_baseline = self.directory / "next-baseline.json"
        second_baseline.write_bytes(pages.baseline_bytes(updated))
        next_archive = self.archive("next.zip", baseline=second_baseline)
        served = self.directory / "served"
        pages.restore(second_baseline, next_archive, served)
        handler = partial(QuietHandler, directory=str(served))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                self.assertEqual(
                    pages.smoke(second_baseline, url, attempts=1), len(updated)
                )
                with self.assertRaisesRegex(ValueError, "Published bytes differ"):
                    pages.smoke(self.baseline, url, attempts=1)
                served.rename(self.directory / "forward")
                pages.restore(self.baseline, original, served)
                self.assertEqual(
                    pages.smoke(self.baseline, url, attempts=1), len(self.files)
                )
                self.assertEqual(
                    (served / "index.html").read_bytes(), self.files["index.html"]
                )
            finally:
                server.shutdown()
                worker.join()
