#!/bin/sh
set -eu

DEST=${1:-/tmp/cvs-filemanager-icons-fixture}
REPO="$DEST/repo"
IMPORT="$DEST/import"
WC="$DEST/wc"

rm -rf "$DEST"
mkdir -p "$REPO" "$IMPORT/src"

if ! command -v cvs >/dev/null 2>&1; then
  echo "cvs is not installed" >&2
  exit 1
fi

cvs -d "$REPO" init

cat > "$IMPORT/README" <<'EOF'
initial readme
EOF
cat > "$IMPORT/src/main.c" <<'EOF'
int main(void) { return 0; }
EOF

(
  cd "$IMPORT"
  cvs -d "$REPO" import -m "initial import" sample vendor start >/dev/null
)

cvs -d "$REPO" checkout -d "$WC" sample >/dev/null

(
  cd "$WC"
  printf '\nlocal change\n' >> README
  printf 'new file\n' > added.txt
  cvs add added.txt >/dev/null
  printf 'unknown\n' > unknown.txt
  printf 'ignored\n' > ignored.log
  printf '*.log\n' > .cvsignore
  rm src/main.c
)

cat <<EOF
Created CVS fixture:
  repository: $REPO
  working copy: $WC

Try:
  python3 tools/inspect-status.py $WC
EOF
