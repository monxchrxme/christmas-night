#!/bin/sh
set -eu
project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$project_dir"
if command -v go >/dev/null 2>&1; then go_command=$(command -v go); else go_command="$project_dir/.toolchain/go/bin/go"; fi
if [ ! -x "$go_command" ]; then printf '%s\n' 'Go not found. Install from https://go.dev/dl/' >&2; exit 1; fi
export GOCACHE="$project_dir/.cache"
export GOMODCACHE="$project_dir/.modcache"
export GOPATH="$project_dir/.gopath"
mkdir -p build
"$go_command" build -trimpath -ldflags='-s -w' -o build/winter-night .
