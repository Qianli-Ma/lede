"""Extract a native image or AGC release and compare its dashboard files to the build."""
from pathlib import Path
import hashlib, json, os, re, struct, subprocess, sys

top = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(top))
from firmware_gzip import payload_chunks, verify_container

candidate, output = map(Path, sys.argv[1:3])
os.umask(0o077)
output.mkdir(parents=True)
if candidate.is_dir():
    state = json.loads((candidate/'status.json').read_text())
    assert state['state'] == 'succeeded'
    image = Path(state['sites']['agc']['image'])
    manifest_path = candidate/'agc/packages.manifest'
elif candidate.is_file():
    image = candidate
    manifests = list(image.parent.glob('*.manifest'))
    assert len(manifests) == 1, 'Expected one native target manifest beside the image'
    manifest_path = manifests[0]
else:
    raise FileNotFoundError(candidate)
tools = top/'staging_dir/host/bin'
report = verify_container(image, tools, top/'key-build.pub', output/'format')
chunks = iter(payload_chunks(image))
first = bytearray()
while len(first) < 1024*1024:
    first.extend(next(chunks))
assert first[512:520] == b'EFI PART'
lba = struct.unpack_from('<Q', first, 512+72)[0]
count, size = struct.unpack_from('<II', first, 512+80)
entry = first[lba*512+size:lba*512+2*size]
assert len(entry) == size and entry[:16] != bytes(16)
start, end = struct.unpack_from('<QQ', entry, 32)
offset, length = start*512, (end-start+1)*512
total = 0
with (output/'firmware.raw').open('w+b') as raw, (output/'root.ext4').open('w+b') as root:
    chunk = bytes(first)
    while chunk:
        if chunk.count(b'\0') != len(chunk):
            raw.seek(total);raw.write(chunk)
        low, high = max(total, offset), min(total+len(chunk), offset+length)
        if low < high:
            piece = chunk[low-total:high-total]
            if piece.count(b'\0') != len(piece):
                root.seek(low-offset);root.write(piece)
        total += len(chunk)
        chunk = next(chunks, b'')
    assert total >= offset+length
    raw.truncate(total);root.truncate(length)

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def debug(command):
    result = subprocess.run([str(tools/'debugfs'), '-R', command, str(output/'root.ext4')], capture_output=True, check=True)
    return result.stdout

pkg = top/'build_dir/target-x86_64_musl/luci-app-dashboard-hub-2026.10.25/.pkgdir/luci-app-dashboard-hub'
files = [
    'www/luci-static/resources/view/dashboard-hub/overview.js',
    'www/luci-static/resources/dashboard-hub/connection.js',
    'usr/share/dashboard-hub/handoff.js',
]
for panel in ['metacubexd', 'zashboard', 'yacd', 'razord']:
    files += [f'usr/share/dashboard-hub/{panel}/index.html', f'usr/share/dashboard-hub/versions/{panel}.json']
hashes = {}
for rel in files:
    value = hashlib.sha256(debug('cat /'+rel)).hexdigest()
    assert value == sha(pkg/rel), rel+' differs from built package'
    hashes[rel] = value
    if rel.endswith('/index.html'):
        assert b'await start(' in debug('cat /'+rel), rel+' missing startup gate'
core_rel = 'usr/libexec/mihomo'
core = top/'build_dir/target-x86_64_musl/mihomo-1.19.33/.pkgdir/mihomo'/core_rel
hashes[core_rel] = hashlib.sha256(debug('cat /'+core_rel)).hexdigest()
assert hashes[core_rel] == sha(core), 'Core differs from patched package'
assert re.search(rb'Mode:\s+0644\b', debug('stat /usr/share/dashboard-hub/handoff.js'))
fscheck = subprocess.run([str(tools/'e2fsck'), '-fn', str(output/'root.ext4')], capture_output=True, text=True)
(output/'e2fsck.log').write_text(fscheck.stdout+fscheck.stderr)
assert fscheck.returncode == 0, 'Filesystem check failed'
manifest = manifest_path.read_text()
assert 'luci-app-dashboard-hub - 2026.10.25-5\n' in manifest
assert 'mihomo - 1.19.33-3\n' in manifest
result = {'result':'passed', 'image':str(image), 'sha256':sha(image), 'format':report, 'rootfs_file_hashes':hashes}
(output/'rootfs-validation.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({'result':'passed', 'image':str(image), 'sha256':result['sha256'], 'verified_files':len(hashes)}))
