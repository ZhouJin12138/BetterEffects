#!/bin/bash
# what the loop does with each new source: format, clippy, and the tests named in .github/fb-tests (one `cargo test` argument list a line)
O=$1; t=$SECONDS; say() { echo "== $* ($((SECONDS-t)) s)"; }
cargo fmt --all --check > "$O/fmt.txt" 2>&1 && say "fmt ok" || { say "fmt BAD"; head -60 "$O/fmt.txt"; }
while read -r line; do [ -n "$line" ] || continue; n=$((n+1)); eval "cargo test $line" > "$O/test-$n.txt" 2>&1 && say "ok: $line" || say "BAD: $line"; grep -E "^test result|^error|panicked at|FAILED|^test .*FAILED|warning: unused" "$O/test-$n.txt" | head -40; grep -A14 -E "^error(\[|:)" "$O/test-$n.txt" | head -120; done < .github/fb-tests
p=$(cat .github/fb-clippy); cargo clippy $p --all-targets -- -D warnings > "$O/clippy.txt" 2>&1 && say "clippy ok: $p" || { say "clippy BAD: $p"; grep -A12 -E "^error" "$O/clippy.txt" | head -120; }
[ ! -s .github/fb-mac ] || { bash .github/fb-mac.sh "$O" > "$O/mac.txt" 2>&1 && say "made for the mac" || say "mac BAD"; tail -4 "$O/mac.txt"; }
