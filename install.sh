#!/bin/sh
# Install or update cxs: downloads one file into ~/.local/bin (or $CXS_INSTALL_DIR).
set -eu

url="${CXS_URL:-https://github.com/n2duc/codex-account-switcher/releases/latest/download/cxs}"
dir="${CXS_INSTALL_DIR:-$HOME/.local/bin}"

fail() { echo "cxs install: $1" >&2; exit 1; }

[ "$(uname -s)" = Darwin ] || fail "only macOS is supported."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null ||
    fail "Python 3.9+ is required. Install it with: xcode-select --install"

mkdir -p "$dir"
tmp="$(mktemp "$dir/.cxs.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
curl -fsSL "$url" -o "$tmp" || fail "could not download $url"
head -n 1 "$tmp" | grep -q '^#!/usr/bin/env python3' || fail "unexpected content at $url"
chmod 755 "$tmp"
mv -f "$tmp" "$dir/cxs"

echo "Installed $("$dir/cxs" --version) to $dir/cxs"
command -v codex >/dev/null 2>&1 || [ -d /Applications/ChatGPT.app ] ||
    echo "Note: cxs needs the Codex CLI or the ChatGPT app, and neither was found."
case ":$PATH:" in
    *":$dir:"*) echo "Get started: cxs help" ;;
    *) echo "Add $dir to your PATH, then run: cxs help"
       echo "  zsh:  echo 'export PATH=\"$dir:\$PATH\"' >> ~/.zshrc"
       echo "  fish: fish_add_path $dir" ;;
esac
