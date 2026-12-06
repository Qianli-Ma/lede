# Packaged dashboard connections

This package is maintained in `package/utils/luci-app-dashboard-hub`.
For a fresh clone, follow [the locked build instructions](../../../build-support/README.md).
`build-both.py` assembles the shared package into both Home and AGC images; AGC uses
`site-profiles/agc-r3/files`. Keep site credentials out of this package.

The LuCI view reads the current Nikki controller and secret through the existing
authenticated UCI permission. Wildcard listeners use the LuCI browser hostname,
including bracketed IPv6, and preserve the configured controller port.

On an ordinary Open click, the new panel requests its connection from LuCI using
`postMessage`. Both windows check the other window's reference and exact origin.
The URL fragment carries only the LuCI origin, is removed before application
startup, and contains no credential. After receiving the connection, the panel
clears its opener and initializes its native saved connection. The secret is
stored in the browser as each dashboard normally stores its connections; it is
never embedded in firmware HTML or appended to an HTTP query string by this
handoff. Missing secrets and failed handoffs produce visible errors.

The pinned versions have different storage contracts:

| Panel | Revision | Native connection state |
| --- | --- | --- |
| MetaCubeXD 1.273.1 | `28a9589f6239bbafc24e87bbf5e5b4997fe42e59` | `endpointList` with `id/url/secret`, raw `selectedEndpoint` |
| Zashboard | `v3.29.1` | `setup/api-list` with `uuid/type/protocol/host/port/password`, raw `setup/active-uuid` |
| Yacd-meta | `4a759007e8887da47d599f88274faa9810feadcc` | `yacd.metacubex.one` with `clashAPIConfigs` and `selectedClashAPIConfigIndex` |
| Razord-meta | `197d540ef7c0a4842b812e2af86d1c2d76233be3` | `externalControllers` with `hostname/port/protocol/secret` |

These contracts were read from the checksum-locked distribution bundles. Check
the initializer and routing code again before changing `assets.lock.json`.
`prepare.py` verifies the archive checksums, then replaces each single module
entry with a startup gate. The module entry count is asserted so an upstream
HTML change cannot silently omit the gate.

## WebSocket authentication

Mihomo 1.19.33 normally accepts browser WebSocket credentials only through a
`token` query parameter. The companion patch at
`build-support/101-dashboard-header-auth.patch` adds an authenticated
`Sec-WebSocket-Protocol: mihomo.auth.<base64url-token>` request header. The core
still accepts its existing bearer header and WebSocket query authentication.

The validated VM feed commit was `32fe4846f52f1fad220fc4beea352752da398590`.
Fresh builds use its public parent `c9525e69126d38eb9f117f2448a58678aa4eec7c`
and the repository-owned `build-support/feed-patches/helloworld.patch`, applied
by `build-support/prepare-feeds.py`. This restores the same Mihomo package
recipe and core patch, release 3, without relying on an unpublished commit.
The dashboard package and patched core must ship together.

The startup adapter moves WebSocket tokens into this header only for a
controller handed off by LuCI. Static panel launches with Nikki disabled retain
their ordinary initialization and external backend behavior.

## Verification

`node tests/connection.cjs` checks concrete domain, IPv4, IPv6 and custom-port
addresses, plus all four inactive Nikki links. Passing the old `overview.js` as
its argument reproduces the wildcard-address failure.

`tests/boot.py` and `tests/browser.mjs` are integration fixtures for the existing
builder. Run the boot fixture inside a `bwrap --unshare-all` network namespace,
with a writable audit directory mounted at `/tmp/agc-test` and the firmware raw
image read-only. QEMU writes only a qcow2 clone and copied UEFI variables. Its
local test ports expose only the disposable guest within that namespace.

The guest uses a synthetic password, synthetic Nikki key, two test rules and a
select group. LuCI is reached through its native uhttpd port 8080. The fixture
stops the clone's firewall, assigns a temporary address to its QEMU NIC and launches the packaged
Mihomo binary with Nikki's safe-path environment. No physical router participates.
The fixture writes the test NIC into the clone's UCI network configuration, keeps
its loopback up, and stops VPN and cron services. QEMU's serial output continues
to be collected while Chromium runs.
The address-only baseline changes only the clone's generated link hostname so
that authentication failures can be measured independently of the wildcard bug.

Each panel starts in a new browser context, logs in to real LuCI, clicks its Open
link, then reads its proxies and rules views. Reports retain only panel names,
test targets, status codes, rule types and selected policies. The fixed phase
also checks missing/wrong/correct bearer keys, WebSocket header authentication,
unchanged selection, and the absence of keys in browser request URLs.

Before the isolated run, execute `tests/record-external.py` with the output path
`AUDIT/external-responses.json`. It records the public
GitHub updater endpoints used by the pinned applications. The browser fixture
replays only those exact external URLs and rejects any unrecorded updater URL or
Nikki credential sent to that service. Core API requests go to the guest's actual
Mihomo process. Preserve the recorded file with the test reports.

The 2026-12-02 AGC candidate passed all four fresh-context LuCI launch tests:
`/proxies` and `/rules` returned 200, both test rules were read, mode stayed
`rule`, and the test group's selection stayed `DIRECT`. Each panel's missing and
wrong key checks returned 401. The same new-context baseline against the previous
image attempted the browser's `127.0.0.1:9090` and did not authenticate.

The release image's signature, gzip container, read-only filesystem check and
12 dashboard/core file hashes passed. Physical-router installation, authentication
with its real secret, and live domain/IPv6 browser connections were not run.
Domain and IPv6 URL generation are covered by the address regression cases.

The portable boot fixture accepts `PHASE RAW_IMAGE AUDIT QEMU_ROOT` arguments.
`QEMU_ROOT=/` uses system QEMU/OVMF; the historical builder used an extracted
QEMU root. Set up `AUDIT` using the build-support instructions. Host paths and
browser dependencies are test inputs, not firmware dependencies.
