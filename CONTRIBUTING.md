# Contributing

This provider is generated from `pydantic/terraform-provider-logfire` with the
Pulumi Terraform bridge.

## Local Checks

```bash
python3 scripts/test_build_workflows.py
(cd provider/shim && go test ./...)
(cd provider && go test ./...)
make schema
make generate_sdks
make build_go build_nodejs build_python
```

Normal updates use `PULUMI_CONVERT=0` by default, matching CI. To regenerate
converted examples, set `PULUMI_CONVERT=1` explicitly.

Install the local generated-artifact hook if you want it:

```bash
pre-commit install
```

The workflow checks cover build cache invalidation, newly generated SDK files,
and retries after failed Windows signing. They use temporary workspaces and do
not require cloud credentials.

The `main`, `release`, and `prerelease` workflows check package names and versions,
inspect npm package contents with `npm pack --dry-run`, and validate Python
distributions with Twine. Releases must pass these checks before publishing.
To check downloaded release SDK artifacts locally:

```bash
mise exec -- python3 scripts/check_packages.py 0.2.1 nodejs.tar.gz python.tar.gz
```

For branch artifacts whose version contains `+`, add
`--allow-local-version` before the version. These artifacts are for testing and
cannot be uploaded to PyPI. The script installs Twine in a temporary virtual
environment. It does not upload packages.

## Updating Terraform Provider

`.github/workflows/upgrade-provider.yml` checks daily for new
`pydantic/terraform-provider-logfire` releases (and can also be dispatched
manually) and opens a PR with regenerated schema and SDKs. The upstream provider
version in the `User-Agent` header is derived automatically from Go build info
(`provider/shim/provider.go`), so routine bumps do not require manual edits
unless an upstream doc page needs Pulumi-specific rewrites in
`provider/resources.go`.

To upgrade manually, update the Terraform provider module in both `provider/`
and `provider/shim/`, run `go mod tidy` in both directories, then regenerate
schema and SDKs.

## Release

Tag `main` with `vX.Y.Z`, push the tag, and watch the `release` workflow. Verify
the GitHub release, npm package, PyPI package, and `sdk/vX.Y.Z` Go tag.

### npm publishing

`@pydantic/pulumi-logfire` is published from `.github/workflows/release.yml`
using npm Trusted Publishing (GitHub Actions OIDC). No `NPM_TOKEN` repository
secret is required; `publish.yml` passes `npmTrustedPublishing: true` with an
empty `NODE_AUTH_TOKEN` and relies on `id-token: write` from `release.yml`.
