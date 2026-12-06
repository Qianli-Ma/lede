#!/usr/bin/env python3
"""Build Home and AGC from a single x86/64 LEDE worktree; never flash devices."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import time
from firmware_gzip import verify_container


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def lan_ip(path):
    interface = None
    for line in path.read_text().splitlines():
        words = shlex.split(line, comments=True)
        if words[:1] == ['config']:
            interface = words[2] if len(words) > 2 and words[1] == 'interface' else None
        if interface == 'lan' and words[:2] == ['option', 'ipaddr']:
            return words[2]
    raise RuntimeError(f'Missing static LAN address: {path}')


class Builder:
    def __init__(self, top, output, jobs):
        self.top, self.output, self.jobs = top.resolve(), output.resolve(), jobs
        self.bin = self.top / 'bin/targets/x86/64'
        self.profiles = [('home', 'home', '10.0.1.1'), ('agc', 'agc-r3', '10.0.2.1')]

    def preflight(self):
        config = (self.top / '.config').read_text()
        assert 'CONFIG_TARGET_x86_64=y' in config, 'Only the existing x86/64 target is supported'
        recipe = (self.top / 'package/Makefile').read_text()
        assert 'rm -rf $(TARGET_DIR) $(TARGET_DIR_ORIG)' in recipe, 'Rootfs recreation must be verified'
        assert '$(call prepare_rootfs,$(TARGET_DIR),$(TOPDIR)/files)' in recipe
        for line in (self.top / 'feeds.conf.default').read_text().splitlines():
            words = shlex.split(line, comments=True)
            if not words or words[0] != 'src-git':
                continue
            name, url = words[1:3]
            commit = url.rpartition('^')[2]
            assert re.fullmatch(r'[0-9a-f]{40}', commit), f'{name}: feed must be pinned to a full commit'
            repo = self.top / 'feeds' / name
            current = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
            assert current == commit, f'{name}: checkout differs from pinned commit'
            assert not subprocess.check_output(['git', '-C', str(repo), 'diff', '--name-only', '--diff-filter=U']), f'{name}: unresolved local changes'
        for site, profile, address in self.profiles:
            overlay = self.top / 'site-profiles' / profile / 'files'
            assert lan_ip(overlay / 'etc/config/network') == address, f'{site}: wrong LAN address'
            foreign = 'agc' if site == 'home' else 'home'
            assert not (overlay / f'etc/{foreign}-router-seed').exists(), f'{site}: foreign site seed'
        assert not self.output.exists(), 'Use a new release directory for every invocation'
        assert not (self.top / '.dual-package-files.saved').exists(), 'Previous interrupted run needs recovery'
        assert (self.top / 'files').is_dir() and not (self.top / 'files').is_symlink()
        assert shutil.disk_usage(self.top).free > 12 * 1024**3, 'Less than 12 GiB free'

    def run(self, phase, targets, jobs):
        args = ['make', *targets, f'-j{jobs}', 'V=s']
        with (self.output / f'{phase}.log').open('w') as log:
            proc = subprocess.Popen(args, cwd=self.top, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                while proc.poll() is None:
                    if shutil.disk_usage(self.top).free < 5 * 1024**3:
                        raise RuntimeError('Build stopped: less than 5 GiB free')
                    time.sleep(2)
                if proc.returncode:
                    raise RuntimeError(f'{phase} failed ({proc.returncode}); see {phase}.log')
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()

    def check_root(self, overlay):
        roots = list((self.top / 'build_dir').glob('target-*/root-x86'))
        assert len(roots) == 1, f'Expected one assembled x86 rootfs, found {len(roots)}'
        for rel in ['etc/config/network', 'etc/config/dhcp', 'etc/config/firewall']:
            source = overlay / rel
            if source.is_file():
                target = roots[0] / rel
                assert target.is_file() and sha(source) == sha(target), f'Rootfs does not match site input: {rel}'
        for name in ['home', 'agc']:
            rel = f'etc/{name}-router-seed'
            assert (roots[0] / rel).exists() == (overlay / rel).exists(), f'Unexpected site seed: {rel}'

    def package(self):
        self.preflight()
        self.output.mkdir(mode=0o700, parents=True)
        original = (self.top / '.config').read_bytes()
        (self.output / 'firmware.config').write_bytes(original)
        saved = self.top / '.dual-package-files.saved'
        state = {'state': 'running', 'sites': {}, 'output': str(self.output)}

        def record():
            (self.output / 'status.json').write_text(json.dumps(state, indent=2) + '\n')

        record()
        (self.top / 'files').rename(saved)
        try:
            (self.top / 'files').mkdir()
            self.run('kernel', ['target/linux/compile'], self.jobs)
            self.run('common-packages', [], self.jobs)
            assert (self.top / '.config').read_bytes() == original, 'Common build changed package selection'
            previous_manifest = None
            for site, profile, address in self.profiles:
                overlay = self.top / 'site-profiles' / profile / 'files'
                shutil.rmtree(self.top / 'files')
                shutil.copytree(overlay, self.top / 'files', symlinks=True)
                # Move old final artifacts aside so they cannot pass as a new site's output.
                prior = self.output / 'prior-output' / site
                prior.mkdir(parents=True)
                if self.bin.exists():
                    for path in self.bin.iterdir():
                        if path.is_file() and (path.name.endswith(('.img.gz', '.manifest', '.buildinfo')) or path.name == 'sha256sums'):
                            path.rename(prior / path.name)
                self.run(site + '-rootfs', ['package/install'], 1)
                self.check_root(overlay)
                self.run(site + '-images', ['target/install'], self.jobs)
                assert (self.top / '.config').read_bytes() == original, 'Site build changed common config'
                images = list(self.bin.glob('*ext4-combined-efi.img.gz'))
                manifests = list(self.bin.glob('*.manifest'))
                assert len(images) == len(manifests) == 1, f'{site}: missing or ambiguous fresh outputs'
                format_report = verify_container(images[0], self.top / 'staging_dir/host/bin', self.top / 'key-build.pub', self.output / (site + '-format'))
                manifest = manifests[0].read_bytes()
                if previous_manifest is not None:
                    assert manifest == previous_manifest, 'Home and AGC package manifests differ'
                previous_manifest = manifest
                dest = self.output / site
                dest.mkdir(mode=0o700)
                image = dest / f'{site}-{images[0].name}'
                shutil.copy2(images[0], image)
                shutil.copy2(manifests[0], dest / 'packages.manifest')
                (dest / 'firmware.config').write_bytes(original)
                hashes = {str(p.relative_to(overlay)): sha(p) for p in sorted(overlay.rglob('*')) if p.is_file() and not p.is_symlink()}
                (dest / 'overlay-hashes.json').write_text(json.dumps(hashes, indent=2) + '\n')
                (dest / 'format-validation.json').write_text(json.dumps(format_report, indent=2) + '\n')
                checksums = [f'{sha(p)}  {p.name}' for p in sorted(dest.iterdir()) if p.is_file()]
                (dest / 'SHA256SUMS').write_text('\n'.join(checksums) + '\n')
                state['sites'][site] = {'state': 'packaged', 'image': str(image), 'sha256': sha(image), 'lan_ip': address}
                record()
            state['state'] = 'succeeded'
        except BaseException as error:
            state.update(state='failed', error=str(error))
            raise
        finally:
            if (self.top / 'files').exists():
                shutil.rmtree(self.top / 'files')
            saved.rename(self.top / 'files')
            (self.top / '.config').write_bytes(original)
            state['original_inputs_restored'] = True
            record()
        return state


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--top', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--jobs', type=int, default=min(os.cpu_count() or 1, 8))
    args = parser.parse_args()
    assert args.jobs > 0
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    output = args.output or args.top / 'codex-build/releases' / ('home-agc-' + stamp)
    with (args.top / '.dual-package.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        def interrupted(signum, frame):
            raise KeyboardInterrupt(f'Signal {signum}')
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGHUP, interrupted)
        print(json.dumps(Builder(args.top, output, args.jobs).package(), indent=2))


if __name__ == '__main__':
    main()
