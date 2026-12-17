#!/usr/bin/env python3
"""Read-only leak scan of a git repo: working tree, index, full history, metadata.

Every matched value is masked in the output, and terms are never written to
disk. Standard library only. Exit codes: 0 clean, 1 hits to judge, 2 error.
"""
import argparse
import collections
import getpass
import json
import os
import re
import socket
import subprocess
import sys

SECRET, PATH, PEOPLE, ORG, URL = "secret", "path", "people", "organisation", "internal-url"

COMMON_FOLDERS = set(
    "archive assets backup backups client clients code config data demo desktop dist docs "
    "documents downloads examples home library misc notes personal private projects public "
    "repos sandbox scratch scripts server shared site sites source temp test testing tests "
    "tmp tools users web website work".split()
)
PLACEHOLDER_USERS = r"(?:name|you|your[-_]?name|yourname|user|username|me|someone|example|shared|public)"
PUBLIC_EMAIL = re.compile(
    r"^(?:.*@users\.noreply\.(?:github|gitlab)\.com|noreply@(?:github|gitlab|anthropic)\.com"
    r"|.*@(?:.*\.)?example\.(?:com|org|net))$", re.I
)

# Start of a token. Also true straight after an escaped newline, as in "A\\nghp_...".
START = r"(?:(?<![A-Za-z0-9_])|(?<=\\[nrt]))"
# The telling part of a setting's name; line() extends it left to the whole name.
SECRET_NAME = (r"(?P<name>(?:(?:api|account|access)[_-]?key|secret|token|passw(?:or)?d|passphrase|pwd"
               # "pass" as a word or a camel-case ending: not bypass, passed or passenger
               r"|(?<![a-z])pass(?![a-z])|(?-i:(?<=[a-z0-9])Pass(?![a-z]))"
               r"|private[_-]?key(?![\w-]{0,40}(?:path|file)))[\w-]{0,40})")

