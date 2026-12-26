# cxs

Switch between your Codex accounts from the terminal, and see how much of each account's 5h and weekly quota is left. Works with the ChatGPT app and the Codex CLI on macOS.

```
▶ 1. ann@example.com   IN USE   [plus]
     5h   ██████░░░░  64% left  resets in 4h08m
     Week █████████░  94% left  resets in 6d23h
  2. bob@example.com  [team · Acme]
     5h   ██████████ 100% left  resets in 4h59m
     Week ██████████ 100% left  resets in 6d23h
```

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/n2duc/codex-account-switcher/main/install.sh | sh
```

This puts one file, `cxs`, in `~/.local/bin`. You need macOS, Python 3.9+, and the ChatGPT app or the Codex CLI.

Prefer to read the code first? Clone the repository and link the script:

```bash
git clone https://github.com/n2duc/codex-account-switcher.git
ln -s "$PWD/codex-account-switcher/cxs" ~/.local/bin/cxs
```

## Quick start

```bash
cxs add       # log in to another account; the current one is saved automatically
cxs list      # compare quotas
cxs use 2     # switch
```

## Usage

| Command | What it does |
|---|---|
| `cxs list` (or just `cxs`) | Show every account with its 5h / weekly quota (`--json` for scripts) |
| `cxs add` | Log in to another account; the current one is saved automatically and stays active |
| `cxs use 2` / `cxs use ann@example.com` / `cxs use ann` | Switch by list number, email, or part of an email (`-y` skips confirmation, `-f` skips the account check) |
| `cxs rm 2` | Delete a saved account |
| `cxs version` | Show the version and check for a newer one (`cxs --version` works offline) |
| `cxs update` | Update cxs to the latest release |
| `cxs help` / `cxs help use` | Show help, or details and examples for one command |

Switching quits and reopens the ChatGPT app, so running tasks will stop. Restart any open Codex CLI/IDE sessions yourself.

## Notes

- Do not use Log out in the app to switch accounts: the saved token may be revoked. If an account's login has expired, run `cxs add` again.
- `~/.codex-accounts` contains login tokens (files are 0600). Do not commit, sync or share it.
- Chat history, config and skills in `~/.codex` are shared by all accounts.
- Quotas come from `codex app-server` (`account/rateLimits/read`), which is still marked experimental and may change between Codex versions.

## Update

When a new release is out, `cxs list` shows it at the bottom:

```
Update 0.3.0 available (you have 0.2.0), run: cxs update
```

```bash
cxs update
```

The new version is downloaded and tested before it replaces the old one, so a failed download changes nothing. If you run cxs from a git clone, use `git pull` instead.

cxs asks GitHub at most once a day. Set `CXS_NO_UPDATE_CHECK=1` to turn that off.

## Uninstall

```bash
rm ~/.local/bin/cxs
rm -r ~/.codex-accounts   # deletes the saved logins; Codex stays logged in
```

## Development

```bash
python3 -m unittest -v
```

The tests use fake tokens in temporary folders and never touch your real login.

### Releasing

Users only get new versions from releases, not from commits on `main`.

1. Set the new version in `cxs`, for example `VERSION = "0.3.0"`, and commit.
2. Push the commit with a matching tag:

   ```bash
   git tag v0.3.0 && git push origin main v0.3.0
   ```

3. GitHub Actions checks that the tag matches `VERSION`, runs the tests, and creates the release with the `cxs` file attached. If a step fails, no release is created.

Check the result with `gh run list` and `gh release view v0.3.0`. If the tag did not start a run, push it again:

```bash
git push origin :refs/tags/v0.3.0 && git push origin v0.3.0
```

## Disclaimer

This is an unofficial project, not affiliated with OpenAI. Use it only with accounts you are allowed to use. OpenAI's terms prohibit bypassing rate limits, and using several accounts to get more quota may break them. You are responsible for how you use it.

MIT licensed, see [LICENSE](LICENSE).
