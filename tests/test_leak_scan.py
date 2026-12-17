"""Run with: python3 -m unittest discover tests

Key-shaped fixtures are joined at run time so this file never matches a scanner.
"""
import json
import os
import random
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "skills", "publish", "scripts", "leak_scan.py")
KEY = "sk_" + "live_" + "9aQ2canaryZx81LmPq07"


class LeakScan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = os.path.join(tmp.name, "work")
        self.home = os.path.join(tmp.name, "fakehome", "zorblat")
        self.repo = os.path.join(self.parent, "demo")
        os.makedirs(self.repo)
        os.makedirs(self.home)
        self.env = dict(os.environ, HOME=self.home, USERPROFILE=self.home, LOGNAME="zorblat", USER="zorblat",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture Person")
        self.git("config", "user.email", "1+fixture@users.noreply.github.com")

    def git(self, *a, cwd=None, **env):
        subprocess.run(["git", *a], cwd=cwd or self.repo, check=True, env=dict(self.env, **env), capture_output=True)

    def write(self, path, body):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(body if isinstance(body, bytes) else body.encode())

    def commit(self, msg="change", **env):
        self.git("add", "-A", "-f")
        self.git("commit", "-q", "--allow-empty", "-m", msg, **env)

    def run_scan(self, *a, repo=None, allow=("Fixture Person",)):
        args = [x for v in allow for x in ("--allow", v)]
        return subprocess.run([sys.executable, SCRIPT, repo or self.repo, *args, *a], env=self.env, capture_output=True, text=True, encoding="utf-8")

    def scan(self, *a, **kw):
        r = self.run_scan("--json", *a, **kw)
        self.assertIn(r.returncode, (0, 1), r.stderr)
        return json.loads(r.stdout), r

    def find(self, d, **want):
        return [h for h in d["hits"] if all(h.get(k) == v for k, v in want.items())]

    def test_clean_repo_exits_zero(self):
        self.write("a.txt", "hello\n")
        self.commit()
        d, r = self.scan()
        self.assertEqual(d["hits"], [])
        self.assertEqual(r.returncode, 0)

    def test_secret_only_in_history_is_found_and_masked(self):
        self.write("config.js", 'const k = "%s";\n' % KEY)
        self.commit()
        self.write("config.js", "const k = process.env.K;\n")
        self.commit()
        d, r = self.scan()
        (h,) = self.find(d, kind="provider key")
        self.assertEqual((h["where"], h["still_in_tree"]), ("history", False))
        self.assertTrue(h["commit"])
        self.assertIn("config.js:1", h["location"])
        self.assertNotIn("canary", r.stdout + self.run_scan().stdout)
        self.assertEqual(r.returncode, 1)

    def test_secret_in_tree_marks_history_hit_as_still_there(self):
        self.write("c.js", 'k = "%s"\n' % KEY)
        self.commit()
        d, _ = self.scan()
        self.assertTrue(self.find(d, where="history", kind="provider key")[0]["still_in_tree"])

    def test_secret_added_in_a_merge_commit_is_found(self):
        self.write("a", "1\n")
        self.commit()
        self.git("checkout", "-q", "-b", "side")
        self.write("b", "1\n")
        self.commit()
        self.git("checkout", "-q", "-")
        self.write("c", "1\n")
        self.commit()
        self.git("merge", "-q", "--no-commit", "--no-ff", "side")
        self.write("evil.txt", KEY + "\n")
        self.commit("merge")
        self.git("rm", "-q", "evil.txt")
        self.git("commit", "-q", "-m", "rm")
        d, _ = self.scan()
        self.assertTrue(self.find(d, where="history", kind="provider key"))

    def test_untracked_is_scanned_and_ignored_is_not(self):
        self.write(".gitignore", "skip.txt\n")
        self.commit()
        self.write("new.txt", KEY)
        self.write("skip.txt", KEY)
        d, _ = self.scan()
        self.assertEqual([h["location"] for h in self.find(d, kind="provider key")], ["new.txt:1"])

    def test_staged_content_hidden_by_a_later_edit(self):
        self.write("a.txt", "x\n")
        self.commit()
        self.write("a.txt", KEY + "\n")
        self.git("add", "a.txt")
        self.write("a.txt", "clean\n")
        d, _ = self.scan()
        self.assertIn("(in the index)", self.find(d, kind="provider key")[0]["location"])

    def test_env_file_is_flagged_but_never_opened(self):
        self.write(".env", "PLAIN=hunter2hunter2\n")
        self.write(".env.example", "PLAIN=\n")
        self.commit()
        d, r = self.scan("--term", "hunter2hunter2")
        self.assertEqual({h["location"] for h in self.find(d, kind="env file")}, {".env"})
        self.assertFalse(self.find(d, kind="extra leak term"))

    def test_extra_terms_are_literal_case_insensitive_and_masked_everywhere(self):
        self.write("docs/acme.co plan.md", "ACME.CO rocks\nacmeXco is fine\n")
        self.commit("work for Acme.Co")
        d, r = self.scan("--term", "acme.co")
        self.assertEqual({h["where"] for h in self.find(d, kind="extra leak term")}, {"tree", "history", "metadata"})
        self.assertEqual(len([h for h in self.find(d, kind="extra leak term", where="tree") if h["location"].endswith(":1")]), 1)
        self.assertFalse([h for h in d["hits"] if h["location"].endswith(":2")])
        self.assertNotIn("acme.co", (r.stdout + self.run_scan("--term", "acme.co").stdout).lower())

    def test_identity_in_content_and_metadata(self):
        self.write("a.md", "mail jane@corp-mail.test or see %s/x\n" % self.home)
        self.commit(GIT_COMMITTER_EMAIL="jane@corp-mail.test")
        d, r = self.scan()
        self.assertTrue(self.find(d, kind="email", where="tree"))
        self.assertTrue(self.find(d, kind="email", where="metadata"))
        self.assertTrue(self.find(d, kind="home directory", where="tree"))
        self.assertNotIn("jane@", r.stdout)
        self.assertNotIn("zorblat", r.stdout)

    def test_username_is_word_bounded(self):
        self.write("a.md", "zorblatting is fine\n")
        self.commit()
        d, _ = self.scan()
        self.assertFalse(self.find(d, kind="username"))

    def test_home_path_placeholders_are_ignored(self):
        self.write("a.md", "/Users/<you>/x /home/username/x /Users/you/x\n" + "/Us" "ers/realperson/x\n" + "/Us" "ers/mehmet/x\n")
        self.commit()
        d, _ = self.scan()
        self.assertEqual({h["location"] for h in self.find(d, kind="home path", where="tree")}, {"a.md:2", "a.md:3"})

    def test_allowed_value_covers_the_username_inside_it(self):
        self.write("a.md", "https://github.com/zorblat-public/x\nzorblat alone\n")
        self.commit()
        d, _ = self.scan("--allow", "zorblat-public")
        self.assertEqual([h["location"] for h in self.find(d, kind="username", where="tree")], ["a.md:2"])

    def test_overlapping_terms_report_once(self):
        self.write("a.md", "Acme Corp\n")
        self.commit()
        d, _ = self.scan("--term", "acme", "--term", "acme corp")
        self.assertEqual(len(self.find(d, where="tree")), 1)

    def test_huge_minified_lines_stay_fast(self):
        self.write("a.js", "a-" * 400000 + "\n" + "a." * 400000 + "\n" + "x" * 1000000)
        self.commit()
        start = time.time()
        self.scan()
        self.assertLess(time.time() - start, 30)

    def test_annotated_tag_and_branch_names(self):
        self.write("a", "1\n")
        self.commit()
        self.git("tag", "-a", "v1", "-m", "for acme")
        self.git("branch", "acme-fix")
        d, _ = self.scan("--term", "acme")
        self.assertEqual(len(self.find(d, where="metadata", kind="extra leak term")), 2)

    def test_internal_urls_and_remote_hosts(self):
        self.git("remote", "add", "origin", "git@git.acme-vcs.test:x/y.git")
        self.git("remote", "add", "pub", "https://github.com/x/y.git")
        self.write("a.md", "http://wiki.foo.inter" + "nal/x 192.168." + "1.20 git.acme-vcs.test https://github.com/x\nv10.1.2.3.4\n")
        self.commit()
        d, _ = self.scan()
        kinds = {h["kind"] for h in self.find(d, where="tree")}
        self.assertEqual(kinds, {"internal host", "private ip", "remote host"})

    def test_sibling_folders_are_hints_only(self):
        os.makedirs(os.path.join(self.parent, "bigclient"))
        os.makedirs(os.path.join(self.parent, "docs"))
        self.write("a.md", "bigclient docs\n")
        self.commit()
        d, _ = self.scan()
        self.assertEqual({(h["kind"], h["hint"]) for h in d["hits"]}, {("sibling folder", True)})

    def test_terms_from_original_catches_leaks_in_a_clone(self):
        self.write("a.md", "by jane@corp-mail.test\n")
        self.commit(GIT_AUTHOR_EMAIL="jane@corp-mail.test")
        clone = os.path.join(self.parent, "verify")
        self.git("checkout", "-q", "--orphan", "public-release")
        self.git("commit", "-q", "-m", "Initial public release")
        self.git("clone", "-q", "--branch", "public-release", "--single-branch", "file://" + self.repo, clone)
        without, _ = self.scan(repo=clone)
        with_terms, _ = self.scan("--terms-from", self.repo, repo=clone)
        self.assertFalse(self.find(without, kind="email"))
        self.assertTrue(self.find(with_terms, kind="email"))

    def test_binary_files_are_checked_for_literals(self):
        self.write("x.bin", b"\0\1\2 acme-secret-project \0")
        self.commit()
        d, _ = self.scan("--term", "acme-secret-project")
        self.assertTrue(self.find(d, kind="extra leak term", where="tree"))

    def test_odd_file_names(self):
        self.write("a bé.md", KEY)
        self.commit()
        d, _ = self.scan()
        self.assertEqual({h["where"] for h in self.find(d, kind="provider key")}, {"tree", "history"})

    def test_empty_repo_and_non_repo(self):
        self.write("a.txt", KEY)
        d, _ = self.scan()
        self.assertTrue(self.find(d, kind="provider key"))
        self.assertEqual(self.run_scan(repo=self.home).returncode, 2)

    def test_truncation_is_announced(self):
        self.write("a.txt", (KEY + "\n") * 40)
        self.commit()
        self.assertIn("15 more", self.run_scan().stdout)

    def test_scan_changes_nothing(self):
        self.write("a.txt", KEY)
        self.commit()
        before = subprocess.run(["git", "status", "--porcelain"], cwd=self.repo, capture_output=True, env=self.env).stdout
        self.run_scan()
        after = subprocess.run(["git", "status", "--porcelain"], cwd=self.repo, capture_output=True, env=self.env).stdout
        self.assertEqual(before, after)


    # --- regressions from the 0.7.0 QA review

    def kinds(self, body, *a):
        """Kinds reported for one file holding this text, as {kind: hint}."""
        self.write("probe.txt", body)
        d, r = self.scan(*a)
        return {h["kind"]: h["hint"] for h in d["hits"] if h["location"].startswith("probe.txt")}

    def test_blob_first_seen_as_env_is_scanned_under_its_other_name(self):
        self.write(".env", "A='%s'\n" % KEY)
        self.commit()
        self.git("mv", ".env", "settings.txt")
        self.commit()
        self.git("rm", "-q", "settings.txt")
        self.commit()
        d, _ = self.scan()
        (h,) = self.find(d, kind="provider key")
        self.assertIn("settings.txt", h["location"])

    def test_allowing_an_account_name_keeps_home_paths(self):
        body = "/Us" "ers/janeroe/a\n" + "/ho" "me/janeroe/b\ngithub.com/janeroe\n"
        self.assertEqual(self.kinds(body, "--allow", "janeroe"), {"home path": False})

    def test_secret_in_a_name_is_masked_before_terms(self):
        self.write("sk_" + "live_acme9aQ2canaryZx81.txt", "x\n")
        self.commit()
        self.git("branch", "sk_" + "live_acme9aQ2canaryZx81")
        for flags in ((), ("--json",)):
            self.assertNotIn("canary", self.run_scan("--term", "acme", *flags).stdout)

    def test_control_characters_in_messages_hide_nothing(self):
        self.write("a", "1\n")
        self.commit("ok\n\x1e\n" + KEY)
        self.git("tag", "-a", "v1", "-m", "x\x1f " + KEY)
        d, _ = self.scan()
        self.assertEqual(len(self.find(d, where="metadata", kind="provider key")), 2)

    def test_key_shapes(self):
        tail = "Ab3dEf6hIj9kLm2nOp5qRs8t"
        for body in ("sk-" "svcacct-" + tail, "sk-" "admin-" + tail, "sk-" + tail, '"A\\ngh' "p_" + tail + '"',
                     "glpat" "-" + tail, "npm" "_" + tail + tail[:12], "AK" "IAABCDEFGHIJKLMNOP",
                     "Authorization: Bearer " + tail):
            self.assertIn(False, self.kinds(body).values(), body)

    def test_assigned_secret_shapes(self):
        pw = "pass" "word"
        for body in (pw + ' = "Pa$$word12345"', pw + ' = "hunter2"', pw + ' := "longenough1"', "'" + pw + "' => 'longenough1'",
                     "const " + pw + ': string = "longenough1"', pw + " = `longenough1`", '"api' '_key": "longenough1"',
                     "redis:/" "/:supersecret1@host", "postgres:/" "/u:p$ssw0rdlong@h/x"):
            self.assertIn(False, self.kinds(body).values(), body)
        for body in (pw + ' = "correct horse battery"', "DB_PASS" "WORD=supersecret1", "  " + pw + ": supersecret1"):
            self.assertIn(True, self.kinds(body).values(), body)
        for body in (pw + ' = "${DB_PW}"', pw + ' = ""', pw + ' = "<your one>"', pw + " = process.env.PW"):
            self.assertEqual(self.kinds(body), {}, body)

    def test_assigned_secret_value_is_masked_but_named(self):
        self.write("a.yml", "db_pass" "word: supersecret1\n")
        out = self.run_scan().stdout
        self.assertNotIn("supersecret", out)
        self.assertIn("db_password", out)

    def test_hosts_ips_and_unusual_home_names(self):
        self.assertIn("private ip", self.kinds("Server is 192.168." "1.20."))
        self.assertIn("local-network name", self.kinds("ssh db.lo" "cal"))
        self.assertIn("local-network name", self.kinds("nas.lo" "cal:22"))
        self.assertEqual(self.kinds("settings.local.json and threading.local()"), {})
        self.assertIn("home path", self.kinds("/Us" "ers/_svc/x"))
        self.assertIn("home path", self.kinds("/ho" "me/\u00e9lodie/x"))

    def test_hint_never_hides_a_private_term(self):
        os.makedirs(os.path.join(self.parent, "acme-website"))
        self.write("a.md", "see acme-website\n")
        d, _ = self.scan("--term", "acme")
        self.assertTrue(self.find(d, kind="extra leak term", hint=False))

    def test_staged_file_hidden_by_skip_worktree(self):
        self.write("a.txt", KEY)
        self.git("add", "a.txt")
        self.git("update-index", "--skip-worktree", "a.txt")
        os.remove(os.path.join(self.repo, "a.txt"))
        d, _ = self.scan()
        self.assertTrue(self.find(d, kind="provider key", where="tree"))

    def test_nested_repo_is_announced(self):
        os.makedirs(os.path.join(self.repo, "nested"))
        self.git("init", "-q", cwd=os.path.join(self.repo, "nested"))
        self.write("nested/a", "1\n")
        self.git("add", "a", cwd=os.path.join(self.repo, "nested"))
        self.git("commit", "-q", "-m", "x", cwd=os.path.join(self.repo, "nested"), GIT_AUTHOR_NAME="Fixture Person",
                 GIT_AUTHOR_EMAIL="f@example.com", GIT_COMMITTER_NAME="Fixture Person", GIT_COMMITTER_EMAIL="f@example.com")
        self.assertIn("nested", self.run_scan().stdout)

    def test_named_env_files(self):
        for name, flagged in (("prod.env", True), (".env.local", True), ("example.env", False), (".env.sample", False)):
            self.write(name, "x\n")
            d, _ = self.scan()
            self.assertEqual(bool([h for h in self.find(d, kind="env file") if h["location"] == name]), flagged, name)

    def test_noreply_at_a_private_domain_is_reported(self):
        self.write("a", "1\n")
        self.commit(GIT_AUTHOR_EMAIL="noreply@privcorp.test")
        d, _ = self.scan()
        self.assertTrue(self.find(d, kind="email"))

    def test_tagger_identity(self):
        self.write("a", "1\n")
        self.commit()
        self.git("tag", "-a", "v1", "-m", "x", GIT_COMMITTER_NAME="Other Dude", GIT_COMMITTER_EMAIL="o@privcorp.test")
        d, _ = self.scan()
        self.assertTrue(self.find(d, kind="email", where="metadata"))

    def test_tag_pointing_at_a_blob(self):
        self.write("a", "1\n")
        self.commit()
        sha = subprocess.run(["git", "hash-object", "-w", "--stdin"], input=KEY.encode(), cwd=self.repo, env=self.env,
                             capture_output=True).stdout.decode().strip()
        self.git("tag", "loose", sha)
        d, _ = self.scan()
        self.assertTrue(self.find(d, kind="provider key"))

    def test_many_matches_on_one_line_stay_fast(self):
        self.write("a.json", "acme," * 200000 + (self.home + "/x,") * 5000)
        start = time.time()
        d, _ = self.scan("--term", "acme")
        self.assertLess(time.time() - start, 15)
        self.assertTrue(self.find(d, kind="extra leak term"))

    def test_utf16_without_bom_and_binary_paths_are_named(self):
        self.write("x.dat", "by acme-secret\n".encode("utf-16-le"))
        d, _ = self.scan("--term", "acme-secret")
        self.assertTrue(self.find(d, kind="extra leak term"))
        self.assertIn("x.dat", " ".join(d["summary"]["notes"]))

    def test_unexpected_failure_exits_two(self):
        r = subprocess.run([sys.executable, SCRIPT, self.repo], env=dict(self.env, PATH="/nonexistent"), capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)

    def test_partial_clone_is_announced_and_not_fetched(self):
        self.write("a", KEY)
        self.commit()
        self.write("a", "clean\n")
        self.commit()
        self.git("config", "uploadpack.allowFilter", "true")
        clone = os.path.join(self.parent, "partial")
        self.git("clone", "-q", "--filter=blob:none", "file://" + self.repo, clone)
        count = lambda: sum(len(f) for _, _, f in os.walk(os.path.join(clone, ".git", "objects")))
        before = count()
        out = self.run_scan(repo=clone).stdout
        self.assertEqual(before, count())
        self.assertIn("NOT scanned", out)

    # --- round 2

    def test_inline_private_key_body_is_never_printed(self):
        begin, end = "-----BEG" "IN PRIVATE KEY-----", "-----E" "ND PRIVATE KEY-----"
        for size in (3, 40):
            self.write("cfg.js", 'const JWT_SEC' 'RET = "' + begin + "\\n" + "MC4CAQAwcanary" * size + "\\n" + end + '";\n')
            self.commit()
            d, r = self.scan()
            self.assertNotIn("MC4C", r.stdout + self.run_scan().stdout)
            self.assertTrue(self.find(d, kind="assigned secret", hint=False))

    def test_assignments_in_awkward_places(self):
        pw = "pass" "word"
        for body in ('"db_' + pw + ' = \\"canarypass99\\"\\n"', '"{\\"' + pw + '\\":\\"canarypass99\\"}"',
                     "ENV DB_PASS" "WORD=canarypass99", "docker run -e DB_PASS" "WORD=canarypass99 img",
                     "mysql --" + pw + "=canarypass99 -h x", "Server=db;User Id=sa;Pass" "word=canarypass99;",
                     pw + ' = "$uperSecret1"', "DB_PA" "SS=canarypass99", "pass" "phrase: canarypass99",
                     "<" + pw + ">canarypass99</" + pw + ">", "https://x.test/?to" "ken=canarypass99&a=1",
                     pw + "=abc,def12345"):
            self.write("probe.txt", body)
            d, r = self.scan()
            self.assertTrue([h for h in d["hits"] if "assigned" in h["kind"]], body)
            self.assertNotIn("canarypass", r.stdout)
        for body in ("f(" + pw + "=" + pw + ")", "to" "ken=get_token(x)", pw + " = $DB_PASSWORD", "passenger = 'somebody'"):
            self.assertEqual(self.kinds(body), {}, body)

    def test_setting_name_never_shows_part_of_a_key(self):
        self.write("a", "sk_" + "live_" + "canary4" * 9 + 'to' 'ken = "longenough1"\n')
        self.assertNotIn("nary", self.run_scan().stdout)

    def test_every_shape_has_a_prefilter(self):
        sys.path.insert(0, os.path.dirname(SCRIPT))
        import leak_scan
        self.assertEqual({k for k, _, _ in leak_scan.SHAPES}, set(leak_scan.NEEDS))

    def test_big_files_stay_fast_and_random_bytes_stay_quiet(self):
        rnd = random.Random(7)
        self.write("x.bin", b"\0" + bytes(rnd.getrandbits(8) for _ in range(4000000)) + b" " + KEY.encode() + b" ")
        self.write("x.csv", "id,name,amount,2026-01-01\n" * 400000)
        self.commit()
        start = time.time()
        d, _ = self.scan()
        self.assertLess(time.time() - start, 20)
        self.assertEqual({h["kind"] for h in d["hits"]}, {"provider key"})

    # --- round 3

    def test_settings_named_pass(self):
        for body in ("auth: { user: 'x', pa" "ss: 'canarypass99' }", 'dbPa' 'ss: "canarypass99"', "PA" "SS=canarypass99",
                     "smtp2Pa" "ss = 'canarypass99'", "AccountName=x;Account" "Key=canarypass99Zz==;", "SharedAccess" "Key=canarypass99"):
            self.write("probe.txt", body)
            d, r = self.scan()
            self.assertTrue([h for h in d["hits"] if "assigned" in h["kind"]], body)
            self.assertNotIn("canarypass", r.stdout)
        for body in ('bypass: "somebody"', 'passed: "somebody"', 'compass = "somebody"', 'byPassed: "somebody"'):
            self.assertEqual(self.kinds(body), {}, body)

    def test_unquoted_secret_in_files_with_nul_bytes(self):
        line = "DB_PASS" "WORD=canarypass99\n"
        for body in (line.encode("utf-16-le"), b"log \0 line\n" + line.encode()):
            self.assertIn("unquoted assigned secret", self.kinds(body))

    def test_setting_name_inside_a_found_secret_is_hidden(self):
        for body in ('DB_PASS' 'WORD="my-canary-to' 'ken=abcdef123"', 'Bea' 'rer canarycanary1234567890.to' 'ken = "abcdef"'):
            self.write("probe.txt", body)
            self.assertNotIn("canary", self.run_scan().stdout + self.run_scan("--json").stdout, body)


if __name__ == "__main__":
    unittest.main()
