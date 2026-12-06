"""Stream OpenWrt gzip payloads while retaining bounded fwtool trailers."""
import json
import os
import subprocess
import zlib


def payload_chunks(path, trailer_sink=None):
    decoder = zlib.decompressobj(31)
    with path.open('rb') as source:
        while True:
            pending = source.read(65536)
            if not pending:
                raise ValueError('Truncated gzip payload')
            while pending:
                block = decoder.decompress(pending, 1024 * 1024)
                pending = decoder.unconsumed_tail
                if block:
                    yield block
                if decoder.eof:
                    trailer = decoder.unused_data + source.read(1024 * 1024 + 1)
                    if len(trailer) >= 1024 * 1024:
                        raise ValueError('Firmware trailer exceeds expected bound')
                    if trailer_sink is not None:
                        trailer_sink.append(trailer)
                    return


def verify_container(path, tools, public_key, output):
    trailers = []
    for _ in payload_chunks(path, trailers):
        pass
    report = {'gzip_crc_valid': True, 'metadata_trailer_bytes': len(trailers[0]), 'signature_verified': False}
    if not trailers[0]:
        return report
    output.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['PATH'] = str(tools) + ':' + env.get('PATH', '')
    metadata = output / 'firmware-metadata.json'
    meta = subprocess.run([str(tools / 'fwtool'), '-i', str(metadata), str(path)], capture_output=True, env=env)
    signature = output / 'firmware-signature.ucert'
    unsigned = output / 'unsigned-image.gz'
    with unsigned.open('wb') as target:
        sig = subprocess.run([str(tools / 'fwtool'), '-s', str(signature), '-T', str(path)], stdout=target, stderr=subprocess.PIPE, env=env)
    if sig.returncode != 0 and meta.returncode != 0:
        raise ValueError('Unrecognized appended firmware data')
    if meta.returncode == 0:
        report['firmware_metadata'] = json.loads(metadata.read_text())
    if sig.returncode == 0:
        checked = subprocess.run([str(tools / 'ucert'), '-V', '-c', str(signature), '-m', str(unsigned), '-p', str(public_key)], capture_output=True, env=env)
        if checked.returncode:
            raise ValueError('Firmware signature verification failed: ' + checked.stderr.decode(errors='replace')[:1000])
        report['signature_verified'] = True
    unsigned.unlink(missing_ok=True)
    (output / 'format-validation.json').write_text(json.dumps(report, indent=2) + '\n')
    return report
