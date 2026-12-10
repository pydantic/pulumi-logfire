"""Unit tests for scripts/enrich-release-notes.py."""

from __future__ import annotations

import importlib.util
import pathlib
import unittest

SCRIPT_PATH = pathlib.Path(__file__).resolve().parent / "enrich-release-notes.py"
SPEC = importlib.util.spec_from_file_location("enrich_release_notes", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


SAMPLE_UPSTREAM_RELEASES = [
    {
        "tag_name": "v0.4.0",
        "draft": False,
        "prerelease": False,
        "html_url": "https://github.com/pydantic/terraform-provider-logfire/releases/tag/v0.4.0",
        "body": "BREAKING CHANGES:\n- Removed billing_email.\n\n**Full Changelog**: https://github.com/pydantic/terraform-provider-logfire/compare/v0.3.5...v0.4.0\n",
    },
    {
        "tag_name": "v0.3.5",
        "draft": False,
        "prerelease": False,
        "html_url": "https://github.com/pydantic/terraform-provider-logfire/releases/tag/v0.3.5",
        "body": "FEATURES:\n- Added WithUserAgent.\n\n**Full Changelog**: https://github.com/pydantic/terraform-provider-logfire/compare/v0.3.4...v0.3.5\n",
    },
    {
        "tag_name": "v0.3.4",
        "draft": False,
        "prerelease": False,
        "html_url": "https://github.com/pydantic/terraform-provider-logfire/releases/tag/v0.3.4",
        "body": "FEATURES:\n- Added logfire_gateway_settings.\n",
    },
    {
        "tag_name": "v0.3.4-rc.1",
        "draft": False,
        "prerelease": True,
        "html_url": "https://github.com/pydantic/terraform-provider-logfire/releases/tag/v0.3.4-rc.1",
        "body": "Prerelease.\n",
    },
    {
        "tag_name": "v0.3.3",
        "draft": False,
        "prerelease": False,
        "html_url": "https://github.com/pydantic/terraform-provider-logfire/releases/tag/v0.3.3",
        "body": "FEATURES:\n- Added guardrails.\n",
    },
]


class EnrichReleaseNotesTests(unittest.TestCase):
    def test_parses_upstream_version_from_gomod(self) -> None:
        gomod = """\
module github.com/pydantic/pulumi-logfire/provider

require (
\tgithub.com/pydantic/terraform-provider-logfire v0.4.0 // indirect
)
"""
        self.assertEqual(MOD.parse_upstream_version_from_gomod(gomod), "v0.4.0")

    def test_selects_single_upstream_release(self) -> None:
        selected = MOD.select_upstream_releases(
            SAMPLE_UPSTREAM_RELEASES,
            prev_upstream="v0.3.5",
            curr_upstream="v0.4.0",
        )
        self.assertEqual([r["tag_name"] for r in selected], ["v0.4.0"])
        block = MOD.build_upstream_block(
            selected,
            upstream_repo="pydantic/terraform-provider-logfire",
            prev_upstream="v0.3.5",
            curr_upstream="v0.4.0",
        )
        self.assertIn("Upstream `terraform-provider-logfire` Changes ([v0.4.0]", block)
        self.assertIn("BREAKING CHANGES:\n- Removed billing_email.", block)
        self.assertNotIn("**Full Changelog**", block)
        self.assertIn("**Upstream Changelog**: https://github.com/pydantic/terraform-provider-logfire/compare/v0.3.5...v0.4.0", block)

    def test_selects_multiple_spanned_releases_excluding_prereleases(self) -> None:
        selected = MOD.select_upstream_releases(
            SAMPLE_UPSTREAM_RELEASES,
            prev_upstream="v0.3.3",
            curr_upstream="v0.3.5",
        )
        self.assertEqual([r["tag_name"] for r in selected], ["v0.3.5", "v0.3.4"])
        block = MOD.build_upstream_block(
            selected,
            upstream_repo="pydantic/terraform-provider-logfire",
            prev_upstream="v0.3.3",
            curr_upstream="v0.3.5",
        )
        self.assertIn("(`v0.3.3` -> `v0.3.5`)", block)
        self.assertIn("### [v0.3.5]", block)
        self.assertIn("### [v0.3.4]", block)
        self.assertNotIn("v0.3.4-rc.1", block)

    def test_skips_when_upstream_unchanged(self) -> None:
        selected = MOD.select_upstream_releases(
            SAMPLE_UPSTREAM_RELEASES,
            prev_upstream="v0.3.3",
            curr_upstream="v0.3.3",
        )
        self.assertEqual(selected, [])

    def test_merge_is_idempotent_and_preserves_existing_pulumi_notes(self) -> None:
        existing = "## What's Changed\n* Upgrade terraform-provider-logfire to v0.4.0\n"
        block1 = f"{MOD.MARKER_START}\nFirst notes\n{MOD.MARKER_END}"
        merged1 = MOD.merge_release_body(existing, block1)
        self.assertEqual(merged1, f"{block1}\n\n---\n\n{existing}")

        # Re-running with updated upstream notes replaces only the marker block.
        block2 = f"{MOD.MARKER_START}\nUpdated notes\n{MOD.MARKER_END}"
        merged2 = MOD.merge_release_body(merged1, block2)
        self.assertEqual(merged2, f"{block2}\n\n---\n\n{existing}")


if __name__ == "__main__":
    unittest.main()
