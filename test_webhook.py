"""Thử xác thực webhook. Chạy: python3 -m unittest test_webhook"""
import hashlib, hmac, http.client, importlib.util, io, json, os, re, tempfile, threading, types, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp()


def load(name, replaces):
    src = open(os.path.join(HERE, name), encoding="utf-8").read()
    for a, b in replaces:
        assert a in src, a
        src = src.replace(a, b)
    mod = types.ModuleType(name)
    mod.__file__ = os.path.join(HERE, name)
    exec(compile(src, name, "exec"), mod.__dict__)
    return mod


CONF = os.path.join(TMP, "deploy.json")
d = load("womme-daemon.py", [("/var/log/womme", os.path.join(TMP, "log")), ("/etc/wo/mme-deploy.json", CONF)])
m = load("mme.py", [("/etc/wo/mme-deploy.json", CONF)])
BODY = json.dumps({"ref": "refs/heads/main", "repository": {"ssh_url": "git@github.com:a/b.git"}}).encode()


def sign(secret, body=BODY):
    return {"X-Hub-Signature-256": "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()}


class Daemon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = d.ThreadedHTTPServer((d.WEBHOOK_HOST, 0), d.WebhookHandler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        d.WebhookHandler.log_message = lambda *a: None

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def post(self, conf, headers=None, body=BODY, path="/mme-webhook"):
        with open(CONF, "w") as f:
            json.dump(conf, f)
        ran = []
        with mock.patch.object(d, "process_deploy", lambda dom, c, by: ran.append(dom)), \
             mock.patch.object(d, "print", lambda *a: None, create=True):
            c = http.client.HTTPConnection(*self.srv.server_address, timeout=5)
            c.request("POST", path, body, headers or {})
            r = c.getresponse()
            r.read()
            c.close()
            for t in threading.enumerate():
                if t is not threading.current_thread() and "process_request_thread" in repr(getattr(t, "_target", "")):
                    t.join(2)
            threading.Event().wait(0.05)
        return r.status, sorted(ran)

    def one(self, secret="s1"):
        c = {"repo": "git@github.com:a/b.git", "branch": "main"}
        if secret:
            c["secret"] = secret
        return c

    def test_github(self):
        conf = {"x.vn": [self.one()]}
        self.assertEqual(self.post(conf, sign("s1")), (200, ["x.vn"]))
        self.assertEqual(self.post(conf, sign("khac")), (401, []))
        self.assertEqual(self.post(conf, sign("s1", BODY + b" ")), (401, []))
        self.assertEqual(self.post(conf, {"X-Hub-Signature-256": "sha256=\u00e9"}), (401, []))

    def test_missing(self):
        conf = {"x.vn": [self.one()]}
        self.assertEqual(self.post(conf), (401, []))
        self.assertEqual(self.post(conf, path="/hooks/x.vn"), (401, []))
        self.assertEqual(self.post(conf, {"X-Hub-Signature-256": ""}), (401, []))
        self.assertEqual(self.post(conf, {"X-Hub-Signature": "sha1=abc"}), (401, []))
        self.assertEqual(self.post(conf, {"X-Forwarded-For": "127.0.0.1"}), (401, []))

    def test_gitlab(self):
        body = json.dumps({"ref": "refs/heads/main", "repository": {"git_ssh_url": "git@gitlab.com:a/b.git"}}).encode()
        conf = {"x.vn": [dict(self.one(), repo="git@gitlab.com:a/b.git")]}
        self.assertEqual(self.post(conf, {"X-Gitlab-Token": "s1"}, body), (200, ["x.vn"]))
        self.assertEqual(self.post(conf, {"X-Gitlab-Token": "s2"}, body), (401, []))
        # chữ ký GitHub sai không được bù bằng token
        self.assertEqual(self.post(conf, dict(sign("sai", body), **{"X-Gitlab-Token": "s2"}), body), (401, []))

    def test_no_secret_still_works(self):
        self.assertEqual(self.post({"x.vn": [self.one(None)]}), (200, ["x.vn"]))

    def test_mixed_targets(self):
        conf = {"a.vn": [self.one("s1")], "b.vn": [self.one("s2")], "c.vn": [self.one("s1")]}
        self.assertEqual(self.post(conf, sign("s1")), (200, ["a.vn", "c.vn"]))

    def test_ping_and_branch(self):
        conf = {"x.vn": [self.one()]}
        ping = {"X-GitHub-Event": "ping"}
        self.assertEqual(self.post(conf, dict(sign("s1"), **ping)), (200, []))
        self.assertEqual(self.post(conf, ping), (401, []))
        dev = BODY.replace(b"heads/main", b"heads/dev")
        self.assertEqual(self.post(conf, sign("s1", dev), dev), (200, []))

    def test_bad_input(self):
        conf = {"x.vn": [self.one()]}
        for body in (b"[]", b'{"repository":"x"}', b"\xff", b""):
            self.assertEqual(self.post(conf, body=body), (200, []))
        for length, status in (("-1", 400), ("abc", 400), ("99999999999", 413)):
            c = http.client.HTTPConnection(*self.srv.server_address, timeout=5)
            c.putrequest("POST", "/mme-webhook")
            c.putheader("Content-Length", length)
            c.endheaders()
            self.assertEqual(c.getresponse().status, status)
            c.close()

    def test_local_only_and_log_hides_secret(self):
        self.assertEqual(d.WEBHOOK_HOST, "127.0.0.1")
        self.post({"log.vn": [self.one("bi-mat-xyz")]}, sign("khac"))
        with open(os.path.join(TMP, "log", "log.vn.log"), encoding="utf-8") as f:
            log = f.read()
        self.assertIn("Từ chối Webhook", log)
        self.assertNotIn("bi-mat-xyz", log)


class Cli(unittest.TestCase):
    def secret(self, domain, new=False):
        out = io.StringIO()
        with redirect_stdout(out):
            m.cmd_deploy_secret(types.SimpleNamespace(domain=domain, new=new))
        return re.search(r"Secret: \S*?([0-9a-f]{64})", out.getvalue())[1]

    def test_secret_shared_by_repo(self):
        m.save_config({"a.vn": [{"repo": "git@github.com:a/b.git"}], "b.vn": [{"repo": "https://github.com/A/b"}],
                       "c.vn": [{"repo": "git@github.com:a/khac.git"}]})
        s = self.secret("a.vn")
        cfg = m.load_config()
        self.assertEqual([cfg["a.vn"][0]["secret"], cfg["b.vn"][0]["secret"]], [s, s])
        self.assertNotIn("secret", cfg["c.vn"][0])
        self.assertEqual(self.secret("b.vn"), s)
        self.assertNotEqual(self.secret("b.vn", True), s)
        self.assertEqual(os.stat(CONF).st_mode & 0o777, 0o600)

    def test_secret_for_new_entry(self):
        repo = "git@github.com:a/b.git"
        self.assertRegex(m.webhook_secret_for({}, repo), r"^[0-9a-f]{64}$")
        self.assertEqual(m.webhook_secret_for({"a.vn": [{"repo": repo, "secret": "s"}]}, repo), "s")
        self.assertIsNone(m.webhook_secret_for({"a.vn": [{"repo": repo}]}, repo))

    def run_with_input(self, func, args, answers):
        it = iter(answers)
        out = io.StringIO()
        with mock.patch.object(m, "input", lambda *a: next(it, ""), create=True), redirect_stdout(out), \
             mock.patch.object(m, "ensure_ssh_key"), mock.patch.object(m, "setup_nginx_webhook"), \
             mock.patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(returncode=1, stdout="", stderr="")):
            func(args)
        return out.getvalue()

    def test_edit_keeps_secret(self):
        m.save_config({"a.vn": [{"repo": "git@github.com:a/b.git", "branch": "main", "path": "wp-content/themes/b", "build": "",
                                 "shared_files": [], "shared_dirs": [], "health_check": "", "keep_releases": 5, "secret": "giu-lai"}]})
        out = self.run_with_input(m.cmd_deploy_edit, types.SimpleNamespace(domain="a.vn"), [])
        self.assertEqual(m.load_config()["a.vn"][0]["secret"], "giu-lai")
        self.assertIn("giu-lai", out)

    def test_add_creates_secret(self):
        m.save_config({})
        out = self.run_with_input(m.cmd_deploy_add, types.SimpleNamespace(
            domain="n.vn", repo="https://github.com/a/moi", branch="main", path="wp-content/themes/moi", build=""), [])
        s = m.load_config()["n.vn"][0]["secret"]
        self.assertRegex(s, r"^[0-9a-f]{64}$")
        self.assertIn(s, out)


if __name__ == "__main__":
    unittest.main()
