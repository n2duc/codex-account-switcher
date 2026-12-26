"""Run: python3 -m unittest -v   (fake tokens in temp folders only)"""
import base64
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("cxs", str(HERE / "cxs"))
cxs = importlib.util.module_from_spec(importlib.util.spec_from_loader("cxs", loader))
loader.exec_module(cxs)
real_open_app = cxs.open_app

FAKE_CODEX = f"""#!{sys.executable}
import base64, json, os, sys
home = os.environ["CODEX_HOME"]
if sys.argv[1] == "login":
    if os.environ.get("FAKE_LOGIN_FAIL"): sys.exit(1)
    open(home + "/auth.json", "w").write(os.environ["FAKE_LOGIN"]); sys.exit(0)
rt = json.load(open(home + "/auth.json"))["tokens"]["refresh_token"]
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["id"] == 0: r = {{"result": {{}}}}
    elif m["id"] == 1: r = {{"result": {{"account": {{"planType": "plus", "workspaceName": None}}}}}}
    elif rt.startswith("dead"): r = {{"error": {{"message": "token expired"}}}}
    else: r = {{"result": {{"rateLimits": {{
        "primary": {{"usedPercent": 30, "windowDurationMins": 300, "resetsAt": 4102444800}},
        "secondary": {{"usedPercent": 100, "windowDurationMins": 10080, "resetsAt": None}}}}}}}}
    print(json.dumps({{"id": m["id"], **r}}), flush=True)
"""


def auth(user, account="acc", rt="rt1", refreshed="2026-01-01T00:00:00Z"):
    claims = {"email": f"{user}@example.com",
              "https://api.openai.com/auth": {"chatgpt_user_id": user}}
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return {"auth_mode": "chatgpt", "OPENAI_API_KEY": None, "last_refresh": refreshed,
            "tokens": {"id_token": f"h.{body}.s", "access_token": "at",
                       "refresh_token": rt, "account_id": account}}


class CxsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.live, self.store = root / "live", root / "store"
        self.live.mkdir()
        fake = root / "codex"
        fake.write_text(FAKE_CODEX)
        fake.chmod(0o755)
        self.app = mock.Mock(return_value=False)
        self.quit, self.open = mock.Mock(), mock.Mock()
        for p in (mock.patch.multiple(cxs, LIVE=self.live, STORE=self.store, app_running=self.app,
                                      cli_pids=lambda: [], quit_app=self.quit, open_app=self.open),
                  mock.patch.dict(os.environ, {"CXS_CODEX": str(fake)})):
            p.start()
            self.addCleanup(p.stop)

    def login(self, a):
        cxs.write_auth(self.live, a)

    def rt(self, home):
        return cxs.read_auth(home)["tokens"]["refresh_token"]

    def run_cxs(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cxs.main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def two_accounts(self):
        """bob is number 1, ann is number 2 and active."""
        for who in ("bob", "ann"):
            self.login(auth(who, rt=who + "1"))
            self.assertEqual(self.run_cxs("list")[0], 0)

    def home(self, who):
        return self.store / f"{who}@example.com"

    def add(self, a, *flags):
        with mock.patch.dict(os.environ, {"FAKE_LOGIN": json.dumps(a)}):
            return self.run_cxs("add", *flags)

    def test_switch_keeps_rotated_token(self):
        self.two_accounts()
        # The app rotates ann's token while it is active.
        self.login(auth("ann", rt="ann2", refreshed="2026-02-01T00:00:00Z"))
        self.assertEqual(self.run_cxs("use", "bob")[0], 0)
        self.assertEqual(self.rt(self.live), "bob1")
        self.assertEqual(self.rt(self.home("ann")), "ann2")
        self.assertEqual(self.run_cxs("use", "ann")[0], 0)
        self.assertEqual(self.rt(self.live), "ann2")

    def test_use_accepts_number_email_and_part(self):
        self.two_accounts()
        for ref, want in (("1", "bob1"), ("2", "ann1"), ("BOB@example.com", "bob1"), ("an", "ann1")):
            self.assertEqual(self.run_cxs("use", ref)[0], 0, ref)
            self.assertEqual(self.rt(self.live), want)

    def test_unclear_account_changes_nothing(self):
        self.two_accounts()
        code, out = self.run_cxs("use", "example.com")
        self.assertEqual(code, 1)
        self.assertIn("matches several", out)
        code, out = self.run_cxs("use", "zed")
        self.assertEqual(code, 1)
        self.assertIn("No account matches", out)
        self.assertEqual(self.rt(self.live), "ann1")

    def test_same_email_in_two_workspaces(self):
        self.two_accounts()
        self.assertEqual(self.add(auth("ann", account="other", rt="ann-other"))[0], 0)
        self.assertIn("matches several", self.run_cxs("use", "ann")[1])
        self.assertEqual(self.run_cxs("use", "3")[0], 0)
        self.assertEqual(self.rt(self.live), "ann-other")
        self.assertEqual(self.rt(self.home("ann")), "ann1")

    def test_accounts_saved_with_old_names_still_work(self):
        self.two_accounts()
        self.home("bob").rename(self.store / "main")
        self.assertIn("bob@example.com", self.run_cxs("list")[1])
        self.assertEqual(self.run_cxs("use", "bob")[0], 0)
        self.assertEqual(self.rt(self.live), "bob1")

    def test_unsaved_live_account_is_saved_before_switch(self):
        self.two_accounts()
        self.login(auth("new", rt="new1"))
        self.assertEqual(self.run_cxs("use", "bob")[0], 0)
        self.assertEqual(self.rt(self.home("new")), "new1")

    def test_unreadable_live_auth_is_backed_up(self):
        self.two_accounts()
        (self.live / "auth.json").write_text("not json")
        self.assertEqual(self.run_cxs("use", "bob")[0], 0)
        backups = list(self.store.glob(".backup-*.json"))
        self.assertEqual([b.read_text() for b in backups], ["not json"])

    def test_dead_account_does_not_replace_live(self):
        self.two_accounts()
        cxs.write_auth(self.home("bob"), auth("bob", rt="dead"))
        self.assertIn("Login expired. Run: cxs add", self.run_cxs("list")[1])
        code, out = self.run_cxs("use", "bob")
        self.assertEqual(code, 1)
        self.assertIn("Login expired", out)
        self.assertEqual(self.rt(self.live), "ann1")
        self.assertEqual(self.run_cxs("use", "bob", "-f")[0], 0)
        self.assertEqual(self.rt(self.live), "dead")

    def test_running_app_needs_confirmation_then_restarts(self):
        self.two_accounts()
        self.app.return_value = True
        with mock.patch("sys.stdin", io.StringIO("")):
            self.assertEqual(self.run_cxs("use", "bob")[0], 1)
        self.quit.assert_not_called()
        self.assertEqual(self.rt(self.live), "ann1")
        self.assertEqual(self.run_cxs("use", "bob", "-y")[0], 0)
        self.quit.assert_called_once()
        self.open.assert_called_once()
        self.assertEqual(self.rt(self.live), "bob1")

    def test_quit_failure_changes_nothing(self):
        self.two_accounts()
        self.app.return_value = True
        self.quit.side_effect = cxs.Error("x")
        self.assertEqual(self.run_cxs("use", "bob", "-y")[0], 1)
        self.assertEqual(self.rt(self.live), "ann1")

    def test_reopen_retries_until_macos_is_ready(self):
        busy = mock.Mock(returncode=1, stderr="error -600")
        out = io.StringIO()
        with mock.patch.object(cxs.time, "sleep"), contextlib.redirect_stdout(out):
            with mock.patch.object(cxs.subprocess, "run", side_effect=[busy, busy, mock.Mock(returncode=0)]) as run:
                real_open_app()
            self.assertEqual((run.call_count, out.getvalue()), (3, ""))
            with mock.patch.object(cxs.subprocess, "run", return_value=busy), \
                    mock.patch.object(cxs, "REOPEN_TIMEOUT", -1):
                real_open_app()
        self.assertIn("open it yourself", out.getvalue())

    def test_list(self):
        self.two_accounts()
        code, out = self.run_cxs("list", "--json")
        rows = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual([(r["number"], r["email"], r["active"]) for r in rows],
                         [(1, "bob@example.com", False), (2, "ann@example.com", True)])
        self.assertEqual([w["left"] for w in rows[0]["windows"]], [70, 0])
        self.assertNotIn("ann1", out)
        text = self.run_cxs()[1]
        self.assertEqual(text, self.run_cxs("ls")[1])
        self.assertIn("▶ 2. ann@example.com   IN USE   [plus]", text)
        self.assertIn("  1. bob@example.com  [plus]", text)
        self.assertEqual(text.count("IN USE"), 1)
        self.assertRegex(text, r"5h +█{7}░{3}  70% left  resets in ")
        self.assertRegex(text, r"Week +░{10}   0% left\n")

    def test_add_keeps_live_and_saves_current(self):
        self.login(auth("ann", rt="ann1"))
        code, out = self.add(auth("carl", rt="carl1"))
        self.assertEqual(code, 0)
        self.assertIn("Added carl@example.com. Switch to it: cxs use 2", out)
        self.assertEqual(self.rt(self.home("carl")), "carl1")
        self.assertEqual(self.rt(self.home("ann")), "ann1")
        self.assertEqual(self.rt(self.live), "ann1")
        self.assertEqual(list(self.store.glob(".login-*")), [])

    def test_add_again_updates_login(self):
        self.two_accounts()
        self.assertIn("Updated the login of bob@example.com", self.add(auth("bob", rt="bob2"))[1])
        self.assertEqual(self.rt(self.home("bob")), "bob2")
        self.assertEqual(len(cxs.profiles()), 2)

    def test_failed_login_saves_nothing(self):
        with mock.patch.dict(os.environ, {"FAKE_LOGIN_FAIL": "1"}):
            self.assertEqual(self.run_cxs("add")[0], 1)
        self.assertEqual(cxs.profiles(), {})
        self.assertEqual(list(self.store.glob(".login-*")), [])

    def test_files_are_private(self):
        self.two_accounts()
        self.run_cxs("use", "bob")
        for f in (self.live / "auth.json", self.home("ann") / "auth.json"):
            self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.store.stat().st_mode), 0o700)

    def test_rm(self):
        self.two_accounts()
        self.assertEqual(self.run_cxs("rm", "..", "-y")[0], 1)
        self.assertIn("in use", self.run_cxs("rm", "ann", "-y")[1])
        self.assertEqual(self.run_cxs("rm", "bob", "-y")[0], 0)
        self.assertEqual(list(cxs.profiles()), ["ann@example.com"])

    def test_help_covers_every_command(self):
        code, text = self.run_cxs("help")
        self.assertEqual(code, 0)
        for name in ("list", "add", "use", "rm", "help"):
            self.assertRegex(text, rf"(?m)^  {name}\b")
            code, detail = self.run_cxs("help", name)
            self.assertEqual(code, 0)
            self.assertIn("examples:", detail)

    def test_wrong_usage_points_to_help(self):
        for argv, hint in ((["nope"], "'cxs help'"), (["use"], "'cxs help use'")):
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as e:
                cxs.main(argv)
            self.assertEqual(e.exception.code, 2)
            self.assertIn(hint, err.getvalue())

    def test_keyring_store_is_refused(self):
        self.two_accounts()
        (self.live / "config.toml").write_text('cli_auth_credentials_store = "keyring"\n')
        self.assertEqual(self.run_cxs("use", "bob")[0], 1)
        self.assertEqual(self.rt(self.live), "ann1")


if __name__ == "__main__":
    unittest.main()
