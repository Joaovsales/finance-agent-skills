import unittest

import check_public_safe as guard


def planted(*parts):
    """Assemble a leak from pieces so this file does not contain one itself."""
    return "".join(parts)


LEAK_CASES = {
    "ipv4": planted("host: ", "198", ".", "51", ".", "100", ".", "7"),
    "uuid": planted("asset ", "3f2504e0", "-4f89-", "41d3", "-9a0c", "-", "0305e82c3301"),
    "email": planted("owner: ", "someone", "@", "mail", "-provider", ".com"),
    "overlay-hostname": planted("endpoint: agent.", "ts", ".", "net"),
    "assigned-secret": planted("SECURO_MCP_TOKEN=", "Xk9f4c1d8b7e6a5f4c3d2e1b0a9f8c7Zt"),
    "github-token": planted("token: ", "gh", "p_", "a1b2c3d4e5f6g7h8i9j0k1l2"),
    "private-key": planted("-----BEGIN ", "RSA ", "PRIVATE KEY", "-----"),
}

PLACEHOLDERS = """
url: ${SECURO_MCP_URL}
headers: { Authorization: "Bearer ${SECURO_MCP_TOKEN}" }
token: "<token from your secret manager>"
api_key: "$SECURO_MCP_TOKEN"
"""


class CheckerTest(unittest.TestCase):
    def test_each_shape_is_caught_with_its_rule(self):
        for expected_rule, text in LEAK_CASES.items():
            findings = guard.scan_text("example.md", text)
            self.assertTrue(findings, expected_rule)
            self.assertIn(expected_rule, {finding["rule"] for finding in findings}, expected_rule)
            self.assertEqual({finding["file"] for finding in findings}, {"example.md"})

    def test_placeholders_and_loopback_are_not_findings(self):
        self.assertEqual(guard.scan_text("client.jsonc", PLACEHOLDERS), [])
        self.assertEqual(guard.scan_text("setup.md", "bind 127.0.0.1 or 0.0.0.0, never public"), [])
        self.assertEqual(guard.scan_text("fixture.json", "contact is author@example.com"), [])

    def test_blocklist_term_is_caught_and_line_numbers_are_reported(self):
        findings = guard.scan_text("notes.md", "first line\nsecond line mentions TermFromLocal\n", ["TermFromLocal"])
        self.assertEqual([(finding["rule"], finding["line"]) for finding in findings], [("blocklist", 2)])

    def test_repository_is_public_safe(self):
        findings = guard.scan()
        self.assertEqual(findings, [], "\n".join(
            f"{finding['file']}:{finding['line']} {finding['rule']} {finding['matched']!r}"
            for finding in findings))


if __name__ == "__main__":
    unittest.main()
