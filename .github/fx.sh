# fx-lens.sh <out>: Camera Lens Blur's checks
O=$1; : > $O/sum.txt
run() { local n=$1; shift; local t=$SECONDS; "$@" > $O/$n.full 2>&1 < /dev/null; local r=$?; grep -vE "^ *(Compiling|Checking|Downloaded|Downloading)|\.\.\. ok$|^$" $O/$n.full | tail -c 45000 > $O/$n.txt; rm $O/$n.full; echo "$r $((SECONDS-t))s $n" >> $O/sum.txt; return $r; }
give() { (cd $O && rm -rf .git && git init -q -b out && git config user.name 'github-actions[bot]' && git config user.email '41898282+github-actions[bot]@users.noreply.github.com' && git add -A . && git commit -q -m "so far" && git -c "http.https://github.com/.extraheader=AUTHORIZATION: basic $(printf 'x-access-token:%s' "$TOKEN" | base64 -w0)" push -q -f "https://github.com/$GITHUB_REPOSITORY" out:refs/heads/tmp/fxk-out; rm -rf .git); }
run clippy cargo clippy --keep-going --locked --no-deps -p bae-effects --all-targets -- -D warnings
give
bash .github/macbuild.sh $O > $O/macbuild.txt 2>&1
give
for t in blur_sharpen huge_controls endless_values whole_layers reduced_resolution frame_parts; do run t-$t cargo test --locked -p bae-effects --test $t --features bae-gpu/vulkan --no-fail-fast; give; done
run t-lib cargo test --locked -p bae-effects --lib --features bae-gpu/vulkan --no-fail-fast
cat $O/sum.txt
