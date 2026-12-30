#!/bin/bash
# The test programs of the Windows job go through this. The first one is held up while the released programs are built (the job's turn is worth more than a second one's) and given to tmp/pi-win-out2.
if mkdir "$RUNNER_TEMP/once" 2>/dev/null; then
  ( unset CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_RUNNER; O="$RUNNER_TEMP/out2"; mkdir -p "$O/after"
    cd "$GITHUB_WORKSPACE"; git rev-parse HEAD > "$O/of"
    CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 CARGO_PROFILE_RELEASE_DEBUG=line-tables-only cargo build --locked --release -p bae -p bae-aex-runner 2>&1 | tail -30 > "$O/build.txt"
    cp target/release/bae.exe target/release/bae-aex-runner.exe "$O/after/"
    # (What needs the runner itself, in windows of its own.)
    cargo build --locked -p bae-aex-runner --bins --examples 2>&1 | tail -3 > "$O/windows-tests.txt"
    cargo test --locked --no-fail-fast -p bae-aex-runner --test stays --test idle --test suites $([ -e crates/bae-aex-runner/tests/asleep.rs ] && echo "--test asleep") $([ -e crates/bae-aex-runner/tests/crowd.rs ] && echo "--test crowd") $([ -e crates/bae-aex-runner/tests/give_up.rs ] && echo "--test give_up") $([ -e crates/bae-aex-runner/tests/family.rs ] && echo "--test family") $([ -e crates/bae-aex-runner/tests/hears.rs ] && echo "--test hears") 2>&1 | grep -vE 'Compiling|^$' | tail -150 >> "$O/windows-tests.txt"
    # (A plug-in of ours in BAE's window, with real clicks and keys.)
    if [ -e tools/windows/plugin_menus.py ]; then
      powershell -c "Set-DisplayResolution -Width 1920 -Height 1080 -Force" > /dev/null 2>&1; pip install pillow comtypes --quiet > /dev/null 2>&1
      mkdir -p "$O/walk"; gzip -dc crates/bae-interop-ae/tests/aep/eyes.aep.gz > "$RUNNER_TEMP/eyes.aep"
      PYTHONUTF8=1 timeout 900 python tools/windows/plugin_menus.py target/release/bae.exe "$O/walk" "$RUNNER_TEMP/eyes.aep" --plugin target/debug/examples/stays.dll > "$O/walk.txt" 2>&1; echo "walked: $?" >> "$O/walk.txt"
      rm -rf "$O/walk/home" "$O/walk/Plug-ins"
    fi
    if [ -e tools/windows/plugin_asks.py ]; then
      mkdir -p "$O/asks"
      PYTHONUTF8=1 timeout 900 python tools/windows/plugin_asks.py target/release/bae.exe "$O/asks" "$RUNNER_TEMP/eyes.aep" --plugin target/debug/examples/asks_first.dll > "$O/asks.txt" 2>&1; echo "walked: $?" >> "$O/asks.txt"
      rm -rf "$O/asks/home" "$O/asks/Plug-ins"
    fi
    if [ -e tools/windows/long_menus.py ]; then
      pip install pillow comtypes --quiet > /dev/null 2>&1; mkdir -p "$O/menus"
      PYTHONUTF8=1 timeout 600 python tools/windows/long_menus.py target/release/bae.exe "$O/menus" > "$O/menus.txt" 2>&1; echo "walked: $?" >> "$O/menus.txt"
      rm -rf "$O/menus/home"
    fi
    cd "$O" && git init -q -b out && git config user.name 'github-actions[bot]' && git config user.email '41898282+github-actions[bot]@users.noreply.github.com' && git add -A . && git commit -q -m "of $(cat of)" && git -c "http.https://github.com/.extraheader=AUTHORIZATION: basic $(printf 'x-access-token:%s' "$TOKEN" | base64 -w0)" push -q -f "https://github.com/$GITHUB_REPOSITORY" out:refs/heads/tmp/pi-win-out2 ) > "$RUNNER_TEMP/once/log" 2>&1
fi
exec "$@"
