# Locked x86/64 build with the AGC dashboard fix

This branch preserves the source inputs of the AGC dashboard candidate built on
2026-12-02: four dashboard adapters, the matching Mihomo WebSocket authentication
patch, common source changes, package selections, and feed compatibility inputs
previously present only on the VM. No private overlay, node, API key, machine
identity or signing private key is included. Building never flashes a router.

## Fresh public build

Use Linux x86/64 with the normal LEDE build prerequisites, Python 3.11 or newer,
host `python3-setuptools`, GNU tar and xz. URL tests need Node.js 20 or newer.
Allow at least 60 GiB free for downloads and build outputs, more for image tests.
The selected image has a 1 GiB boot and 16 GiB ext4 root partition.

```sh
git clone https://github.com/Qianli-Ma/lede.git
cd lede
cp build-support/feeds.conf.lock feeds.conf
./scripts/feeds update -a
python3 build-support/prepare-feeds.py apply
python3 build-support/prepare-feeds.py install
python3 build-support/prepare-feeds.py check
cp build-support/agc-x86_64.config .config
make defconfig
python3 build-support/fetch-apk-source.py --top .
node package/utils/luci-app-dashboard-hub/tests/connection.cjs
make download -j8
make -j8 V=s
```

Find the image in `bin/targets/x86/64/`. It has generic upstream network defaults,
without household/AGC settings. Keep separately reviewed private `files/` inputs
outside Git. See [BUILD-SITES.md](../BUILD-SITES.md) for optional private two-site
packaging. The historical configured image's exact checksum is not a public
build target: its private overlay and original signing key are not published.

`build-support/feeds.conf.lock` pins public commits. Copy it to the native
Git-ignored `feeds.conf` override before preparing this build. The upstream
`feeds.conf.default` remains unchanged, including its video feed. `feeds.lock.json` locks patched files
and 35 compatibility files restored from older public LuCI/packages revisions.
`prepare-feeds.py apply` requires pristine pinned feeds and checks every input
before writing. Use `check` on prepared feeds; do not update feeds afterwards
without reviewing the lock. Missing patches, changed files and unexpected feed
changes fail visibly. The host setuptools compatibility link is generated
locally and ignored by Git.

Mihomo uses public feed base `c9525e69126d38eb9f117f2448a58678aa4eec7c` plus
`feed-patches/helloworld.patch`. This reproduces the package recipe and core
patch from validated VM-only commit `32fe4846f52f1fad220fc4beea352752da398590`,
without needing that unpublished commit or a feed fork. Ship dashboard and
patched core together. The standalone core patch is also retained as
`101-dashboard-header-auth.patch`.

`fetch-apk-source.py` generates the APK dependency's deterministic archive from
a public fixed-commit snapshot with verified checksums. Provenance is recorded
in `apk-source-provenance.json`. No download hash is skipped.

## Verification and browser fixtures

The functional dashboard/core code passed the 2026-12-02 isolated image tests:
four fresh browser contexts logged in to real LuCI and clicked Open without
manually entering a server or key. `/proxies` and `/rules` returned 200; missing
and wrong synthetic keys returned 401. Rule mode and DIRECT selection remained
unchanged. Old-image baselines targeted browser `127.0.0.1:9090` and failed.
See [dashboard-acceptance.json](dashboard-acceptance.json).

For new image tests, install QEMU x86, OVMF, bubblewrap, Node.js 20+ and the
Playwright system libraries. Prepare a disposable audit directory:

```sh
mkdir -p /tmp/dashboard-audit
cp package/utils/luci-app-dashboard-hub/tests/{browser.mjs,package.json,package-lock.json} /tmp/dashboard-audit/
npm ci --prefix /tmp/dashboard-audit
PLAYWRIGHT_BROWSERS_PATH=/tmp/dashboard-audit/browsers /tmp/dashboard-audit/node_modules/.bin/playwright install chromium
python3 package/utils/luci-app-dashboard-hub/tests/record-external.py /tmp/dashboard-audit/external-responses.json
```

