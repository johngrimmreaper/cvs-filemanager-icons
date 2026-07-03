#!/usr/bin/env python3
"""Core CVS status logic for cvs-filemanager-icons.

The module deliberately avoids importing GI so it can be tested without
Nautilus, Nemo, or Caja installed. The file-manager extension imports this
module and only adds the GI-specific InfoProvider glue.

CVS is old enough that there is no modern local status database comparable to
Git, Subversion, Mercurial, or Bazaar/Breezy. This module therefore computes a
local, non-network status view from CVS administrative files, mainly
``CVS/Entries`` and ``.cvsignore``. It intentionally does not ask a remote CVS
server whether newer revisions exist.
"""
from __future__ import annotations

import fnmatch
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple
from urllib.parse import unquote, urlparse

PROJECT_NAME = "cvs-filemanager-icons"
CONFIG_DIR = os.path.join(os.getenv("XDG_CONFIG_HOME", os.path.join(os.getenv("HOME", ""), ".config")), PROJECT_NAME)
BLACKLIST_FILE = os.path.join(CONFIG_DIR, "blacklist.conf")

BLACKLIST_TEMPLATE = """# cvs-filemanager-icons blacklist file.
#
# The extension ignores files in any directories listed in this file and in
# their subdirectories.
#
# Blank lines and lines beginning with '#' are ignored. End-of-line comments
# are not supported; a '#' inside a line is treated as part of the path.
#
# Example:
# /home/reaper/vendor/huge-cvs-working-tree
"""

# Default CVS ignore patterns from classic CVS behavior, with a few harmless
# generated-file patterns kept explicit for readability.
CVS_DEFAULT_IGNORE_PATTERNS = [
    "RCS",
    "SCCS",
    "CVS",
    "CVS.adm",
    "RCSLOG",
    "cvslog.*",
    "tags",
    "TAGS",
    ".make.state",
    ".nse_depinfo",
    "*~",
    "#*",
    ".#*",
    ",*",
    "_$*",
    "*$",
    "*.old",
    "*.bak",
    "*.BAK",
    "*.orig",
    "*.rej",
    ".del-*",
    "*.a",
    "*.olb",
    "*.o",
    "*.obj",
    "*.so",
    "*.Z",
    "*.elc",
    "*.ln",
    "core",
]


class CvsError(RuntimeError):
    """Base class for CVS status errors."""


class CvsNotAWorkingTree(CvsError):
    """Raised when a path is not inside a CVS working tree."""


@dataclass(frozen=True)
class CvsEntry:
    """Raw metadata for one CVS/Entries line."""

    name: str
    revision: str = ""
    timestamp: str = ""
    options: str = ""
    tag_or_date: str = ""
    is_directory: bool = False

    @property
    def has_conflict_timestamp(self) -> bool:
        return "+" in self.timestamp

    @property
    def clean_timestamp(self) -> str:
        return self.timestamp.split("+", 1)[0]


@dataclass(frozen=True)
class CvsStatus:
    """Collapsed CVS status for one path."""

    item: str = "none"

    @property
    def severity(self) -> int:
        return status_severity(self)

    @property
    def emblem(self) -> Optional[str]:
        return status_to_emblem(self)


STATUS_SEVERITY = {
    "none": 0,
    "clean": 1,
    "ignored": 2,
    "unknown": 3,
    "added": 5,
    "removed": 6,
    "missing": 7,
    "modified": 8,
    "conflicted": 10,
}


def status_severity(status: CvsStatus) -> int:
    return STATUS_SEVERITY.get(status.item, STATUS_SEVERITY["conflicted"])


def status_to_emblem(status: CvsStatus, *, repo_root: bool = False) -> Optional[str]:
    """Map a parsed CVS status to an installed emblem name."""
    if status.item == "conflicted":
        return "cvs-conflicted"
    if status.item == "modified":
        return "cvs-modified"
    if status.item == "added":
        return "cvs-added"
    if status.item == "removed":
        return "cvs-removed"
    if status.item == "missing":
        return "cvs-missing"
    if status.item == "unknown":
        return "cvs-unknown"
    if status.item == "ignored":
        return "cvs-ignored"
    if status.item in {"clean", "none"}:
        return "cvs-repo" if repo_root else "cvs-clean"
    return "cvs-error"


def strongest_status(statuses: Iterable[CvsStatus]) -> CvsStatus:
    statuses = list(statuses)
    if not statuses:
        return CvsStatus("clean")
    return max(statuses, key=lambda s: s.severity)


def ensure_blacklist_file() -> None:
    try:
        os.makedirs(os.path.dirname(BLACKLIST_FILE), exist_ok=True)
        if not os.path.exists(BLACKLIST_FILE):
            with open(BLACKLIST_FILE, "w", encoding="utf-8") as f:
                f.write(BLACKLIST_TEMPLATE)
    except OSError:
        # A broken home/config directory should not break the file manager.
        return


