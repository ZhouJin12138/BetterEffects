#!/bin/bash
# both versions play the same projects in a real window, in turns, three times each
R=$1; H=$2; mkdir -p "$H"; sysctl -n machdep.cpu.brand_string hw.ncpu hw.memsize; sw_vers | tail -2; ls -la "$R"/*
for v in before after; do mkdir -p "$H/$v/user/Documents"; done
# (The first start reads and compiles; it counts for neither.)
for v in before after; do for p in heavy many; do cp play/$p.bae "$H/$v/$p.bae"; HOME="$H/$v/user" BAE_HOME="$H/$v" BAE_CLIPBOARD=org.bae.piplay BAE_PLAY_REPORT=4 BAE_PLAY_COMP=play perl -e 'alarm 90; exec @ARGV' "$R/$v/bae" "$H/$v/$p.bae" > /dev/null 2> "$H/$v/first-$p.log"; echo "first $v $p: $?"; done; done
screencapture -x "$H/screen.png"
for i in 1 2 3; do for v in $([ $((i%2)) = 1 ] && echo before after || echo after before); do for p in heavy many; do
  echo "== $p $v $i"; HOME="$H/$v/user" BAE_HOME="$H/$v" BAE_CLIPBOARD=org.bae.piplay BAE_PLAY_REPORT=${SECS:-15} BAE_PLAY_COMP=play perl -e 'alarm 120; exec @ARGV' /usr/bin/time -l "$R/$v/bae" "$H/$v/$p.bae" 2> "$H/$v/play-$p-$i.log" | grep -v '^$' | head -3; grep -E "real|maximum resident" "$H/$v/play-$p-$i.log"
done; done; done