Extract and verify a sparse raw disk with
`python3 package/utils/luci-app-dashboard-hub/tests/verify-image.py IMAGE_OR_RELEASE NEW_OUTPUT`.
The first argument can be the standard make image (with its native manifest
beside it) or a completed dual-site release directory.
This checks the signed gzip container, ext4 filesystem and 12 installed
dashboard/core file hashes against native packages. Use the generated `NEW_OUTPUT/firmware.raw` with the boot fixture.

Run `tests/boot.py fixed RAW_IMAGE /tmp/dashboard-audit /` inside
`bwrap --unshare-all`, with `/` read-only, `/dev` and `/proc` available, and
`/tmp/dashboard-audit` plus a fresh directory mounted writable at `/tmp/agc-test`.
Use absolute script and image paths. The fourth argument `/` uses system
QEMU/OVMF; it can instead name an extracted QEMU root containing `usr/bin` and
`usr/share`. It needs `usr/share/OVMF/OVMF_CODE_4M.fd` and `OVMF_VARS_4M.fd`.

The fixture changes only a qcow2 clone and launches the packaged core with a
synthetic configuration. Exact public updater URLs use recorded responses;
core API requests reach the real guest process. Test artifacts stay outside Git.
Full Nikki startup, physical-router deployment, real-key authentication, live
domain/IPv6 browser connections and the full inactive-Nikki nginx flow remain
separate tests. Domain/IPv6 URL generation and inactive links have URL tests.

## Provenance

- Main base: `74a59a5826862feacff9b9e9c93d28aec31aefd8`.
- Dashboard implementation: VM commit `71659bfe4f19f25209e4c933e55510e027e3389f`.
- Browser fixtures: VM commit `fcb19b8828a8b4bd1d5db38fd7031d00d38b312a`.
- Historical local feed pin: VM commit `414d2ed3a20a7092712d1d6b7cea24c6b2c3371b`.

The original receipt retains the validated base; subsequent merge receipts
identify the exact tested integration revision. Existing rootguard, SSD/image,
OpenSSL, wireless and feed compatibility changes are included because the
selected image depended on them. Publishing does not deploy any of them.

## Syncing upstream in your existing fork

`origin` remains your existing `Qianli-Ma/lede` repository. Only that repository
receives these changes. No changes are pushed to coolsnowwolf, fw876, or any
other upstream feed repository.

To update a development branch later:

```sh
git remote add upstream https://github.com/coolsnowwolf/lede.git
git fetch upstream
git switch -c codex/upstream-update
git merge upstream/master
```

If `upstream` is already configured, skip the remote-add command. On the branch
you want to update, `git pull --no-rebase upstream master` performs fetch plus
merge. Use a new branch first so the validated build baseline stays available.
Ordinary Git merges preserve your commits; overlapping upstream edits can still
require conflict resolution. Never use reset-hard or force-push to synchronize.

Main-source updates and feed updates are separate. A main-source pull does not
advance the six fixed feed commits. To change a feed, deliberately update its
public pin, rebase the repository-owned patch, refresh the hash lock, and rerun
configuration, build and browser checks. The preparation script rejects drift
instead of silently dropping a patch. The version-pinned release branch is
retained for reproducing the tested software, not as an automatic moving target.

The 2026-12-06 merge-tree check against upstream master
`4d966b61c4dcc86db32c983a6ac1656b8be9f2f3` found two content conflicts:
`feeds.conf.default` and `package/libs/openssl/Makefile`. During a future update,
retain/review the release feed locks, and reconcile the OpenSSL source version
with the maintained release/version convention. The feed conflict was removed
when integrating PR #1 by keeping fixed feed inputs in the separate build
profile. This is a historical conflict report,
not a tested upgrade to that upstream version. No upstream merge was applied
to the validated release source.

## GitHub Actions

The existing OpenWrt-CI workflow now runs the same public feed preparation,
configuration and APK source steps, then verifies the built image's filesystem
and dashboard/core files. It retains its existing schedule and supports manual
workflow dispatch. It uses Python 3.11 and the builder's host setuptools 78.1.1.
It builds a generic image without private site inputs. Publication does not
trigger a workflow run; VM build results are reported separately from Actions.

