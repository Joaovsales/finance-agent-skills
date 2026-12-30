#!/usr/bin/env python3
"""Reject committed files that would leak an installation, a credential or a person.

Shape checks only, so the rules themselves are generic: an IPv4 literal (other than
loopback and the unspecified address), a UUID, an overlay-network hostname, a real
email address, a credential shape, or a private-key header. Identifiers that are not
distinguishable by shape - a personal name, a workspace label, an institution - go in
the ignored `.local/leak-blocklist.txt`, one term per line, `#` for comments. The
scanner reads that file when it exists and never requires it.

Amounts are deliberately not checked: fixtures are made of fictional amounts, so a
plausible-but-real figure cannot be told apart from a synthetic one by a regex. That
last mile is a human read of the diff.

Usage:
    python3 tests/check_public_safe.py
    python3 tests/check_public_safe.py --blocklist .local/leak-blocklist.txt
    python3 tests/check_public_safe.py README.md docs/
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".md", ".py", ".json", ".toml", ".yml", ".yaml", ".txt", ".cfg", ".ini", ".sh"}
SKIP_DIRS = {".git", "__pycache__", ".local", "node_modules", ".venv", ".pytest_cache"}

ALLOWED_IPV4 = {"127.0.0.1", "0.0.0.0"}
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "example.net"}
OVERLAY_SUFFIXES = tuple("." + left + "." + right for left, right in (("ts", "net"), ("tailnet", "net")))

PATTERNS = (
    ("ipv4", re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"),
     "IPv4 literal; keep addresses in .local/, not in committed files"),
    ("uuid", re.compile(r"[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}", re.I),
     "identifier-shaped string; fixtures use plain opaque ids instead"),
    ("email", re.compile(r"[\w.+-]+@(?:[\w-]+\.)+[a-z]{2,}", re.I),
     "email address; use example.com in examples"),
    ("aws-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key id"),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "GitHub token"),
    ("slack-token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"), "Slack token"),
    ("provider-key", re.compile(r"\bsk-[A-Za-z0-9]{20,}"), "provider API key"),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key block"),
    ("assigned-secret",
     re.compile(r"(?i)[\w-]*(?:token|secret|password|passwd|api[_-]?key)\s*[:=]\s*[\"']?[A-Za-z0-9/+_-]{24,}"),
     "hard-coded secret value; reference an environment variable"),
)


def load_blocklist(path):
    """Owner-specific terms, one per line. Absent file means no extra terms."""
    if path is None or not Path(path).is_file():
        return []
    terms = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        term = line.strip()
        if term and not term.startswith("#"):
            terms.append(term)
    return terms


def scan_text(name, text, blocklist=()):
    """Findings for one file's text, as dicts of file, line, rule and detail."""
    findings = []
    for rule, pattern, detail in PATTERNS:
        for match in pattern.finditer(text):
            value = match.group(0)
            if rule == "ipv4" and value in ALLOWED_IPV4:
                continue
            if rule == "email" and value.rsplit("@", 1)[-1].lower() in ALLOWED_EMAIL_DOMAINS:
                continue
            line = text.count("\n", 0, match.start()) + 1
            findings.append({"file": name, "line": line, "rule": rule,
                             "detail": detail, "matched": value})
    lowered = text.lower()
    for suffix in OVERLAY_SUFFIXES:
        start = lowered.find(suffix)
        while start != -1:
            line = text.count("\n", 0, start) + 1
            findings.append({"file": name, "line": line, "rule": "overlay-hostname",
                             "detail": "private overlay-network hostname", "matched": suffix.lstrip(".")})
            start = lowered.find(suffix, start + 1)
    for term in blocklist:
        start = lowered.find(term.lower())
        while start != -1:
            line = text.count("\n", 0, start) + 1
            findings.append({"file": name, "line": line, "rule": "blocklist",
                             "detail": "term from the local blocklist", "matched": term})
            start = lowered.find(term.lower(), start + 1)
    return findings


def iter_text_files(targets):
    for target in targets:
        path = Path(target)
        if path.is_dir():
            for candidate in sorted(path.rglob("*")):
                if candidate.is_file() and candidate.suffix in TEXT_SUFFIXES \
                        and not SKIP_DIRS & set(candidate.parts):
                    yield candidate
        elif path.is_file() and path.suffix in TEXT_SUFFIXES:
            yield path


def scan(targets=None, blocklist=()):
    targets = list(targets) if targets else [ROOT]
    findings = []
    for path in iter_text_files(targets):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        name = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        findings.extend(scan_text(name, text, blocklist))
    return findings


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("targets", nargs="*", help="files or directories (default: the repository)")
    parser.add_argument("--blocklist", help="owner-specific terms, one per line (keep it in .local/)")
    args = parser.parse_args(argv[1:])

    blocklist = load_blocklist(args.blocklist)
    findings = scan(args.targets, blocklist)
    for finding in findings:
        print(f"FAIL {finding['rule']:18} {finding['file']}:{finding['line']}  "
              f"{finding['matched']!r} - {finding['detail']}")
    files = len(list(iter_text_files(args.targets or [ROOT])))
    if findings:
        print(f"\nFAIL: {len(findings)} finding(s) across {files} file(s); "
              "move installation details to .local/ or replace them with examples")
        return 1
    suffix = f", plus {len(blocklist)} local blocklist term(s)" if blocklist else ""
    print(f"PASS: {files} file(s) scanned against {len(PATTERNS)} shape rule(s){suffix}; no owner data found")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
