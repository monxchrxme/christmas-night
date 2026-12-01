#!/bin/sh
set -eu
project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$project_dir"
if command -v cargo >/dev/null 2>&1; then
    exec cargo "$@"
fi
if [ -x "$project_dir/.toolchain/cargo/bin/cargo" ]; then
    export RUSTUP_HOME="$project_dir/.toolchain/rustup"
    export CARGO_HOME="$project_dir/.toolchain/cargo"
    export PATH="$project_dir/.toolchain/cargo/bin:$PATH"
    exec "$project_dir/.toolchain/cargo/bin/cargo" "$@"
fi
printf '%s\n' 'Не найден Cargo. Установите Rust: https://rustup.rs/' >&2
exit 1
