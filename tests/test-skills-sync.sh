#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

TEST_GLOBAL_ROOT="$TMP_DIR/usr/lib/node_modules"
IMAGE_SKILLS_DIR="$TEST_GLOBAL_ROOT/openclaw/skills"
TEST_CONFIG_DIR="$TMP_DIR/config"
FAKE_BIN="$TMP_DIR/bin"
mkdir -p "$IMAGE_SKILLS_DIR/bundled-example" "$TEST_CONFIG_DIR/.openclaw/skills/user-example" "$FAKE_BIN"

cat > "$FAKE_BIN/npm" <<'EOF'
#!/usr/bin/env sh
if [ "$1" = "root" ] && [ "$2" = "-g" ]; then
  printf '%s\n' "$TEST_NPM_ROOT"
  exit 0
fi
echo "Unexpected npm arguments" >&2
exit 2
EOF
chmod +x "$FAKE_BIN/npm"

printf 'name: bundled-example\n' > "$IMAGE_SKILLS_DIR/bundled-example/SKILL.md"
printf 'name: user-example\n' > "$TEST_CONFIG_DIR/.openclaw/skills/user-example/SKILL.md"

# Extract the actual production block so the test exercises run.sh rather than
# a separately reimplemented copy of the logic.
awk '
  /^# Sync built-in OpenClaw skills from the image to persistent managed storage\./ { capture = 1 }
  /^# Optional persistence for user-installed node skills/ { if (capture) exit }
  capture { print }
' "$ROOT/openclaw_assistant/run.sh" > "$TMP_DIR/sync-block.sh"

if [ ! -s "$TMP_DIR/sync-block.sh" ]; then
  echo "FAIL: could not extract the skills-sync block from run.sh" >&2
  exit 1
fi

# Redirect only the hard-coded persistent path into this test's temporary area.
sed "s|/config/.openclaw/skills|${TEST_CONFIG_DIR}/.openclaw/skills|g" \
  "$TMP_DIR/sync-block.sh" > "$TMP_DIR/sync-block-test.sh"

run_sync() {
  TEST_NPM_ROOT="$TEST_GLOBAL_ROOT" PATH="$FAKE_BIN:$PATH" \
    bash "$TMP_DIR/sync-block-test.sh"
}

# Case 1: fresh image has a real bundled skills directory.
run_sync
if [ ! -d "$IMAGE_SKILLS_DIR" ] || [ -L "$IMAGE_SKILLS_DIR" ]; then
  echo "FAIL: package skills directory was removed or replaced with a symlink" >&2
  exit 1
fi
if [ ! -f "$TEST_CONFIG_DIR/.openclaw/skills/bundled-example/SKILL.md" ]; then
  echo "FAIL: bundled skill was not copied into persistent managed skills" >&2
  exit 1
fi
if [ ! -f "$TEST_CONFIG_DIR/.openclaw/skills/user-example/SKILL.md" ]; then
  echo "FAIL: existing user skill was not preserved" >&2
  exit 1
fi

# Case 2: a legacy container still has the old external symlink. The script
# must warn and leave it alone rather than deleting persistent user data.
rm -rf "$IMAGE_SKILLS_DIR"
ln -s "$TEST_CONFIG_DIR/.openclaw/skills" "$IMAGE_SKILLS_DIR"
run_sync
if [ ! -L "$IMAGE_SKILLS_DIR" ]; then
  echo "FAIL: legacy symlink was unexpectedly removed or replaced" >&2
  exit 1
fi
if [ ! -f "$TEST_CONFIG_DIR/.openclaw/skills/user-example/SKILL.md" ]; then
  echo "FAIL: legacy symlink handling damaged persistent user data" >&2
  exit 1
fi

echo "PASS: fresh package sync preserves package tree and copies persistent skills"
echo "PASS: existing user skill is preserved"
echo "PASS: legacy external symlink is detected and left untouched"
