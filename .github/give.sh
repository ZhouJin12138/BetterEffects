#!/bin/bash
# give.sh <folder> <name>: the folder as the branch tmp/vc-<name>
cd "$1" && rm -rf .git && git init -q -b out && git config user.name 'github-actions[bot]' && git config user.email '41898282+github-actions[bot]@users.noreply.github.com' && git add -A . && git commit -q -m "of $(cat of)" && git -c "http.https://github.com/.extraheader=AUTHORIZATION: basic $(printf 'x-access-token:%s' "$TOKEN" | base64 -w0)" push -q -f "https://github.com/$GITHUB_REPOSITORY" "out:refs/heads/tmp/vc-$2"; rm -rf .git
