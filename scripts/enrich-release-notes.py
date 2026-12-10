#!/usr/bin/env python3
"""Enrich pydantic/pulumi-logfire GitHub Release notes with upstream terraform-provider-logfire notes."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any

MARKER_START = "<!-- BEGIN UPSTREAM NOTES -->"
MARKER_END = "<!-- END UPSTREAM NOTES -->"

SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-(.+))?$")
UPSTREAM_MOD_RE = re.compile(
    r"^\s*github\.com/pydantic/terraform-provider-logfire\s+(v\d+\.\d+\.\d+(?:-[^\s]+)?)\b",
    re.MULTILINE,
)
FULL_CHANGELOG_TAIL_RE = re.compile(r"(?:\r?\n)+\*\*Full Changelog\*\*:\s*\S+\s*$")


def parse_semver(tag: str) -> tuple[int, int, int, str] | None:
    match = SEMVER_RE.match(tag.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)), match.group(4) or "")


def is_stable_semver(tag: str) -> bool:
    parsed = parse_semver(tag)
    return parsed is not None and parsed[3] == ""


def semver_key(tag: str) -> tuple[int, int, int]:
    parsed = parse_semver(tag)
    if parsed is None:
        raise ValueError(f"not a semver tag: {tag!r}")
    return parsed[:3]


def parse_upstream_version_from_gomod(gomod_text: str) -> str | None:
    match = UPSTREAM_MOD_RE.search(gomod_text)
    return match.group(1) if match else None


def find_previous_stable_tag(tag: str, repo_dir: pathlib.Path) -> str | None:
    """Return the highest stable `v*` tag strictly less than `tag`."""
    target = semver_key(tag)
    out = subprocess.check_output(
        ["git", "-C", str(repo_dir), "tag", "--list", "v*"],
        text=True,
    )
    candidates = [
        line.strip()
        for line in out.splitlines()
        if line.strip() and is_stable_semver(line.strip()) and semver_key(line.strip()) < target
    ]
    if not candidates:
        return None
    candidates.sort(key=semver_key, reverse=True)
    return candidates[0]


def read_upstream_version_at_tag(tag: str, repo_dir: pathlib.Path) -> str | None:
    try:
        gomod = subprocess.check_output(
            ["git", "-C", str(repo_dir), "show", f"{tag}:provider/go.mod"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        return None
    return parse_upstream_version_from_gomod(gomod)


def strip_full_changelog_tail(body: str) -> str:
    return FULL_CHANGELOG_TAIL_RE.sub("", body.replace("\r\n", "\n").strip()).strip()


def select_upstream_releases(
    upstream_releases: list[dict[str, Any]],
    *,
    prev_upstream: str | None,
    curr_upstream: str,
) -> list[dict[str, Any]]:
    """Select stable upstream releases in (prev_upstream, curr_upstream], newest first."""
    curr_key = semver_key(curr_upstream)
    prev_key = semver_key(prev_upstream) if prev_upstream else None
    if prev_key is not None and prev_key >= curr_key:
        return []

    selected: list[dict[str, Any]] = []
    for rel in upstream_releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        tag = (rel.get("tag_name") or "").strip()
        if not is_stable_semver(tag):
            continue
        key = semver_key(tag)
        if key > curr_key:
            continue
        if prev_key is not None:
            if key <= prev_key:
                continue
        elif key != curr_key:
            continue
        selected.append(rel)

    selected.sort(key=lambda r: semver_key(r["tag_name"]), reverse=True)
    return selected


def build_upstream_block(
    selected_releases: list[dict[str, Any]],
    *,
    upstream_repo: str,
    prev_upstream: str | None,
    curr_upstream: str,
) -> str:
    """Format the curated upstream release notes block wrapped in idempotent HTML markers."""
    if not selected_releases:
        return ""

    sections: list[str] = []
    if len(selected_releases) == 1:
        rel = selected_releases[0]
        tag = rel["tag_name"]
        url = rel.get("html_url") or f"https://github.com/{upstream_repo}/releases/tag/{tag}"
        body = strip_full_changelog_tail(rel.get("body") or "")
        header = f"## Upstream `terraform-provider-logfire` Changes ([{tag}]({url}))"
        sections.append(f"{header}\n\n{body}" if body else header)
    else:
        span = f"`{prev_upstream}` -> `{curr_upstream}`" if prev_upstream else f"`{curr_upstream}`"
        parts = [f"## Upstream `terraform-provider-logfire` Changes ({span})"]
        for rel in selected_releases:
            tag = rel["tag_name"]
            url = rel.get("html_url") or f"https://github.com/{upstream_repo}/releases/tag/{tag}"
            body = strip_full_changelog_tail(rel.get("body") or "")
            if body:
                parts.append(f"### [{tag}]({url})\n\n{body}")
            else:
                parts.append(f"### [{tag}]({url})")
        sections.append("\n\n".join(parts))

    if prev_upstream:
        sections.append(
            f"**Upstream Changelog**: https://github.com/{upstream_repo}/compare/{prev_upstream}...{curr_upstream}"
        )

    inner = "\n\n".join(sections).strip()
    return f"{MARKER_START}\n{inner}\n{MARKER_END}"


def merge_release_body(existing_body: str, upstream_block: str) -> str:
    """Idempotently prepend or update `upstream_block` while preserving existing Pulumi notes."""
    existing = existing_body.replace("\r\n", "\n").strip()
    if not upstream_block:
        return existing + ("\n" if existing else "")

    pattern = re.compile(rf"{re.escape(MARKER_START)}[\s\S]*?{re.escape(MARKER_END)}")
    if pattern.search(existing):
        merged = pattern.sub(lambda _: upstream_block, existing, count=1).strip()
        return merged + "\n"
    if not existing:
        return upstream_block + "\n"
    return f"{upstream_block}\n\n---\n\n{existing}\n"


def github_api(
    method: str,
    path: str,
    *,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
) -> Any:
    url = f"https://api.github.com{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "pulumi-logfire-release-notes",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_all_releases(repo: str, *, token: str | None) -> list[dict[str, Any]]:
    releases: list[dict[str, Any]] = []
    page = 1
    while True:
        batch = github_api("GET", f"/repos/{repo}/releases?per_page=100&page={page}", token=token)
        if not batch:
            break
        releases.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return releases


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True, help="pulumi-logfire release tag (e.g. v0.4.0)")
    parser.add_argument("--repo", default="pydantic/pulumi-logfire", help="Target GitHub repo")
    parser.add_argument(
        "--upstream-repo",
        default="pydantic/terraform-provider-logfire",
        help="Upstream Terraform provider GitHub repo",
    )
    parser.add_argument("--repo-dir", default=".", help="Local git checkout of pulumi-logfire")
    parser.add_argument("--prev-tag", default=None, help="Override previous pulumi-logfire tag")
    parser.add_argument("--apply", action="store_true", help="Update the GitHub Release body via API")
    args = parser.parse_args(argv)

    if not is_stable_semver(args.tag):
        print(f"Skipping non-stable tag {args.tag!r}.")
        return 0

    repo_dir = pathlib.Path(args.repo_dir).resolve()
    curr_upstream = read_upstream_version_at_tag(args.tag, repo_dir)
    if not curr_upstream or not is_stable_semver(curr_upstream):
        print(f"No stable upstream terraform-provider-logfire version found at {args.tag}; skipping.")
        return 0

    prev_tag = args.prev_tag if args.prev_tag is not None else find_previous_stable_tag(args.tag, repo_dir)
    prev_upstream = read_upstream_version_at_tag(prev_tag, repo_dir) if prev_tag else None
    if prev_upstream and semver_key(prev_upstream) >= semver_key(curr_upstream):
        print(
            f"Upstream terraform-provider-logfire version unchanged ({curr_upstream}) "
            f"between {prev_tag} and {args.tag}; skipping."
        )
        return 0

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
    upstream_releases = fetch_all_releases(args.upstream_repo, token=token)
    selected = select_upstream_releases(
        upstream_releases,
        prev_upstream=prev_upstream,
        curr_upstream=curr_upstream,
    )
    if not selected:
        print(
            f"No published upstream releases found in ({prev_upstream}, {curr_upstream}] "
            f"on {args.upstream_repo}; skipping."
        )
        return 0

    upstream_block = build_upstream_block(
        selected,
        upstream_repo=args.upstream_repo,
        prev_upstream=prev_upstream,
        curr_upstream=curr_upstream,
    )

    target_release = github_api("GET", f"/repos/{args.repo}/releases/tags/{args.tag}", token=token)
    existing_body = target_release.get("body") or ""
    updated_body = merge_release_body(existing_body, upstream_block)

    if updated_body.strip() == existing_body.replace("\r\n", "\n").strip():
        print(f"Release {args.tag} on {args.repo} is already up to date.")
        return 0

    if not args.apply:
        sys.stdout.write(updated_body)
        return 0

    if not token:
        print("error: GITHUB_TOKEN or GH_TOKEN is required with --apply", file=sys.stderr)
        return 1

    github_api(
        "PATCH",
        f"/repos/{args.repo}/releases/{target_release['id']}",
        token=token,
        payload={"body": updated_body},
    )
    tags_included = ", ".join(r["tag_name"] for r in selected)
    print(f"Updated {args.repo} release {args.tag} with upstream notes for {tags_included}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
