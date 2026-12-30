#!/bin/bash
# What the loop does with a commit: $1 is where the results go; .github/vc-do says which parts (check test mac).
O=$1; DO=$(cat .github/vc-do); has() { case " $DO " in *" $1 "*) true;; *) false;; esac; }
short() { grep -vE '^ *(Compiling|Checking|Downloaded|Downloading|Blocking|Finished)|\.\.\. ok$|^$' "$1" | head -${2:-1500} > "$1.s"; mv "$1.s" "$1"; }
if has bench; then
  # The same long scripts with two commits' engines, built apart, run in turns.
  export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 CARGO_PROFILE_RELEASE_DEBUG=false CARGO_TARGET_DIR=$RUNNER_TEMP/bench
  cp .github/vc-bench.rs "$RUNNER_TEMP/vc_bench.rs"; read -r -a CS < .github/vc-bench; H=$(git rev-parse HEAD)
  for c in "${CS[@]}"; do git fetch -q --depth 1 origin $c; git checkout -q -f $c; cp "$RUNNER_TEMP/vc_bench.rs" crates/bae-script/tests/vc_bench.rs
    cargo test --release -p bae-script --test vc_bench --no-run 2>&1 | tee "$O/bench-$c.txt" | grep -E "^error" -A9 | head -30; x=$(sed -n 's/^ *Executable .*(\(.*\))$/\1/p' "$O/bench-$c.txt" | tail -1); cp "$x" "$RUNNER_TEMP/bench-$c"; rm crates/bae-script/tests/vc_bench.rs; done
  for i in 1 2 3; do for c in "${CS[@]}"; do "$RUNNER_TEMP/bench-$c" --nocapture 2>&1 | grep -E "BENCH|panicked|error" | sed "s/^/$i ${c:0:8} /"; done; done
  git checkout -q -f $H; unset CARGO_PROFILE_RELEASE_LTO CARGO_PROFILE_RELEASE_CODEGEN_UNITS CARGO_PROFILE_RELEASE_DEBUG CARGO_TARGET_DIR; exit 0
fi
apple_stubs() {
# (Two files of the shell need Apple's headers: they do nothing here.)
for f in apps/bae/src/shell/mac_panels.m apps/bae/src/file_association.m; do python3 - "$f" <<'P'
import re,sys
s=open(sys.argv[1]).read(); out=['#include <stdint.h>','#include <stddef.h>','#include <stdbool.h>']; seen=set()
for m in re.finditer(r'^(?!static|typedef|#|@|//|\s)([A-Za-z_][\w<>* ]*?[\s*]+)(bae_\w+)\s*\(([^)]*)\)\s*\{',s,re.M|re.S):
    if m[2] not in seen: seen.add(m[2]); out.append((f'void {m[2]}(void) {{}}' if m[1].strip()=='void' else f'long {m[2]}(void) {{ return 0; }}'))
open(sys.argv[1],'w').write('\n'.join(out)+'\n')
P
done
}
SMALL="-p bae-extendscript -p bae-script -p bae-platform -p bae-cep -p bae-model -p bae-motion -p bae-interop-ae -p xtask -p bae-render -p bae-aex -p bae-ui -p bae-ui-motion -p bae-host -p bae-anim -p bae-agent -p bae-prefs -p bae-gpu -p bae-package"
if has check; then
  (cd crates/bae-cep && node --test tests/node.test.cjs 2>&1 | grep -E "^not ok|^# (pass|fail)")
  cargo clippy --locked --no-deps --keep-going $SMALL --all-targets -- -D warnings > "$O/clippy.txt" 2>&1; echo "clippy $?"; short "$O/clippy.txt" 2500; grep -E '^(error|warning)' "$O/clippy.txt" | sort | uniq -c | sort -rn | head -50
