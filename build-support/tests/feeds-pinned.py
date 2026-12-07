#!/usr/bin/env python3
"""Exercise native pinned-feed checkout against a real local Git server."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


def git(directory, *args, input=None):
    return subprocess.check_output(['git', '-C', str(directory), *args],
                                   input=input, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--feeds-script', type=Path)
    args = parser.parse_args()
    top = Path(__file__).resolve().parents[2]
    script = args.feeds_script or top / 'scripts/feeds'
    with tempfile.TemporaryDirectory(prefix='feeds-pinned-') as temporary:
        base = Path(temporary)
        remote = base / 'remote.git'
        subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True)
        git(remote, 'config', 'uploadpack.hideRefs', 'refs/hidden')
        git(remote, 'config', 'uploadpack.allowAnySHA1InWant', 'true')
        tree = git(remote, 'mktree', input='')

        def commit(message, *parents):
            return git(remote, '-c', 'user.name=Feed fixture', '-c',
                       'user.email=feed-fixture@example.invalid', 'commit-tree',
                       tree, *parents, input=message + '\n')

        parent = commit('Pinned history parent')
        pinned = commit('Unadvertised pinned commit', '-p', parent)
        tip = commit('Unrelated advertised tip')
        git(remote, 'update-ref', 'refs/heads/master', tip)
        git(remote, 'symbolic-ref', 'HEAD', 'refs/heads/master')
        git(remote, 'update-ref', 'refs/hidden/pinned', pinned)
        work = base / 'lede'
        subprocess.run(['git', 'clone', '-q', '--shared', str(top), str(work)], check=True)
        shutil.copyfile(script, work / 'scripts/feeds')
        (work / 'feeds.conf').write_text(
            f'src-git shallow {remote.as_uri()}^{pinned}\n'
            f'src-git-full full {remote.as_uri()}^{pinned}\n')
        result = subprocess.run(['./scripts/feeds', 'update', '-a'], cwd=work,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if result.returncode:
            errors = [line for line in result.stdout.splitlines()
                      if 'fatal:' in line or 'failed' in line]
            raise RuntimeError('Native feed update failed: ' + '\n'.join(errors))
        for name, shallow, count in [('shallow', 'true', '1'), ('full', 'false', '2')]:
            feed = work / 'feeds' / name
            assert git(feed, 'rev-parse', 'HEAD') == pinned, name
            assert git(feed, 'rev-parse', '--is-shallow-repository') == shallow, name
            assert git(feed, 'rev-list', '--count', 'HEAD') == count, name
        print('Passed: unadvertised SHA fetched; src-git is shallow and src-git-full retains history')


if __name__ == '__main__':
    main()
