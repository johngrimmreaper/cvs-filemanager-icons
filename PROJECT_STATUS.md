# cvs-filemanager-icons project status

## Implemented

- Pure Python CVS status core that does not import GI.
- Local-first CVS metadata parsing from `CVS/Entries`.
- Local ignore handling from CVS defaults, `CVSIGNORE`, and `.cvsignore`.
- CVS state mapping for clean, modified, added, removed, missing, conflicted,
  unknown, ignored, and error states.
- Recursive directory aggregation so a directory receives the strongest status
  from its descendants.
- Shared Nautilus/Nemo/Caja extension entrypoint using a helper worker process.
- Split Debian packaging:
  - `cvs-filemanager-icons-common`
  - `nemo-cvs-filemanager-icons`
  - `caja-cvs-filemanager-icons`
  - `nautilus-cvs-filemanager-icons`
- Local fixture helper for systems with the `cvs` package installed.

## Validation performed in the generation container

The pure Python test suite passed:

```text
python3 -m unittest discover -s tests -v

Ran 10 tests in 0.008s
OK
```

Python bytecode compilation passed:

```text
python3 -m py_compile extensions/cvs-filemanager-icons.py src/cvs_filemanager_icons_core.py
```

Debian build dependencies were checked, but package build was not performed in
this container because `debhelper-compat (= 13)` is not installed here:

```text
dpkg-checkbuilddeps: error: unmet build dependencies: debhelper-compat (= 13)
```

## Not validated in the generation container

- Live CVS fixture test, because the `cvs` command is not installed in this
  container.
- Real Nemo/Caja/Nautilus GUI integration, because no desktop session is
  available in this container.
- Full Debian package build, because the container lacks `debhelper-compat (=
  13)`.

## Suggested next commands on Codex VM

```bash
cd ~/Projects/deb-packages/source/cvs-filemanager-icons

python3 -m unittest discover -s tests -v
python3 -m py_compile extensions/cvs-filemanager-icons.py src/cvs_filemanager_icons_core.py

# Optional live local CVS fixture, if cvs is installed:
tools/create-local-cvs-fixture.sh /tmp/cvs-filemanager-icons-fixture
python3 tools/inspect-status.py /tmp/cvs-filemanager-icons-fixture/wc
```

## Design note

CVS can determine some statuses only by talking to the repository. This project
intentionally avoids remote queries from inside the file manager. It reports
local working-tree state from CVS metadata and filesystem state only.
