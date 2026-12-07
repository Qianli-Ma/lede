#!/usr/bin/env python3
"""Prepare locked feed inputs and verify the installed Mihomo package owner."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['apply', 'install', 'check'])
    args = parser.parse_args()
    top = Path(__file__).resolve().parents[1]
    lock = json.loads((top / 'build-support/feeds.lock.json').read_text())
    effective = top / 'feeds.conf'
    if not effective.is_file():
        raise RuntimeError('Copy build-support/feeds.conf.lock to feeds.conf before preparing this build')
    pins = {}
    for line in effective.read_text().splitlines():
        if line.startswith('src-git '):
            _, name, ref = line.split()
            pins[name] = ref
    if pins != {name: item['url'] + '^' + item['commit'] for name, item in lock['feeds'].items()}:
        raise RuntimeError('feeds.conf differs from build-support/feeds.lock.json')

    # Check every feed before the first write; apply only to pristine pinned inputs.
    for name, item in lock['feeds'].items():
        repo = top / 'feeds' / name
        if git(repo, 'rev-parse', 'HEAD').strip() != item['commit']:
            raise RuntimeError(name + ': checkout differs from the public commit lock')
        if git(repo, 'diff', '--name-only', '--diff-filter=U'):
            raise RuntimeError(name + ': unresolved feed conflicts')
        if args.action == 'apply':
            if git(repo, 'status', '--porcelain', '--untracked-files=all'):
                raise RuntimeError(name + ': feed is not pristine; use check for prepared feeds')
            if 'patch' in item:
                patch = top / item['patch']
                if sha(patch) != item['patch_sha256']:
                    raise RuntimeError(name + ': patch checksum differs from lock')
                subprocess.run(['git', '-C', str(repo), 'apply', '--check', str(patch)], check=True)
            for rel, record in item['overlays'].items():
                source = top / 'build-support/feed-overrides' / name / rel
                if sha(source) != record['sha256'] or (repo / rel).exists():
                    raise RuntimeError(name + ': overlay source drift or destination exists: ' + rel)

    if args.action == 'apply':
        for name, item in lock['feeds'].items():
            repo = top / 'feeds' / name
            if 'patch' in item:
                subprocess.run(['git', '-C', str(repo), 'apply', str(top / item['patch'])], check=True)
            for rel, record in item['overlays'].items():
                target = repo / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(top / 'build-support/feed-overrides' / name / rel, target)
                target.chmod(record['mode'])
        prepare_python(top)

    verify_sources(top, lock)
    if args.action == 'install':
        install_packages(top)
    if args.action in ('install', 'check'):
        verify_mihomo_owner(top)
        verify_compatibility_owners(top)
        print('Locked feeds verified; Mihomo is installed from patched helloworld.')
    else:
        print('Locked feeds prepared; run install before checking the package owner.')


def verify_sources(top, lock):
    for name, item in lock['feeds'].items():
        repo = top / 'feeds' / name
        expected = dict(item['modified_files'])
        expected.update({rel: record['sha256'] for rel, record in item['overlays'].items()})
        actual = set(git(repo, 'diff', '--name-only', 'HEAD').splitlines())
        actual.update(git(repo, 'ls-files', '--others', '--exclude-standard').splitlines())
        if actual != set(expected):
            raise RuntimeError(name + ': unexpected modified paths: ' + repr(sorted(actual ^ set(expected))))
        for rel, digest in expected.items():
            if sha(repo / rel) != digest:
                raise RuntimeError(name + ': modified source differs from lock: ' + rel)
        for rel, record in item['overlays'].items():
            if (repo / rel).stat().st_mode & 0o777 != record['mode']:
                raise RuntimeError(name + ': overlay mode differs from lock: ' + rel)
    if not (top / 'build-support/python-compat/distutils/command/build.py').is_file():
        raise RuntimeError('Missing host setuptools compatibility link; run apply first')


def install_packages(top):
    # apply adds package recipes after the initial feed indexes were generated.
    subprocess.run(['./scripts/feeds', 'update', '-i', '-a'], cwd=top, check=True)
    subprocess.run(['./scripts/feeds', 'install', '-a'], cwd=top, check=True)
    expected = top / 'package/feeds/helloworld/mihomo'
    links = list((top / 'package/feeds').glob('*/mihomo'))
    # The packages feed also contains Mihomo and wins a bare install -a.
    # Remove only its stale package link before selecting the patched recipe.
    if links and links != [expected]:
        subprocess.run(['./scripts/feeds', 'uninstall', 'mihomo'], cwd=top, check=True)
    subprocess.run(['./scripts/feeds', 'install', '-p', 'helloworld', 'mihomo'], cwd=top, check=True)


def verify_mihomo_owner(top):
    expected = top / 'package/feeds/helloworld/mihomo'
    links = list((top / 'package/feeds').glob('*/mihomo'))
    if links != [expected] or expected.resolve() != top / 'feeds/helloworld/mihomo':
        raise RuntimeError('Mihomo must use patched helloworld; run prepare-feeds.py install. '
                           'Installed links: ' + repr([str(path.relative_to(top)) for path in links]))


def verify_compatibility_owners(top):
    sources = {
        'luci-app-msd_lite': ('luci', 'applications/luci-app-msd_lite'),
        'luci-app-turboacc': ('luci', 'applications/luci-app-turboacc'),
        'luci-mod-network': ('luci', 'modules/luci-mod-network'),
        'hwdata': ('packages', 'utils/hwdata'),
    }
    for package, (feed, source) in sources.items():
        expected = top / 'package/feeds' / feed / package
        links = list((top / 'package/feeds').glob('*/' + package))
        if links != [expected] or expected.resolve() != top / 'feeds' / feed / source:
            raise RuntimeError(package + ': prepared compatibility source is not installed; '
                               'run prepare-feeds.py install')


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_python(top):
    import setuptools
    source = Path(setuptools.__file__).resolve().parent / '_distutils'
    if not (source / 'command/build.py').is_file():
        raise RuntimeError('Install host python3-setuptools with its _distutils package')
    target = top / 'build-support/python-compat/distutils'
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() and target.resolve() == source:
        return
    if target.exists() or target.is_symlink():
        raise RuntimeError('Unexpected existing Python compatibility path: ' + str(target))
    target.symlink_to(source, target_is_directory=True)


if __name__ == '__main__':
    main()
