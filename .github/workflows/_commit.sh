#!/usr/bin/env bash
# Saves agent state back to the repo.
set -e
git config user.name "yt-agent"
git config user.email "yt-agent@users.noreply.github.com"
git add state
if git diff --cached --quiet; then echo "no state change"; exit 0; fi
git commit -m "agent state: $1" -q
for i in 1 2 3; do git pull --rebase -q && git push -q && exit 0; sleep 5; done
exit 1
