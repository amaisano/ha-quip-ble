"""This repository's audit settings catch what they are there for.

tests/test_privacy_audit.py tests the shared checks of
scripts/audit_no_secrets.py. This file tests the settings in its config block
that belong to this repository: the advertisement rule, the extra patterns and
the capture files of tools/quip_ble_probe.py. Text that the audit rejects is
put together at run time, so this file stays clean. If a git-ignored
.local-*.json capture file exists, its values are compared by content only;
no test prints them.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from custom_components.quip_ble.parser import QUIP_COMPANY_ID, decode_advertisement

ROOT = Path(__file__).resolve().parents[1]
AUDIT_PATH = ROOT / "scripts" / "audit_no_secrets.py"

_SPEC = importlib.util.spec_from_file_location("audit_no_secrets", AUDIT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
audit = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(audit)

# Six consecutive bytes that are in no placeholder range, and the synthetic
# test brush of tests/common.py and docs/02.
OTHER = [f"{value:02x}" for value in range(0x5A, 0x60)]
SYNTHETIC = ["aa", "bb", "cc", "dd", "ee", "ff"]
HARDWARE = ["06", "01", "02"]
REST = ["02", "06", "04", "00", "00", "03", "2f", "00"]
ADVERT_LABEL = "Hardware address inside a quip advertisement -> '"


def advert_notations(address: list[str]) -> dict[str, str]:
    """An 18-byte 0x07F8 payload around the address, in the ways the repository writes one."""
    frame = ["00", *address, *HARDWARE, *REST]
    groups = (["00"], address, HARDWARE, REST[0:3], REST[3:6], REST[6:7], REST[7:8])
    return {
        "bare": 'raw = bytes.fromhex("' + "".join(frame) + '")',
        "upper case": "payload " + "".join(frame).upper(),
        "docs/02 layout": "Example frame: `" + " | ".join(" ".join(group) for group in groups) + "`",
        "spaced": " ".join(frame),
        "cut short": "".join(frame[:10]),
        # Flags, the manufacturer data with its company ID, the 0xFD8D service.
        "whole advertising packet": "020106" + "15fff807" + "".join(frame) + "03038dfd",
    }


def labels(issues: list[str]) -> str:
    return "\n".join(issues) or "(no findings)"


def _strings(value: object) -> list[str]:
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return [str(value)] if value not in (None, "") else []


class TestAdvertisementRule(unittest.TestCase):
    def test_address_in_an_advert_is_reported(self) -> None:
        wanted = ADVERT_LABEL + ":".join(OTHER) + "'"
        for name, text in advert_notations(OTHER).items():
            with self.subTest(notation=name):
                issues = audit.scan_text("first line\n" + text + "\n")
                self.assertTrue(any(issue == "2: " + wanted for issue in issues), labels(issues))

    def test_synthetic_brush_passes(self) -> None:
        for name, text in advert_notations(SYNTHETIC).items():
            with self.subTest(notation=name):
                self.assertEqual(audit.scan_text(text), [])

    def test_rule_reads_the_bytes_the_parser_reads(self) -> None:
        # parser.decode_advertisement takes the address from payload[1:7].
        frame = "".join(["00", *OTHER, *HARDWARE, *REST])
        advert = decode_advertisement(QUIP_COMPANY_ID, bytes.fromhex(frame))
        assert advert is not None
        found = audit.payload_addresses(frame)
        self.assertEqual([address for _, _, address in found], [advert.mac_prefix_hex.lower()])


class TestExtraPatterns(unittest.TestCase):
    def test_identifiers_of_the_replaced_test_are_still_reported(self) -> None:
        other = "".join(OTHER)
        brush_id = "".join(OTHER[1:] + HARDWARE)
        cases = [
            ("Device identifier (UUID)", "peripheral 1b2c3d4e-5f60-4a7b-8c9d-" + other.upper()),
            ("Device identifier (UUID)", "char f4c30003" + "-b48a-58a8-a24c-" + "703da5359580"),
            ("Email address", "contact someone" + "@" + "example.org for it"),
            ("IPv4-shaped value", "reached from 93." + "184.216.34"),
            ("Bare 12 hex digits", "address " + other),
            ("Bare 12 hex digits", "address = 0x" + other.upper()),
            ("Bare 12 hex digits", "name quip-" + other),
            ("Bare 16 hex digits", "unique_id " + brush_id.upper()),
            ("Bare 16 hex digits", "quip_ble_" + brush_id + "_battery"),
            ("Hex run of more than 16 digits", "value " + other + brush_id),
            ("Six or more spaced hex bytes", "bytes " + " ".join(OTHER) + " end"),
            ("Six or more spaced hex bytes", "| " + " ".join(OTHER).upper() + " |"),
            ("Six or more spaced hex bytes", "it can be " + " ".join(OTHER)),
            ("Six or more spaced hex bytes", " ".join(OTHER) + " 42 dBm"),
            ("Six or more spaced hex bytes", " | ".join(OTHER)),
            ("Six or more spaced hex bytes", "\t".join(OTHER)),
            ("Six or more spaced hex bytes", "2b 04 " + " ".join(OTHER) + " 66 ce"),
            ("Six or more spaced hex bytes", "id " + " ".join(OTHER[1:] + HARDWARE)),
            ("Six or more spaced hex bytes", " ".join(["01", *OTHER, "06", "01", "03"])),
        ]
        for label, line in cases:
            with self.subTest(label=label, line=line[:12]):
                issues = audit.scan_text("harmless\n" + line + "\n")
                self.assertTrue(any(issue.startswith("2: " + label) for issue in issues), labels(issues))

    def test_documented_and_synthetic_values_pass(self) -> None:
        lines = [
            "firmware 2.6.4.0 on Home Assistant 2026.11.3, card v0.41.0-beta.3",
            "service 0000fd8d-0000-1000-8000-00805f9b34fb",
            "characteristics f4c30001-b48a-58a8-a24c-703da5359580 and F4C30002-B48A-58A8-A24C-703DA5359580",
            'MAC_A = bytes.fromhex("aabbccddee01")',
            'BRUSH_UUID = "BBCCDDEE01060102"',
            "sensor.quip_rev_smart_ee01_session_history",
            "requests `05 00 e2 fa`, `04046b19fecd23a7` and `2b 04 00 01 00 02 66 ce`",
            "custom_components/quip_ble/brand/icon@2x.png",
            "codeowners: @ciaran-png, built by [@ciaran-png](https://github.com/ciaran-png)",
            "uses: actions/checkout@v4",
            "offsets `13, 14, 18, 20, 24, 26` and times 10 20 30 40 50 60",
            "activations 1796854222 at 2026-12-10T02:15:01+00:00",
        ]
        for line in lines:
            with self.subTest(line=line[:24]):
                self.assertEqual(audit.scan_text(line), [], labels(audit.scan_text(line)))

    def test_file_names_are_checked_with_the_same_patterns(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "icon@2x.txt").write_text("fine\n", encoding="utf-8")
            (root / ("brush-" + "".join(OTHER) + ".md")).write_text("fine\n", encoding="utf-8")
            _, failures = audit.audit_tree(root)
        self.assertEqual(len(failures), 1, labels(failures))
        self.assertIn("file name: Bare 12 hex digits", failures[0])


class TestLeakIsCaught(unittest.TestCase):
    def run_audit(self, root: Path) -> tuple[int, str]:
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            status = audit.main(["--root", str(root)])
        return status, output.getvalue() + errors.getvalue()

    def test_audit_fails_on_a_tree_with_a_real_looking_brush(self) -> None:
        # Stands in for a capture pasted into the docs and a fixture: the
        # address is made here and written nowhere else.
        address = ":".join(OTHER)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "docs").mkdir()
            (root / "tests").mkdir()
            (root / "README.md").write_text("# fine\n", encoding="utf-8")
            status, text = self.run_audit(root)
            self.assertEqual(status, 0, text)

            notations = advert_notations(OTHER)
            leaks = {
                "docs/notes.md": "# Capture\n\n" + notations["docs/02 layout"] + "\n",
                "tests/fixture.py": notations["bare"] + "\n",
                "tests/common.py": 'BRUSH_ADDRESS = "' + address.upper() + '"\n',
            }
            for name, text in leaks.items():
                (root / name).write_text(text, encoding="utf-8")
            status, text = self.run_audit(root)
        self.assertEqual(status, 1, text)
        self.assertIn("docs/notes.md:3: " + ADVERT_LABEL + address, text)
        self.assertIn("tests/fixture.py:1: " + ADVERT_LABEL + address, text)
        self.assertIn("tests/common.py:1: Hardware address (MAC) -> '" + address.upper(), text)


class TestCaptureFiles(unittest.TestCase):
    def tracked_files(self) -> list[str]:
        try:
            out = subprocess.run(
                ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True,
            ).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("not a git checkout")
        return out.splitlines()

    def test_probe_capture_names_are_ignored_and_skipped(self) -> None:
        # The probe's logs hold real addresses: every default name must be one
        # that .gitignore covers, and other names get a warning. The audit
        # skips exactly those names and refuses any other .local-* file.
        probe = (ROOT / "tools" / "quip_ble_probe.py").read_text(encoding="utf-8")
        self.assertIn('const=Path(".local-scan.jsonl")', probe)
        self.assertIn('startswith(".local-")', probe)
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".local-*", ignore)
        defaults = set(re.findall(r'(?:const|default)=Path\("([^"]+)"\)', probe))
        self.assertIn(".local-scan.jsonl", defaults)
        for name in sorted(defaults):
            with self.subTest(name=name):
                self.assertTrue(name.startswith(".local-"))
                self.assertIn(name, audit.SKIPPED_NAMES)
        skipped_captures = {name for name in audit.SKIPPED_NAMES if name.startswith(".local-")}
        self.assertEqual(skipped_captures, defaults | {".local-brush.json"})

    def test_any_other_local_file_fails_the_audit(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name in sorted(audit.SKIPPED_NAMES):
                (root / name).write_text("{}\n", encoding="utf-8")
            (root / ".local-notes.json").write_text("{}\n", encoding="utf-8")
            (root / "scan.jsonl").write_text("{}\n", encoding="utf-8")
            checked, failures = audit.audit_tree(root)
        self.assertEqual(checked, 2)
        self.assertEqual(
            failures,
            [
                ".local-notes.json: local bench scratch file must live outside the repository",
                "scan.jsonl: forbidden file extension '.jsonl'",
            ],
        )

    def test_git_file_of_a_linked_worktree_is_skipped(self) -> None:
        # In a linked worktree .git is a file with the path of the main
        # checkout in it. The path is put together here.
        pointer = "gitdir: " + "/".join(["", "Users", "someone", "repo", ".git", "worktrees", "copy"])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / ".git").write_text(pointer + "\n", encoding="utf-8")
            (root / "README.md").write_text("# fine\n", encoding="utf-8")
            checked, failures = audit.audit_tree(root)
        self.assertEqual((checked, failures), (1, []))

    def test_nothing_the_audit_skips_is_tracked(self) -> None:
        # The audit does not open what it skips, so git must not hold any of it.
        held = [
            path
            for path in self.tracked_files()
            if Path(path).name in audit.SKIPPED_NAMES
            or Path(path).name.startswith(".local-")
            or audit.SKIPPED_DIRS.intersection(Path(path).parts)
        ]
        self.assertEqual(held, [])

    def test_local_capture_values_are_nowhere_else(self) -> None:
        local_files = sorted(ROOT.glob(".local-*.json"))
        if not local_files:
            self.skipTest("no local capture file")
        values: set[str] = set()
        for path in local_files:
            try:
                found = _strings(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
            # Short values (a battery percent, a flag) would match by chance.
            values.update(v.lower() for v in found if len(re.sub(r"[^0-9a-z]", "", v.lower())) >= 8)
        # The audit reports file names and line numbers. Never the values.
        _, failures = audit.audit_tree(ROOT, values)
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
