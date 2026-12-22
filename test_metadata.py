"""Offline checks. No real records, credentials or external executables required."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
import Get_NCBI_genomes_metadata_V2 as app

XML = ('<DocumentSummary uid="42"><AssemblyAccession>TEST.1</AssemblyAccession>'
       '<Meta><Stats><Stat category="size">123</Stat></Stats></Meta></DocumentSummary>')
REPORT = json.dumps({"reports": [{"accession": "TEST.1", "assembly_stats": {"gc_percent": 42}}]})


class MetadataTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.addCleanup(self.close_logs)

    def close_logs(self):
        for handler in app.logger.handlers[:]:
            app.logger.removeHandler(handler)
            handler.close()

    def test_compact_xml(self):
        row, = app.parse_genomes(XML)
        self.assertEqual((row["ID"], row["size"]), ("42", "123"))

    def test_concatenated_records(self):
        self.assertEqual(len(app.parse_genomes(XML + XML)), 2)

    def test_multiple_projects(self):
        projects = "<GB_BioProjects>" + "".join(
            f"<Bioproj><BioprojectAccn>{i}</BioprojectAccn></Bioproj>"
            for i in ["A", "B"]) + "</GB_BioProjects>"
        row, = app.parse_genomes(XML.replace("<Meta>", projects + "<Meta>"))
        self.assertEqual(row["BioProject_Accn"], "A;B")

    def test_missing_id(self):
        with self.assertRaises(ValueError):
            app.parse_genomes(XML.replace("TEST.1", ""))

    def test_query_in_one_argument(self):
        with patch.object(app.subprocess, "run") as run:
            run.return_value.stdout = "result"
            app.run_tool(["tool", "one argument"])
            self.assertEqual(run.call_args.args[0], ["tool", "one argument"])
            self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_truncated_batch(self):
        with patch.object(app, "run_tool", side_effect=["q", "42 43", XML]):
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                app.fetch_ncbi_data("Example")

    def test_mismatched_accession(self):
        with patch.object(app, "run_tool", return_value=REPORT):
            with self.assertRaises(ValueError):
                app.fetch_datasets_metadata("OTHER")

    def test_repeated_ids_preserve_rows(self):
        with patch.object(app, "run_tool", return_value=REPORT) as call:
            table = app.enrich(app.parse_genomes(XML + XML), 2, "missing.log")
        self.assertEqual(call.call_count, 1)
        self.assertEqual(table["gc_percent"].tolist(), [42, 42])

    def test_partial_failure(self):
        with patch.object(app, "run_tool", return_value=REPORT):
            with self.assertLogs(app.logger, "ERROR"):
                table = app.enrich(app.parse_genomes(XML + XML.replace("TEST.1", "OTHER")),
                                   2, "missing.log")
        self.assertEqual(table.datasets_status.tolist(), ["ok", "missing"])
        self.assertIn("OTHER", Path("missing.log").read_text())

    def simulate(self, response):
        with patch.object(app.shutil, "which", return_value="mock"), patch.object(
                app, "run_tool", side_effect=["q", "42", XML, response]):
            return app.main(["Example"])

    def test_complete_cli(self):
        self.assertEqual(self.simulate(REPORT), 0)
        self.assertEqual(pd.read_csv("genomes_metadata.csv").datasets_status[0], "ok")
        self.assertEqual(pd.read_excel("genomes_metadata.xlsx").gc_percent[0], 42)

    def test_all_enrichment_failed(self):
        self.assertEqual(self.simulate("invalid JSON"), 3)
        row = pd.read_csv("genomes_metadata.csv").iloc[0]
        self.assertEqual((row.AssemblyAccession, row.datasets_status), ("TEST.1", "missing"))
        self.assertIn("TEST.1", Path("missing_metadata.log").read_text())

    def test_existing_spreadsheet(self):
        original = Path("genomes_metadata.xlsx")
        original.write_bytes(b"original")
        self.assertEqual(self.simulate(REPORT), 0)
        self.assertEqual(original.read_bytes(), b"original")
        self.assertTrue(Path("genomes_metadata_1.csv").exists())
        self.assertTrue(Path("genomes_metadata_1.xlsx").exists())

    def test_bad_worker_count(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            app.main(["Example", "--max-workers", "0"])

    def test_missing_tools(self):
        with patch.object(app.shutil, "which", return_value=None):
            self.assertEqual(app.main(["Example"]), 1)
        self.assertFalse(Path("genomes_metadata.csv").exists())

    def test_escaped_meta(self):
        data = XML.replace("<Meta>", "<Meta>&lt;assembly-level&gt;draft&lt;/assembly-level&gt;").replace(
            '<Stats><Stat category="size">123</Stat></Stats>', '')
        self.assertEqual(app.parse_genomes(data)[0]["AssemblyLevel"], "draft")

    def test_plain_text_stat(self):
        data = XML.replace(' category="size"', '')
        self.assertEqual(app.parse_genomes(data)[0]["AssemblyAccession"], "TEST.1")

    def test_optional_fields_as_text(self):
        data = XML.replace("<Meta>", "<Busco>none</Busco><Synonym>none</Synonym><Meta>")
        self.assertEqual(app.parse_genomes(data)[0]["BuscoTotalCount"], "")

    def test_check_is_offline_and_read_only(self):
        with patch.object(app.shutil, "which", return_value="mock"), patch.object(
                app, "run_tool") as run, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(app.main(["--check"]), 0)
            run.assert_not_called()
        self.assertFalse(list(Path.cwd().iterdir()))

    def test_check_missing_tool(self):
        buf = io.StringIO()
        with patch.object(app.shutil, "which", side_effect=["a", None, "c"]), (
                contextlib.redirect_stdout(buf)), contextlib.redirect_stderr(buf):
            self.assertEqual(app.main(["--check"]), 1)
        self.assertIn("efetch: NOT FOUND", buf.getvalue())

    def test_null_counts(self):
        result = app.parse_report({"annotation_info": {"stats": {"gene_counts": None}}}, "TEST.1")
        self.assertIsNone(result["total_genes"])