Both the packages and helloworld feeds provide Mihomo. The install action
installs the normal feed set, then explicitly selects patched helloworld for
Mihomo. It removes only a stale Mihomo link through the native feeds uninstall
command before reinstalling, preserving the normal source choices of its dependencies. The check action rejects any
other Mihomo owner, even when every patch file hash is correct. Copy the public
configuration and run make defconfig after installation as shown above.

## Completed public-source rebuild — 2026-12-07

[The rebuild receipt](rebuild-validation-20261207.json) records native validation
of source commit `3f9824d06c95eb425fbccbd68d1e2633ab2c2a46`. A new toolchain,
kernel and package build completed using only the verified public download cache.
Cold installation exposed a duplicate-feed Mihomo selection: the unpatched
packages recipe rejected the correct WebSocket header key. After explicit
helloworld selection and a clean core rebuild, the same authentication test
returned HTTP 401/401/200 and WebSocket false/false/true for missing, wrong and
correct synthetic keys. Enabled configuration choices remained unchanged.

The generic EFI image completed native generation with revision
`r0+8275-3f9824d06`; signature, gzip CRC, readonly ext4 check and all 12
installed dashboard/core file comparisons passed. All 526 dashboard files match
the historical browser-tested package. The image and signing key stay on the
builder; no firmware or private device overlay was uploaded to GitHub.

The four-panel LuCI browser evidence remains dated 2026-12-02; this publication
run tested the newly compiled core authentication and image contents, without
repeating that full browser suite. GitHub Actions was not executed and no online
router was changed. The receipt commit adds documentation only after validation.

## PR #1 integration with master

The integration keeps all commits already on master, including the Linux
6.18.62 update. It resolves the feed conflict by restoring master's exact
feeds.conf.default and storing the six reviewed pins in feeds.conf.lock.
Both manual instructions and Actions copy that file to the native feeds.conf
override. On an existing build checkout, perform this copy once before running
prepare-feeds.py; a missing or changed override fails visibly.

Normal git pull --no-rebase upstream master remains available. The repository
keeps merge ancestry, and upstream feed defaults can update without editing the
fixed build profile. Feed revisions and maintained package patches are still
reviewed separately; overlapping source changes can require ordinary conflict
resolution. Historical image checksums apply only to their named commits.

[The integration receipt](pr1-master-integration-20261207.json) records a passed
native incremental build of merge commit c18a02d01 with Linux 6.18.62, using the
existing toolchain and no private overlay. All 705 selected package options
match the earlier validated configuration; master adds only the default marker
for the already selected design theme. Image signature, gzip CRC, readonly
ext4 and all 12 dashboard/core file hashes pass. The rootguard is present in
the final image, and those dashboard/core hashes match the previously validated
image exactly.

A new merge-tree check against upstream 4d966b61c finds only the maintained
OpenSSL Makefile conflict. That upstream revision was not merged. Full browser,
Actions and physical-device tests were not repeated. The receipt is a
documentation-only addition after the tested source commit.


## Cold feed checkout and indexing

Fixed revisions are fetched by their exact commit, including revisions that
are no longer advertised by upstream branches. Native src-git fetches one
commit; src-git-full retains the requested commit's history. Existing
branch-based feeds keep their normal behavior.

The install action regenerates native feed indexes after patches and
compatibility recipes are applied. It verifies the four compatibility recipe
owners as well as the Mihomo owner, so a pristine-feed index cannot silently
drop the selected LuCI or hardware-data packages.

[Cold-feed validation](cold-feed-validation-20261207.json) records six real
GitHub checkouts and exact configuration equality with the previously built
master integration. Run the local Git regression without network access:

```sh
python3 build-support/tests/feeds-pinned.py
```

The fixture uses the actual native CLI and a local Git server exposing a fixed
commit outside its advertised branches. It checks both shallow and full-history
behavior. The original script fails this fixture.
