#!/usr/bin/env python3
"""Validate the skill's required YAML frontmatter and routing metadata."""
from pathlib import Path
import re

path = Path(__file__).resolve().parents[1] / "SKILL.md"
text = path.read_text(encoding="utf-8")
match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
assert match, "missing delimited YAML frontmatter"
fields = {}
for line in match.group(1).splitlines():
    key, separator, value = line.partition(":")
    assert separator, f"invalid frontmatter line: {line!r}"
    assert key not in fields, f"duplicate frontmatter key: {key}"
    fields[key] = value.strip()
assert set(fields) == {"name", "description"}
assert fields["name"] == path.parent.name
assert 20 <= len(fields["description"]) <= 300
assert "Use when" in fields["description"]
assert text[match.end():].lstrip().startswith("# Equity fundamentals")
print(f"PASS: SKILL.md frontmatter valid; name={fields['name']}; description={len(fields['description'])} chars")
