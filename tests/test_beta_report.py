import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from decimator_net.beta_report import template, validate


class BetaReportTests(unittest.TestCase):
    def test_report_requires_restore_and_evidence_for_pass(self):
        report = template()
        report.update(wheel_sha256="a" * 64, model_prefix="KPA", hardware_revision="unknown",
                      firmware="2.0", ucp_version="3.0.6")
        row = report["results"][0]
        row.update(control="SD Input Aspect", baseline="0", requested="2",
                   expected="2", observed="2", result="pass")
        with self.assertRaisesRegex(ValueError, "independent evidence"):
            validate(report)
        row.update(restore="exact", independent_evidence="redacted screenshot")
        self.assertEqual(validate(report), report)
        report["model_prefix"] = "XXX"
        with self.assertRaisesRegex(ValueError, "supported"):
            validate(report)

    def test_cli_template_and_validation_are_local(self):
        def run(*args):
            return subprocess.run([sys.executable, "-m", "decimator_net.cli", *args],
                                  capture_output=True, text=True)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            self.assertEqual(run("--beta-report-template", str(path)).returncode, 0)
            original = path.read_bytes()
            self.assertNotEqual(run("--beta-report-template", str(path)).returncode, 0)
            self.assertEqual(path.read_bytes(), original)
            self.assertNotEqual(run("--beta-report", str(path)).returncode, 0)
            report = json.loads(original)
            report.update(wheel_sha256="b" * 64, model_prefix="MQD", hardware_revision="unknown",
                          firmware="unknown", ucp_version="unknown")
            report["results"][0]["control"] = "Output Format"
            path.write_text(json.dumps(report))
            result = run("--beta-report", str(path))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), report)