def read_blacklist() -> List[str]:
    ensure_blacklist_file()
    paths: List[str] = []
    try:
        with open(BLACKLIST_FILE, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                paths.append(os.path.abspath(os.path.expanduser(line)).rstrip(os.sep) + os.sep)
    except OSError:
        return []
    return paths


def blacklisted(path: str, blacklist: Optional[Sequence[str]] = None) -> bool:
    path = os.path.abspath(path).rstrip(os.sep) + os.sep
    for entry in blacklist if blacklist is not None else read_blacklist():
        if path.startswith(entry):
            return True
    return False


def get_filepath_from_uri(uri: str) -> Optional[str]:
    """Extract an absolute local path from a file-manager URI."""
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return None
    netloc = unquote(parsed.netloc)
    path = unquote(parsed.path)
    return os.path.abspath(os.path.join(os.sep + netloc, path.lstrip(os.sep)))


def get_filepath(file_info) -> Optional[str]:
    """Extract an absolute local path from a Nautilus/Nemo/Caja FileInfo."""
    try:
        return get_filepath_from_uri(file_info.get_uri())
    except Exception:
        return None


def entries_file(directory: str) -> str:
    return os.path.join(directory, "CVS", "Entries")


def has_cvs_admin(directory: str) -> bool:
    return os.path.isfile(entries_file(directory))


def find_cvs_admin_ancestor(path: str) -> Optional[str]:
    """Return nearest ancestor containing CVS/Entries, if any."""
    current = Path(path).resolve()
    if current.is_file():
        current = current.parent
    for candidate in (current, *current.parents):
        if has_cvs_admin(str(candidate)):
            return str(candidate)
    return None


def cvs_tree_root(path: str) -> Optional[str]:
    """Return the topmost contiguous CVS-controlled ancestor."""
    ancestor = find_cvs_admin_ancestor(path)
    if ancestor is None:
        return None
    root = Path(ancestor).resolve()
    while root.parent != root and has_cvs_admin(str(root.parent)):
        root = root.parent
    return str(root)


def is_cvs_root(path: str) -> bool:
    root = cvs_tree_root(path)
    return root is not None and os.path.abspath(path) == os.path.abspath(root)


def parse_entries_text(text: str) -> List[CvsEntry]:
    """Parse CVS/Entries content.

    File entries have the shape ``/name/revision/timestamp/options/tag``.
    Directory entries have the shape ``D/name/...``. CVS names cannot contain a
    slash, which keeps this parser intentionally simple.
    """
    entries: List[CvsEntry] = []
    for raw in text.splitlines():
        line = raw.rstrip("\n")
        if not line:
            continue
        if line.startswith("D/"):
            parts = line.split("/")
            if len(parts) >= 2 and parts[1]:
                entries.append(CvsEntry(name=parts[1], is_directory=True))
            continue
        if line.startswith("/"):
            parts = line.split("/")
            if len(parts) >= 5 and parts[1]:
                entries.append(
                    CvsEntry(
                        name=parts[1],
                        revision=parts[2],
                        timestamp=parts[3],
                        options=parts[4],
                        tag_or_date=parts[5] if len(parts) > 5 else "",
                        is_directory=False,
                    )
                )
    return entries


def read_entries(directory: str) -> List[CvsEntry]:
    try:
        with open(entries_file(directory), encoding="utf-8", errors="replace") as f:
            return parse_entries_text(f.read())
    except OSError:
        return []


def cvs_timestamp_for_file(path: str) -> str:
    """Return CVS-style timestamp for a working file.

    CVS stores the timestamp it last knew for a working file in Entries. Classic
    CVS uses an asctime-like UTC timestamp, so we compare against the same
    representation. The comparison is intentionally exact; when timestamps do
    not match, CVS itself would need to inspect file contents to decide whether
    the file is really modified, but a file-manager extension should stay cheap.
    """
    return time.asctime(time.gmtime(os.path.getmtime(path)))


def status_from_entry(directory: str, entry: CvsEntry) -> CvsStatus:
    path = os.path.join(directory, entry.name)
    if entry.is_directory:
        return CvsStatus("clean") if os.path.isdir(path) else CvsStatus("missing")

    if entry.has_conflict_timestamp:
        return CvsStatus("conflicted")

    if entry.revision == "0" or entry.revision.startswith("0."):
        return CvsStatus("added")

    if entry.revision.startswith("-"):
        return CvsStatus("removed")

    if not os.path.exists(path):
        return CvsStatus("missing")

    timestamp = entry.clean_timestamp.strip()
    if not timestamp or timestamp.lower() in {"dummy timestamp", "dummy", "initial"}:
        return CvsStatus("modified")

    try:
        return CvsStatus("clean" if cvs_timestamp_for_file(path) == timestamp else "modified")
    except OSError:
        return CvsStatus("missing")


def parse_ignore_tokens(text: str) -> List[str]:
    tokens: List[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        tokens.extend(line.split())
    return tokens


def ignore_patterns_for_directory(directory: str) -> List[str]:
    patterns = list(CVS_DEFAULT_IGNORE_PATTERNS)
    env_patterns = os.getenv("CVSIGNORE", "")
    for token in env_patterns.split():
        if token == "!":
            patterns = []
        else:
            patterns.append(token)

    cvsignore = os.path.join(directory, ".cvsignore")
    try:
        with open(cvsignore, encoding="utf-8", errors="replace") as f:
            tokens = parse_ignore_tokens(f.read())
    except OSError:
        tokens = []
    for token in tokens:
        if token == "!":
            patterns = []
        else:
            patterns.append(token)
    return patterns


def ignored_name(name: str, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


def directory_immediate_statuses(directory: str) -> Dict[str, CvsStatus]:
    """Return local CVS statuses for immediate children of one directory."""
    directory = os.path.abspath(directory)
    if blacklisted(directory) or not has_cvs_admin(directory):
        return {}

    result: Dict[str, CvsStatus] = {}
    known: Set[str] = {"CVS"}

    for entry in read_entries(directory):
        known.add(entry.name)
        path = os.path.join(directory, entry.name)
        result[path] = status_from_entry(directory, entry)

    patterns = ignore_patterns_for_directory(directory)
    try:
        children = os.listdir(directory)
    except OSError:
        return result

    for name in children:
        if name in known:
            continue
        path = os.path.join(directory, name)
        if ignored_name(name, patterns):
            result[path] = CvsStatus("ignored")
        else:
            result[path] = CvsStatus("unknown")
    return result


def immediate_child(base: str, path: str) -> Optional[str]:
    base = os.path.abspath(base)
    path = os.path.abspath(path)
    try:
        rel = os.path.relpath(path, base)
    except ValueError:
        return None
    if rel == os.curdir or rel.startswith(os.pardir + os.sep) or rel == os.pardir:
        return None
    return os.path.join(base, rel.split(os.sep, 1)[0])


def merge_status(mapping: Dict[str, CvsStatus], path: str, status: CvsStatus) -> None:
    current = mapping.get(path)
    if current is None or status.severity > current.severity:
        mapping[path] = status


def cvs_controlled_subdirectories(directory: str) -> List[str]:
    subdirs: List[str] = []
    for entry in read_entries(directory):
        if not entry.is_directory:
            continue
        path = os.path.join(directory, entry.name)
        if os.path.isdir(path) and has_cvs_admin(path):
            subdirs.append(path)
    return subdirs


def aggregate_directory_statuses(directory: str) -> Dict[str, CvsStatus]:
    """Aggregate recursive CVS statuses onto immediate children of directory."""
    base = os.path.abspath(directory)
    if blacklisted(base):
        return {}

    aggregate: Dict[str, CvsStatus] = {}

    def visit(controlled_dir: str) -> None:
        controlled_dir = os.path.abspath(controlled_dir)
        child = immediate_child(base, controlled_dir)
        if child is not None and controlled_dir != base:
            merge_status(aggregate, child, CvsStatus("clean"))

        for path, status in directory_immediate_statuses(controlled_dir).items():
            child_path = immediate_child(base, path)
            if child_path is not None:
                merge_status(aggregate, child_path, status)

        for subdir in cvs_controlled_subdirectories(controlled_dir):
            visit(subdir)

    if has_cvs_admin(base):
        visit(base)
    else:
        # A non-CVS directory can still contain CVS working trees as immediate
        # children; this lets a checked-out module show a repo emblem in its
        # parent file-manager window.
        try:
            children = os.listdir(base)
        except OSError:
            return {}
        for name in children:
            path = os.path.join(base, name)
            if os.path.isdir(path) and has_cvs_admin(path) and not blacklisted(path):
                visit(path)
                merge_status(aggregate, path, CvsStatus("clean"))

    return aggregate


def directory_status(directory: str) -> Dict[str, str]:
    """Return a mapping of immediate child path to emblem name."""
    directory = os.path.abspath(directory)
    statuses = aggregate_directory_statuses(directory)
    emblems: Dict[str, str] = {}
    for path, status in statuses.items():
        emblem = status_to_emblem(status, repo_root=is_cvs_root(path))
        if emblem:
            emblems[path] = emblem
    return emblems
