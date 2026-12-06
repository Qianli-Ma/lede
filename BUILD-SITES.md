# Optional private Home/AGC packaging

Start with the [public locked build](build-support/README.md), which needs no
VM-specific files. `build-both.py` is an additional entrypoint for a host with
separately reviewed private site inputs. It compiles common packages, then
assembles Home and AGC without flashing any device.

Required private inputs, deliberately ignored by Git:

- `site-profiles/home/files`: Home overlay, LAN `10.0.1.1`.
- `site-profiles/agc-r3/files`: AGC overlay, LAN `10.0.2.1`.
- `files/`: original host overlay, restored after packaging.

Never commit these inputs, factory accounts, proxy credentials, SSH/VPN
identities or signing private keys. Retain immutable releases outside Git.
Do not copy one site's DNS/network input to the other site.

After preparing and checking the public feeds and configuration:

```sh
python3 build-support/prepare-feeds.py check
python3 build-both.py --output /absolute/private/new-release --jobs 8
```

The default source is the script's own directory. The output must be new. The
builder locks its invocation, checks pinned feed revisions and site identities,
builds common packages, recreates each site's rootfs, verifies image signatures
and package-manifest equality, and writes per-site hashes.

Do not run other make/build operations concurrently. Normal failures and handled
termination signals restore the original `.config` and `files/`. A hard-killed
run leaves `.dual-package-files.saved` for deliberate recovery.

A public clone supplies the software inputs and package selection. Recreating
the historical configured, signed private image also needs its separately held
overlay and signing key. Isolated tests do not establish live-router acceptance.
