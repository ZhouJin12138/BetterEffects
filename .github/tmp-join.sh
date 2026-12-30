set -x
sudo apt-get update -qq && sudo apt-get install -y -qq libasound2-dev libudev-dev libxkbcommon-dev libwayland-dev libgtk-3-dev libxdo-dev libfontconfig1-dev >/dev/null
cargo fmt --all -- --check && echo FMT FINE
P="-p bae-anim -p bae-interop-ae -p bae-script -p bae-motion -p bae-effects -p bae-host"
rustup component add clippy >/dev/null 2>&1
date; cargo clippy --keep-going $P --all-targets --locked > /tmp/clippy.txt 2>&1 && echo CLIPPY DONE; grep -vE '^ *(Compiling|Checking|Downloaded|Downloading)' /tmp/clippy.txt | tail -200
grep -qE '^error\[E' /tmp/clippy.txt && exit 1
t() { cargo test --no-fail-fast --locked "$@" > /tmp/t.txt 2>&1; echo "== $*: $?"; grep -vE '\.\.\. ok$|^$|^ *(Compiling|Downloaded|Downloading)' /tmp/t.txt | tail -150; }
date
t -p bae-anim
t -p bae-interop-ae --lib --test import --test edit_aep --test update_aep --test write_aep
t -p bae-motion
t -p bae-script
t -p bae-effects --test effect_names --test registries --test pseudo_names
t -p bae-host --lib -- aep
date
