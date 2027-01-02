import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import download_genomes as app


class DownloadTests(unittest.TestCase):
    a = "GCF_000000001.1"
    b = "GCA_000000002.2"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.csv = Path(temp.name) / "selection.csv"
        self.out = self.csv.with_suffix(".zip")
        self.csv.write_text(f"\ufeffAssemblyAccession,Notes\n{self.a},local\n"
                            f"{self.b},local\n{self.a},local\n", encoding="utf-8")

    def test_versions_and_deduplication(self):
        self.assertEqual(app.selected_accessions(self.csv), [self.a, self.b])

    def test_bad_selection(self):
        for content in ("Other\n", "AssemblyAccession\n",
                        "AssemblyAccession\nGCF_000000001\n",
                        "AssemblyAccession\n--help\n"):
            self.csv.write_text(content)
            with self.assertRaises(ValueError):
                app.selected_accessions(self.csv)

    @patch("download_genomes.subprocess.run")
    def test_preview_is_offline(self, run):
        with patch("sys.argv", ["preview", str(self.csv)]), patch("builtins.print"):
            app.main()
        run.assert_not_called()

    def package(self, path, ids):
        with ZipFile(path, "w") as z:
            for acc in ids:
                z.writestr(f"ncbi_dataset/data/{acc}/{acc}_demo_genomic.fna", ">demo\nN\n")

    def test_download_only_sends_ids(self):
        def fake(cmd, check):
            self.assertTrue(check)
            manifest = Path(cmd[cmd.index("--inputfile") + 1])
            self.assertEqual(manifest.read_text().splitlines(), [self.a, self.b])
            self.package(Path(cmd[cmd.index("--filename") + 1]), [self.a, self.b])
        with patch("download_genomes.subprocess.run", side_effect=fake):
            app.download(app.selected_accessions(self.csv), self.out)
        app.verify_package(self.out, [self.a, self.b])

    def test_incomplete_or_unexpected(self):
        self.package(self.out, [self.a])
        for expected in ([self.a, self.b], [self.b]):
            with self.assertRaises(ValueError):
                app.verify_package(self.out, expected)

    @patch("download_genomes.subprocess.run")
    def test_no_overwrite(self, run):
        self.out.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            app.download([self.a], self.out)
        run.assert_not_called()
        self.assertEqual(self.out.read_bytes(), b"existing")

    def test_failed_download(self):
        error = subprocess.CalledProcessError(1, "datasets")
        with patch("download_genomes.subprocess.run", side_effect=error):
            with self.assertRaises(subprocess.CalledProcessError):
                app.download([self.a], self.out)
        self.assertEqual(list(self.out.parent.iterdir()), [self.csv])
