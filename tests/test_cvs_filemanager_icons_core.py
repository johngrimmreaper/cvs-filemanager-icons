import os
import tempfile
import time
import unittest
from pathlib import Path

from cvs_filemanager_icons_core import (
    CvsEntry,
    CvsStatus,
    aggregate_directory_statuses,
    directory_status,
    get_filepath_from_uri,
    parse_entries_text,
    parse_ignore_tokens,
    status_from_entry,
    status_to_emblem,
    strongest_status,
)


class CvsStatusParserTests(unittest.TestCase):
    def test_parse_entries_text(self):
        entries = parse_entries_text(
            "/README/1.1/Fri Jul  3 19:00:00 2026//\n"
            "/newfile/0/dummy timestamp//\n"
            "/oldfile/-1.2/Fri Jul  3 19:00:00 2026//\n"
            "D/src////\n"
        )
        self.assertEqual([e.name for e in entries], ["README", "newfile", "oldfile", "src"])
        self.assertEqual(entries[1].revision, "0")
        self.assertTrue(entries[3].is_directory)

    def test_status_to_emblem(self):
        self.assertEqual(status_to_emblem(CvsStatus("clean")), "cvs-clean")
        self.assertEqual(status_to_emblem(CvsStatus("clean"), repo_root=True), "cvs-repo")
        self.assertEqual(status_to_emblem(CvsStatus("modified")), "cvs-modified")
        self.assertEqual(status_to_emblem(CvsStatus("added")), "cvs-added")
        self.assertEqual(status_to_emblem(CvsStatus("removed")), "cvs-removed")
        self.assertEqual(status_to_emblem(CvsStatus("missing")), "cvs-missing")
        self.assertEqual(status_to_emblem(CvsStatus("conflicted")), "cvs-conflicted")
        self.assertEqual(status_to_emblem(CvsStatus("unknown")), "cvs-unknown")
        self.assertEqual(status_to_emblem(CvsStatus("ignored")), "cvs-ignored")

    def test_status_from_entry_uses_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "README"
            path.write_text("hello\n")
            fixed = 1_783_102_400
            os.utime(path, (fixed, fixed))
            cvs_time = time.asctime(time.gmtime(fixed))

            clean = status_from_entry(tmp, CvsEntry("README", "1.1", cvs_time))
            modified = status_from_entry(tmp, CvsEntry("README", "1.1", "Fri Jul  3 19:00:00 2026"))
            self.assertEqual(clean.item, "clean")
            self.assertEqual(modified.item, "modified")

    def test_status_from_entry_special_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(status_from_entry(tmp, CvsEntry("added", "0", "dummy timestamp")).item, "added")
            self.assertEqual(status_from_entry(tmp, CvsEntry("removed", "-1.2", "Fri Jul  3 19:00:00 2026")).item, "removed")
            self.assertEqual(status_from_entry(tmp, CvsEntry("missing", "1.2", "Fri Jul  3 19:00:00 2026")).item, "missing")
            self.assertEqual(status_from_entry(tmp, CvsEntry("conflict", "1.2", "Fri Jul  3 19:00:00 2026+Fri Jul  3 19:01:00 2026")).item, "conflicted")

    def test_aggregate_directory_statuses_to_immediate_children(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "wc"
            sub = root / "src"
            (root / "CVS").mkdir(parents=True)
            (sub / "CVS").mkdir(parents=True)
            root.mkdir(exist_ok=True)
            sub.mkdir(exist_ok=True)

            tracked = root / "README"
            tracked.write_text("clean\n")
            fixed = 1_783_102_400
            os.utime(tracked, (fixed, fixed))
            cvs_time = time.asctime(time.gmtime(fixed))
            (root / "CVS" / "Entries").write_text(f"/README/1.1/{cvs_time}//\nD/src////\n")

            nested = sub / "main.c"
            nested.write_text("modified\n")
            (sub / "CVS" / "Entries").write_text("/main.c/1.1/Fri Jul  3 19:00:00 2026//\n")
            (sub / "local.tmp").write_text("unknown\n")

            statuses = aggregate_directory_statuses(str(root))
            self.assertEqual(statuses[str(tracked)].item, "clean")
            self.assertEqual(statuses[str(sub)].item, "modified")

    def test_directory_status_marks_repo_root_from_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "module"
            (root / "CVS").mkdir(parents=True)
            (root / "CVS" / "Entries").write_text("")
            emblems = directory_status(tmp)
            self.assertEqual(emblems[str(root)], "cvs-repo")

    def test_ignored_and_unknown_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CVS").mkdir()
            (root / "CVS" / "Entries").write_text("")
            (root / ".cvsignore").write_text("*.log\n")
            (root / "debug.log").write_text("ignored\n")
            (root / "scratch.txt").write_text("unknown\n")
            statuses = aggregate_directory_statuses(tmp)
            self.assertEqual(statuses[str(root / "debug.log")].item, "ignored")
            self.assertEqual(statuses[str(root / "scratch.txt")].item, "unknown")

    def test_parse_ignore_tokens_reset_marker_is_preserved(self):
        self.assertEqual(parse_ignore_tokens("*.o *.tmp\n!\n*.log\n"), ["*.o", "*.tmp", "!", "*.log"])

    def test_strongest_status_prefers_conflict_over_modified(self):
        status = strongest_status([CvsStatus("modified"), CvsStatus("conflicted"), CvsStatus("unknown")])
        self.assertEqual(status.item, "conflicted")

    def test_file_uri_decoding(self):
        self.assertEqual(get_filepath_from_uri("file:///tmp/CVS%20Project"), "/tmp/CVS Project")
        self.assertIsNone(get_filepath_from_uri("trash:///tmp/file"))


if __name__ == "__main__":
    unittest.main()