# (kind, class, regex). Group "v" is the part to mask; "name", if present, is shown.
SHAPES = [
    ("provider key", SECRET,
     START + r"(?P<v>(?:sk|pk|rk)[-_](?:live|test|ant|proj|or|svcacct|admin)[-_][A-Za-z0-9_-]{8,})"),
    ("api key", SECRET, START + r"(?P<v>sk-(?:[A-Za-z0-9]{20,}|(?=[A-Za-z_-]{0,200}\d)[A-Za-z0-9_-]{20,}))"),
    ("aws access key", SECRET, START + r"(?P<v>(?:AKIA|ASIA)[0-9A-Z]{16})(?![A-Za-z0-9])"),
    ("github token", SECRET, START + r"(?P<v>gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    ("gitlab token", SECRET, START + r"(?P<v>glpat-[A-Za-z0-9_-]{16,})"),
    ("npm token", SECRET, START + r"(?P<v>npm_[A-Za-z0-9]{30,})"),
    ("hugging face token", SECRET, START + r"(?P<v>hf_[A-Za-z0-9]{25,})"),
    ("slack token", SECRET, START + r"(?P<v>xox[abeoprs]-[A-Za-z0-9-]{10,})"),
    ("google api key", SECRET, START + r"(?P<v>AIza[0-9A-Za-z_-]{35})"),
    ("json web token", SECRET, START + r"(?P<v>eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"),
    ("private key", SECRET, r"(?P<v>-----BEGIN [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----)"),
    ("pem block", SECRET, r"(?P<v>-----BEGIN (?![A-Z ]{0,40}PRIVATE KEY)[A-Z ]{1,40}-----)"),
    ("bearer token", SECRET, r"\bBearer\s{1,5}(?P<v>[A-Za-z0-9._~+/=-]{16,})"),
    ("url credentials", SECRET, r"://[^\s/:@'\"<>]{0,200}:(?P<v>[^\s/@'\"<>]{3,200})@"),
    ("assigned secret", SECRET,
     r"(?i)" + SECRET_NAME + r"[\\\"'`]{0,4}\s{0,20}(?::\s{0,5}[\w<>|.\[\]]{1,40}\s{0,5}=|:=|=>|[:=]{1,3})\s{0,20}"
     r"(?P<q>\\{0,3}[\"'`])(?P<v>(?:(?!(?P=q)).){3,5000})(?P=q)"),
    # "NAME: value" or "NAME = value" as a whole line.
    ("unquoted assigned secret", SECRET,
     r"(?i)^\s{0,200}(?:export\s+|-\s+|set\s+|env\s+)?[\w.-]{0,80}?" + SECRET_NAME
     + r"\s{0,20}[:=]\s{0,20}(?P<v>[^\s\"'`;(){}\[\]<>]{6,300})\s{0,20}(?:#.*)?$"),
    # NAME=value inside a command, URL or connection string.
    ("unquoted assigned secret", SECRET,
     r"(?i)" + SECRET_NAME + r"=(?P<v>[^\s\"'`;&(){}\[\]<>\\]{6,5000})(?![^\s\"'`;&)}\]<>\\])"),
    ("unquoted assigned secret", SECRET,
     r"(?i)<" + SECRET_NAME + r">(?P<v>[^<>\s]{3,300})</"),
    ("home path", PATH, r"(?i)(?:/Users/|/home/|[A-Z]:\\{1,2}Users\\{1,2})(?!" + PLACEHOLDER_USERS
     + r"(?![\w.-]))(?P<v>\w[\w.-]*)"),
    ("~/ path", PATH, r"(?<![\w~])(?P<v>~/[\w.][\w./-]*)"),
    ("internal host", URL,
     r"(?i)\b(?P<v>(?:[a-z0-9-]{1,63}\.){1,8}(?:internal|corp|lan|intranet))\b(?!\s*\()"),
    ("internal host", URL, r"(?i)://(?P<v>(?:[a-z0-9-]{1,63}\.){1,8}local)\b"),
    ("local-network name", URL,
     r"(?i)(?<![\w./-])(?P<v>(?:[a-z0-9-]{1,63}\.){1,8}local)(?![\w(-]|\.\w)"),
    ("localhost url", URL, r"(?i)(?P<v>(?:\blocalhost|\b127\.0\.0\.1):\d{2,5})\b"),
    ("private ip", URL,
     r"(?<![\d.])(?P<v>(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}))(?!\d|\.\d)"),
]
SHAPES = [(kind, cls, re.compile(rx)) for kind, cls, rx in SHAPES]
# A shape can only match text containing one of these (lower case); checking first keeps big files fast.
NEEDS = {
    "provider key": ("sk", "pk", "rk"), "api key": ("sk-",), "aws access key": ("akia", "asia"),
    "github token": ("gh", "github_pat_"), "gitlab token": ("glpat-",), "npm token": ("npm_",),
    "hugging face token": ("hf_",), "slack token": ("xox",), "google api key": ("aiza",), "json web token": ("eyj",),
    "private key": ("-----begin",), "pem block": ("-----begin",), "bearer token": ("bearer",), "url credentials": ("://",),
    "assigned secret": ("key", "secret", "token", "pass", "pwd"),
    "unquoted assigned secret": ("key", "secret", "token", "pass", "pwd"),
    "home path": ("/users/", "/home/", "users\\"), "~/ path": ("~/",),
    "internal host": (".internal", ".corp", ".lan", ".intranet", ".local"), "local-network name": (".local",),
    "localhost url": ("localhost:", "127.0.0.1:"), "private ip": ("10.", "192.168.", "172."),
}
# Often fine in public files: reported as hints, not leaks.
HINT_KINDS = {"~/ path", "localhost url", "local-network name", "pem block", "unquoted assigned secret"}
# Safe to show as they are: they carry no identity.
UNMASKED_KINDS = {"localhost url", "pem block"}
# A reference to a secret, not a secret: ${X}, $X, {{x}}, <x>, %X%, process.env.X.
REFERENCE = re.compile(
    r"^(?:\$\{[^}]*\}|\$[A-Z_][A-Z0-9_]*|\$?\{\{.*\}\}|\$\(.*\)|<.*>|%\w+%|(?:process\.env|os\.environ|import\.meta\.env|env|secrets)\.[\w.]+)$")


def is_env_file(path):
    base = path.rsplit("/", 1)[-1].lower()
    templates = ("example", "sample", "template", "dist")
    if base.startswith(".env."):
        return base.rsplit(".", 1)[-1] not in templates
    return base == ".env" or (base.endswith(".env") and base[:-4] not in templates)


class ScanError(Exception):
    pass


def git_env():
    # No lazy fetch: the scan must not write to a partial clone, or use the network.
    return dict(os.environ, GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", LC_ALL="C")


def git(repo, *args, stdin=None, check=True):
    cmd = ["git", "-C", repo, "-c", "core.quotePath=false", "-c", "log.showSignature=false",
           "-c", "log.showRoot=true", "-c", "core.fsmonitor=false",
           "-c", "i18n.logOutputEncoding=UTF-8", *args]
    r = subprocess.run(cmd, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env())
    if check and r.returncode != 0:
        raise ScanError("git %s failed: %s" % (args[0], r.stderr.decode("utf-8", "replace").strip()))
    return r.stdout if r.returncode == 0 else b""


def text(b):
    return b.decode("utf-8", "replace")


def records(data, size):
    """Split NUL-separated output into fixed-size records; never drop a partial one."""
    fields = data.split(b"\0")
    if fields and not fields[-1].strip():
        fields.pop()
    if len(fields) % size:
        raise ScanError("could not parse git metadata output")
    return [fields[i:i + size] for i in range(0, len(fields), size)]


def mask(value):
    return "%s… (%d)" % (value[:1], len(value))


def mask_secret(value):
    """Enough to recognise the kind of key, never enough to use it."""
    header = re.match(r"-----BEGIN [A-Z ]{1,60}-----", value)
    if header:  # the header names the kind of key; the rest may be the key itself
        return header.group(0) + ("… (%d)" % len(value) if len(value) > header.end() else "")
    prefix = re.match(r"(?:(?:sk|pk|rk)[-_](?:live|test|ant|proj|or|svcacct|admin)[-_]|sk-|gh[pousr]_|github_pat_|glpat-|npm_|hf_|eyJ|xox[a-z]-|AKIA|ASIA|AIza)", value)
    return "%s… (%d)" % (prefix.group(0) if prefix else value[:1], len(value))


class Term:
    """A literal to look for. Word-bounded for names that are often ordinary words."""

    def __init__(self, value, kind, cls, hint=False, bounded=False):
        self.value, self.kind, self.cls, self.hint = value, kind, cls, hint
        body = re.escape(value)
        if bounded:
            body = r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"
        self.rx = re.compile(body, re.I)


def remote_hosts(repo):
    hosts = set()
    for line in text(git(repo, "remote", "-v")).splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        m = re.match(r"(?:[a-z+]+://)?(?:[^@/]+@)?([A-Za-z0-9.-]+\.[A-Za-z]{2,})(?=[:/])", parts[1])
        if m:
            hosts.add(m.group(1).lower())
    return hosts


def build_terms(repo, args):
    allowed = {a.strip().lower() for a in args.allow if a.strip()}
    public = {h.lower() for h in (args.public_host or ["github.com"])}
    terms, seen, skipped_short = [], set(), 0

    def add(value, kind, cls, minimum=3, **kw):
        nonlocal skipped_short
        value = (value or "").strip()
        key = value.lower()
        if not value or key in allowed or key in seen:
            return
        if len(value) < minimum:
            skipped_short += 1
            return
        seen.add(key)
        terms.append(Term(value, kind, cls, **kw))

    for v in args.term:
        add(v, "extra leak term", ORG, minimum=2)
    for v in args.private_host:
        add(v, "private host", URL)

    home = os.path.expanduser("~")
    if home not in ("/", "/root", ""):
        add(home, "home directory", PATH)
    people = [text(git(repo, "config", "user.name", check=False)), text(git(repo, "config", "user.email", check=False))]
    people += text(git(repo, "log", "--all", "--format=%an%n%ae%n%cn%n%ce")).splitlines()
    taggers = git(repo, "for-each-ref", "--format=%(taggername)%00%(taggeremail)%00", "refs/tags")
    for name, email in records(taggers, 2):
        people += [text(name), text(email).strip().strip("<>")]
    for p in people:
        p = p.strip()
        if "@" in p:
            if not PUBLIC_EMAIL.match(p):
                add(p, "email", PEOPLE)
        elif p.lower() not in ("github", "root"):
            add(p, "person name", PEOPLE, bounded=True)
    try:
        user = getpass.getuser()
    except Exception:  # no passwd entry, as in some containers
        user = ""
    if user.lower() not in ("root", "user", "admin", "ubuntu", "runner"):
        add(user, "username", PEOPLE, bounded=True)

    for h in remote_hosts(repo) - public:
        add(h, "remote host", URL)
    host = socket.gethostname()
    if host.lower() not in ("localhost", "localhost.localdomain"):
        add(host, "machine name", PEOPLE, hint=True, bounded=True)
        add(host.split(".")[0], "machine name", PEOPLE, minimum=4, hint=True, bounded=True)
    top = os.path.realpath(os.fsdecode(git(repo, "rev-parse", "--show-toplevel")).rstrip("\n"))
    parent = os.path.dirname(top)
    if os.path.realpath(home) != parent and parent != "/":
        try:
            siblings = sorted(os.listdir(parent))
        except OSError:
            siblings = []
        for s in siblings:
            if (s != os.path.basename(top) and not s.startswith(".") and s.lower() not in COMMON_FOLDERS
                    and os.path.isdir(os.path.join(parent, s))):
                add(s, "sibling folder", ORG, minimum=4, hint=True, bounded=True)
    return terms, skipped_short


class Scanner:
    def __init__(self, terms, allow):
        # Private terms before hints, so that a hint can never hide one; then longest first.
        self.terms = sorted(terms, key=lambda t: (t.hint, -len(t.value)))
        self.allow = {a.strip().lower() for a in allow if a.strip()}
        self.allow_rx = [(a, re.compile(re.escape(a), re.I)) for a in self.allow]
        self.hits = collections.OrderedDict()
        self.binary, self.nested = [], []
        self.unreadable = 0

    def safe(self, s):
        """Mask any secret or private term inside a string we print, judged on the original text."""
        spans = []
        for kind, cls, rx in SHAPES:
            if cls == SECRET and kind not in UNMASKED_KINDS:
                spans += [(m.start("v"), m.end("v"), mask_secret(m.group("v"))) for m in rx.finditer(s)]
        for t in self.terms:
            if not t.hint:  # a hint is often an ordinary word; masking it would hide the location
                spans += [(m.start(), m.end(), mask(m.group(0))) for m in t.rx.finditer(s)]
        out, pos = [], 0
        for a, b, shown in sorted(spans, key=lambda x: (x[0], -x[1])):
            if a >= pos:
                out += [s[pos:a], shown]
            pos = max(pos, b)  # an overlapping tail is dropped, never printed
        return re.sub(r"[\x00-\x1f\x7f-\x9f]", "?", "".join(out) + s[pos:])

    def record(self, where, location, kind, cls, hint, value, shown, blob=None):
        key = (where, location, kind, value.lower())
        if key not in self.hits:
            self.hits[key] = {"where": where, "location": self.safe(location), "class": cls, "kind": kind,
                              "hint": hint, "match": shown, "blob": blob, "_id": (kind, value.lower())}

    def active(self, body):
        low = body.lower()
        return ([t for t in self.terms if t.value.lower() in low], [rx for a, rx in self.allow_rx if a in low],
                [shape for shape in SHAPES if any(n in low for n in NEEDS[shape[0]])])

    def line(self, where, location, line, blob=None, active=None):
        if not line:
            return
        terms, allow, shapes = active if active is not None else self.active(line)
        # One byte per character already explained. A value inside an allowed one, or inside
        # a longer term, is not a second finding.
        cover = bytearray(len(line)) if terms or allow else None

        def covered(a, b):
            return cover is not None and 0 not in cover[a:b]

        for rx in allow:
            for m in rx.finditer(line):
                cover[m.start():m.end()] = b"\1" * (m.end() - m.start())
        for t in terms:
            done = set()
            for m in t.rx.finditer(line):
                if covered(*m.span()):
                    continue
                cover[m.start():m.end()] = b"\1" * (m.end() - m.start())
                if m.group(0).lower() not in done:
                    done.add(m.group(0).lower())
                    self.record(where, location, t.kind, t.cls, t.hint, m.group(0), mask(m.group(0)), blob)
        secrets, secret_spans = [], []
        for kind, cls, rx in shapes:
            done = set()
            for m in rx.finditer(line):
                v = m.group("v")
                if v in done:
                    continue
                if cls == SECRET:
                    if v.lower() in self.allow or REFERENCE.match(v) or v in secrets:
                        continue
                    secrets.append(v)
                    secret_spans.append(m.span("v"))
                elif covered(*(m.span() if kind == "home path" else m.span("v"))):
                    continue  # allowed in full, or a term already reports it
                done.add(v)
                hint = kind in HINT_KINDS
                if kind in UNMASKED_KINDS:
                    shown = v
                elif cls == SECRET:
                    shown = mask_secret(v)
                    if "name" in m.groupdict():
                        if v.lower() == m.group("name").lower():
                            continue  # password=password, as in a keyword argument
                        start = m.start("name") - len(re.search(r"[\w.-]*$", line[max(0, m.start("name") - 300):m.start("name")]).group(0))
                        inside = any(a < m.end("name") and start < b for a, b in secret_spans[:-1])
                        shown = "%s = %s" % ("(name hidden)" if inside else self.safe(line[start:m.end("name")]), shown)
                        weak = len(v) < 6 or re.search(r"\s", v) or re.match(r"\$\w+$", v)
                        hint = hint or bool(weak and not v.startswith("-----BEGIN"))
                elif kind == "~/ path":
                    shown = v if re.match(r"~/\.(?:claude|config|ssh|aws|local|bashrc|zshrc)\b/?$", v) else "~/" + mask(v[2:])
                else:
                    shown = mask(v)
                self.record(where, location, kind, cls, hint, v, shown, blob)

    def content(self, where, path, data, blob=None):
        prefix = path if blob is None else "%s:%s" % (blob[:10], path)
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            data = data.decode("utf-16", "replace").encode("utf-8", "replace")
        if b"\0" in data:
            self.binary.append(path)
            self.binary_content(where, prefix + " (binary)", data, blob)
        else:
            self.lines(where, prefix, text(data), blob)

    def lines(self, where, prefix, body, blob):
        active = self.active(body)
        if any(active):
            for n, line in enumerate(body.split("\n"), 1):
                self.line(where, "%s:%d" % (prefix, n), line, blob, active)

    def binary_content(self, where, location, data, blob):
        """Terms anywhere; shapes only in runs of readable text, as random bytes match short ones."""
        for body in (text(data), text(data.replace(b"\0", b""))):  # the second reads UTF-16
            terms, allow, _ = self.active(body)
            if terms:
                self.line(where, location, body, blob, (terms, allow, []))
        for raw in (data, data.replace(b"\0", b"")):
            runs = b"\n".join(re.findall(rb"[\x20-\x7e]{8,}", raw)).decode("ascii")
            terms, allow, shapes = self.active(runs)
            shapes = [x for x in shapes if x[0] not in HINT_KINDS or x[0] == "unquoted assigned secret"]
            if shapes:
                for line in runs.split("\n"):
                    self.line(where, location, line, blob, ([], allow, shapes))

    def path(self, where, path):
        self.line(where, path + " (file name)", path)
        if is_env_file(path):
            self.record(where, path, "env file", SECRET, False, path, "tracked or unignored env file")


def cat_blobs(repo, shas):
    """Yield (sha, bytes) for each blob, streamed through one git process."""
    if not shas:
        return
    p = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, env=git_env())
    try:
        for sha in shas:
            p.stdin.write(sha.encode() + b"\n")
            p.stdin.flush()
            head = p.stdout.readline().split()
            if len(head) != 3:
                yield sha, None
                continue
            data = p.stdout.read(int(head[2]))
            p.stdout.read(1)
            yield sha, data if head[1] == b"blob" else None
    finally:
        p.stdin.close()
        p.stdout.close()
        p.wait()


def scan_tree(repo, sc):
    paths = [os.fsdecode(p) for p in git(repo, "ls-files", "-co", "--exclude-standard", "-z").split(b"\0") if p]
    for path in sorted(set(paths)):
        full = os.path.join(repo, path)
        if not os.path.lexists(full):
            continue  # the index pass below covers it
        sc.path("tree", path)
        if is_env_file(path):
            continue  # never opened; its presence is the finding
        try:
            if os.path.islink(full):
                sc.line("tree", path + " (symlink target)", os.readlink(full))
            elif os.path.isfile(full):
                with open(full, "rb") as f:
                    sc.content("tree", path, f.read())
            else:
                sc.nested.append(path)
        except OSError:
            sc.unreadable += 1

    # Staged content that the files on disk don't show still ships with the next commit:
    # edited since, missing, or hidden by skip-worktree / assume-unchanged.
    hidden = {os.fsdecode(p) for p in git(repo, "diff", "--name-only", "-z").split(b"\0") if p}
    for entry in git(repo, "ls-files", "-v", "-z").split(b"\0"):
        if entry and (entry[:1] == b"S" or entry[:1].islower()):
            hidden.add(os.fsdecode(entry[2:]))
    staged = {}
    for entry in git(repo, "ls-files", "-s", "-z").split(b"\0"):
        if entry:
            meta, path = entry.split(b"\t", 1)
            mode, sha, _ = meta.split()
            path = os.fsdecode(path)
            if not os.path.lexists(os.path.join(repo, path)):
                sc.path("tree", path)
                hidden.add(path)
            if mode != b"160000" and path in hidden and not is_env_file(path):
                staged.setdefault(sha.decode(), path)
    for sha, data in cat_blobs(repo, list(staged)):
        if data is None:
            sc.unreadable += 1
        else:
            sc.content("tree", staged[sha] + " (in the index)", data)


def scan_history(repo, sc):
    """Each distinct file version once, attributed to the first commit that has it."""
    first, paths, commit = collections.OrderedDict(), collections.OrderedDict(), ""
    raw = git(repo, "log", "--all", "--reverse", "--topo-order", "-m", "--raw", "--no-abbrev", "--no-renames",
              "--no-ext-diff", "--format=commit %H %ad", "--date=short")
    for line in raw.split(b"\n"):
        if line.startswith(b"commit "):
            commit = text(line[7:15] + line[line.rindex(b" "):])
        elif line.startswith(b":"):
            meta, path = line.split(b"\t", 1)
            _, mode, _, sha, _ = meta.split()
            path, sha = os.fsdecode(path), sha.decode()
            paths.setdefault(path, commit)
            # Env files are not opened, but the same content under any other name is.
            if mode not in (b"000000", b"160000") and (sha not in first or is_env_file(first[sha][0])):
                first[sha] = (path, commit)
    loose_trees = 0
    refs = git(repo, "for-each-ref", "--format=%(refname:short)%00%(objecttype)%00%(objectname)%00%(*objecttype)%00%(*objectname)%00")
    for name, kind, sha, peeled_kind, peeled in records(refs, 5):
        kind, sha = (peeled_kind, peeled) if peeled_kind else (kind, sha)
        if kind == b"blob":
            first.setdefault(sha.decode(), ("(ref %s)" % text(name).strip(), None))
        elif kind == b"tree":
            loose_trees += 1
    for path in paths:
        sc.path("history", path)
    todo = [sha for sha, (path, _) in first.items() if not is_env_file(path)]
    for sha, data in cat_blobs(repo, todo):
        if data is None:
            sc.unreadable += 1
        else:
            sc.content("history", first[sha][0], data, blob=sha)
    for h in sc.hits.values():
        if h["where"] == "history" and h["blob"]:
            h["commit"] = first[h["blob"]][1]
    return len(first), loose_trees


def scan_metadata(repo, sc):
    commits = records(git(repo, "log", "--all", "-z", "--format=%h%x00%an <%ae>%x00%cn <%ce>%x00%B"), 4)
    for sha, author, committer, message in commits:
        for label, value in (("author", author), ("committer", committer), ("message", message)):
            for line in text(value).split("\n"):
                sc.line("metadata", "commit %s %s" % (text(sha), label), line)
    refs = git(repo, "for-each-ref", "--format=%(refname:short)%00%(taggername) %(taggeremail)%00"
               "%(if)%(taggername)%(then)%(contents)%(end)%00")
    for name, tagger, message in records(refs, 3):
        name = text(name).strip()
        sc.line("metadata", "ref name " + name, name)
        for line in (text(tagger) + "\n" + text(message)).split("\n"):
            sc.line("metadata", "tag " + name, line)
    return len(commits)


def listed(paths, sc, limit=10):
    paths = sorted(set(paths))
    more = ", and %d more" % (len(paths) - limit) if len(paths) > limit else ""
    return ", ".join(sc.safe(p) for p in paths[:limit]) + more


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--term", action="append", default=[], help="extra private term (repeatable)")
    ap.add_argument("--private-host", action="append", default=[], help="host that must not appear (repeatable)")
    ap.add_argument("--public-host", action="append", default=[], help="intended public host (default github.com)")
    ap.add_argument("--allow", action="append", default=[], help="value that is meant to be public (repeatable)")
    ap.add_argument("--terms-from", metavar="REPO", help="build the term list from this repo instead (for checking a clone)")
    ap.add_argument("--max", type=int, default=25, help="hits listed per group (default 25; 0 = all)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    top = git(os.path.abspath(args.repo), "rev-parse", "--show-toplevel", check=False)
    if not top:
        raise ScanError("%s is not inside a git work tree" % args.repo)
    repo = os.fsdecode(top).rstrip("\n")
    terms, short = build_terms(os.path.abspath(args.terms_from) if args.terms_from else repo, args)
    sc = Scanner(terms, args.allow)

    has_commits = bool(git(repo, "rev-list", "--all", "-n", "1"))
    scan_tree(repo, sc)
    blobs, loose_trees = scan_history(repo, sc) if has_commits else (0, 0)
    commits = scan_metadata(repo, sc) if has_commits else 0

    hits = list(sc.hits.values())
    in_tree = {h["_id"] for h in hits if h["where"] == "tree"}
    for h in hits:
        h["still_in_tree"] = h.pop("_id") in in_tree
    leaks = [h for h in hits if not h["hint"]]
    notes = []
    if text(git(repo, "rev-parse", "--is-shallow-repository")).strip() == "true":
        notes.append("SHALLOW CLONE: history is incomplete here, so a clean result does not cover it.")
    if not has_commits:
        notes.append("No commits yet: only the working tree was scanned.")
    if sc.binary:
        notes.append("Binary files, searched only for plain text inside them: %s." % listed(sc.binary, sc))
    if sc.nested:
        notes.append("Nested repos or submodules, NOT scanned: %s." % listed(sc.nested, sc))
    if loose_trees:
        notes.append("%d refs point straight at a tree and were NOT scanned." % loose_trees)
    if git(repo, "config", "--get-regexp", r"^(remote\..*\.(promisor|partialclonefilter)|extensions\.partialclone)$", check=False):
        notes.append("PARTIAL CLONE: file versions missing here were not fetched, so history is incomplete.")
    if sc.unreadable:
        notes.append("%d objects or files could not be read and were NOT scanned." % sc.unreadable)
    if short:
        notes.append("%d detected terms were too short to search for." % short)
    summary = {
        "head": text(git(repo, "rev-parse", "--short", "HEAD", check=False)).strip() or None,
        "uncommitted": len(text(git(repo, "status", "--porcelain")).splitlines()),
        "commits": commits, "blobs": blobs, "terms": len(terms),
        "leaks_to_judge": len(leaks), "hints": len(hits) - len(leaks), "notes": notes,
    }
    if args.json:
        print(json.dumps({"summary": summary, "hits": hits}, indent=1, ensure_ascii=False))
        return 1 if hits else 0

    print("Scanned HEAD %(head)s (%(uncommitted)d uncommitted paths), %(commits)d commits, %(blobs)d file versions, "
          "%(terms)d terms." % summary)
    for n in notes:
        print("NOTE: " + n)
    groups = collections.OrderedDict()
    for h in sorted(hits, key=lambda h: (h["hint"], ("tree", "history", "metadata").index(h["where"]))):
        groups.setdefault((h["where"], "hint" if h["hint"] else "judge", h["class"], h["kind"]), []).append(h)
    for (where, level, cls, kind), hs in groups.items():
        print("\n[%s] %s / %s: %d %s" % (where, cls, kind, len(hs), "(hint)" if level == "hint" else ""))
        for h in hs if args.max == 0 else hs[:args.max]:
            extra = ""
            if h["where"] == "history" and h["blob"]:
                extra = " | %s | %s" % ("commit " + h["commit"] if h["commit"] else "no commit, only a ref",
                                        "also in tree" if h["still_in_tree"] else "history only")
            print("  %s | %s%s" % (h["location"], h["match"], extra))
        if args.max and len(hs) > args.max:
            print("  ... %d more (use --max 0 to list them all)" % (len(hs) - args.max))
    print("\n%d to judge, %d hints." % (summary["leaks_to_judge"], summary["hints"]))
    return 1 if hits else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except ScanError as e:
        print("leak_scan: %s" % e, file=sys.stderr)
        sys.exit(2)
    except Exception as e:  # never exit 1, which means "hits to judge"; never print a value
        print("leak_scan: did not finish (%s)" % type(e).__name__, file=sys.stderr)
        sys.exit(2)
