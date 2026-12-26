#!/usr/bin/env bash
# Fetch the optional Marketing Skills add-on (MIT, Corey Haines) into the library folder.
# It is third-party and not committed to this repo. See THIRD_PARTY.md.
# Text is copied unchanged; the left-out skills and the evals/scripts/assets folders are dropped.
set -euo pipefail
cd "$(dirname "$0")/.."

SRC="https://github.com/coreyhaines31/marketingskills"
COMMIT="913b9028f33948979784d5fe012f604d42eb9b7c"
DEST="source/bundle/server/library/marketingskills"
LEAVE_OUT="aso cold-email directory-submissions free-tools marketing-council onboarding paywalls prospecting revops reverse-engineer-marketing sales-enablement signup"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

echo "Cloning $SRC @ $COMMIT ..."
git clone --quiet "$SRC" "$tmp/src"
git -C "$tmp/src" checkout --quiet "$COMMIT"

# Find the directory that holds the skills (each skill has a SKILL.md).
skills_root="$(dirname "$(find "$tmp/src" -type d -name '.git' -prune -o -name SKILL.md -print | head -1 | xargs dirname)")"
[ -d "$skills_root" ] || { echo "could not find skills in the source"; exit 1; }

rm -rf "$DEST"
mkdir -p "$DEST/skills"
[ -f "$tmp/src/LICENSE" ] && cp "$tmp/src/LICENSE" "$DEST/LICENSE"

count=0
for d in "$skills_root"/*/; do
  name="$(basename "$d")"
  [ -f "$d/SKILL.md" ] || continue
  case " $LEAVE_OUT " in *" $name "*) continue;; esac
  mkdir -p "$DEST/skills/$name"
  cp "$d/SKILL.md" "$DEST/skills/$name/SKILL.md"
  if [ -d "$d/references" ]; then
    mkdir -p "$DEST/skills/$name/references"
    find "$d/references" -type f -name '*.md' -exec cp {} "$DEST/skills/$name/references/" \;
  fi
  count=$((count + 1))
done

cat > "$DEST/NOTICE.md" <<EOF
# Marketing Skills

The files under \`skills/\` are from Marketing Skills by Corey Haines.

- Source: $SRC
- Commit: $COMMIT
- Licence: MIT. The full text is in \`LICENSE\` in this folder.

The text of every file is as upstream wrote it. Fetched by scripts/fetch-skills.sh.
Left out: whole skills ($LEAVE_OUT) and the evals, scripts and assets folders inside each skill.
EOF

echo "Fetched $count skills into $DEST"