fi
if ! command -v cargo-zigbuild > /dev/null; then pip install -q --break-system-packages ziglang cargo-zigbuild || pip install -q ziglang cargo-zigbuild; rustup target add aarch64-apple-darwin x86_64-pc-windows-gnu; fi
has check && apple_stubs
if has check; then for t in aarch64-apple-darwin x86_64-pc-windows-gnu; do
  cargo-zigbuild clippy --locked --no-deps --keep-going --target $t -p bae-platform -p bae-cep -p bae-aex-runner -p bae-shell -p bae-ui-motion --lib -- -D warnings > "$O/clippy-$t.txt" 2>&1; echo "clippy for $t $?"; short "$O/clippy-$t.txt"; grep -E '^(error|warning)' "$O/clippy-$t.txt" | sort | uniq -c | sort -rn | head -30
done; fi
git checkout -q -- apps/bae/src/shell/mac_panels.m apps/bae/src/file_association.m
has test && { bash .github/give.sh "$O" checks || true; }
if has test; then
  grep -hE '^error' "$O"/clippy.txt | grep -q "could not compile" && echo "tests anyway"
  for p in "bae-cep" "bae-package" "bae-ui --lib" "bae-script" "bae-motion --lib" "bae-interop-ae --lib"; do
    n=${p%% *}; timeout 1200 cargo test --locked --no-fail-fast -p $p > "$O/test-$n.txt" 2>&1; echo "== $p $?"; grep -E '^error|^test result: F' "$O/test-$n.txt" | head -20; python3 .github/why.py < "$O/test-$n.txt" | head -90; short "$O/test-$n.txt" 600; [ "$(df -m / | awk 'END{print $4}')" -gt 6000 ] || { echo "disk: $(df -h / | tail -1)"; find target/debug/deps -type f -perm -u+x -size +20M -delete; }
  done
fi
has mac || exit 0
bash .github/give.sh "$O" out
. .github/names.sh
D=$M/target/aarch64-apple-darwin/debug
apple_stubs
export CARGO_TARGET_DIR=$M/target
CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_STRIP=symbols CARGO_PROFILE_DEV_OPT_LEVEL=2 timeout 2400 cargo-zigbuild build --locked --keep-going --target aarch64-apple-darwin -p bae -p bae-aex-runner > "$O/mac-bae.txt" 2>&1; echo "BAE for the Mac: $?"; grep -E "^error" -A14 "$O/mac-bae.txt" | cut -c1-400 | head -60; short "$O/mac-bae.txt" 300
CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_TEST_STRIP=symbols timeout 1800 cargo-zigbuild test --locked --no-run --keep-going --target aarch64-apple-darwin -p bae-platform -p bae-aex-runner -p bae-aex -p bae-ui-motion -p bae-shell --lib > "$O/mac-tests.txt" 2>&1; echo "tests for the Mac: $?"
CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_TEST_STRIP=symbols timeout 900 cargo-zigbuild test --locked --no-run --target aarch64-apple-darwin -p bae-render --test effect_inputs >> "$O/mac-tests.txt" 2>&1; echo "and effect_inputs: $?"; grep -E "^error" -A14 "$O/mac-tests.txt" | cut -c1-400 | head -60
unset RUSTFLAGS CARGO_TARGET_DIR; mkdir -p "$RUNNER_TEMP/mac"; rm -rf "$RUNNER_TEMP/mac"/*; echo "$(cat "$O/of")" > "$RUNNER_TEMP/mac/of"
T=$(sed -n 's/^ *Executable .*(\(.*\))$/\1/p' "$O/mac-tests.txt"); for f in $D/bae $D/bae-aex-runner $T; do [ -e "$f" ] && gzip -1 < "$f" | split -b 90m - "$RUNNER_TEMP/mac/$(basename "$f").gz."; done; short "$O/mac-tests.txt" 300
ls -la "$RUNNER_TEMP/mac"; bash .github/give.sh "$RUNNER_TEMP/mac" mac-out; git checkout -q -- apps/bae/src/shell/mac_panels.m apps/bae/src/file_association.m; rm -rf $D/incremental; df -h / | tail -1
