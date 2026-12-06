#!/usr/bin/env python3
"""Materialize a hash-pinned, deterministic APK dependency source cache (no installation)."""
from pathlib import Path
import argparse,hashlib,os,shutil,subprocess,tarfile,tempfile,urllib.request
COMMIT='b5a31c0d865342ad80be10d68f1bb3d3ad9b0866'
SNAPSHOT_SHA='598056e338fa96af030b0f6f2127cc7df151e6f078b0e44a5cae95cc4bba1f79'
ARCHIVE_SHA='ab1253f628f5f5134a61082bae484241a9a87cd65915b60dd2ea6f40e98eb933'
URL=f'https://gitlab.alpinelinux.org/alpine/apk-tools/-/archive/{COMMIT}/apk-tools-{COMMIT}.tar.gz'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def materialize(top,snapshot=None):
 dest=top/'dl/apk-3.0.5.tar.xz'
 body=(top/'package/system/apk/Makefile').read_text()
 require('PKG_MIRROR_HASH:='+ARCHIVE_SHA in body and 'PKG_SOURCE_VERSION:='+COMMIT in body and 'PKG_VERSION=3.0.5' in body,'Apply the exact canonical source hash patch first; source commit/version drift is unsupported')
 if dest.exists() and sha(dest)==ARCHIVE_SHA:return
 (top/'tmp').mkdir(exist_ok=True);dest.parent.mkdir(exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='apk-canonical-',dir=top/'tmp') as d:
  d=Path(d);d.chmod(0o700);src=d/'snapshot.tar.gz'
  if snapshot:shutil.copy2(snapshot,src)
  else:
   with urllib.request.urlopen(URL,timeout=30) as remote,src.open('wb') as f:shutil.copyfileobj(remote,f)
  require(sha(src)==SNAPSHOT_SHA,'Official snapshot hash mismatch')
  root=d/'apk-3.0.5';root.mkdir(mode=0o755)
  with tarfile.open(src) as tar:
   for m in tar:
    require(m.pax_headers.get('comment')==COMMIT,'Snapshot commit metadata mismatch')
    rel=m.name.split('/',1)[1] if '/' in m.name else ''
    require('..' not in Path(rel).parts and not rel.startswith('/') and (m.isdir() or m.isfile() or m.issym()),'Unsafe source archive entry')
    target=root/rel
    if m.isdir():target.mkdir(parents=True,exist_ok=True)
    elif m.issym():
     require(not Path(m.linkname).is_absolute() and (target.parent/m.linkname).resolve().is_relative_to(root.resolve()),'Unsafe source symlink')
     target.symlink_to(m.linkname)
    else:
     target.parent.mkdir(parents=True,exist_ok=True)
     with tar.extractfile(m) as r,target.open('wb') as f:shutil.copyfileobj(r,f)
    if not m.issym():target.chmod(m.mode & ~0o022)
  packed=d/'canonical.tar.xz'
  with packed.open('wb') as f:
   tar=subprocess.Popen(['tar','--numeric-owner','--owner=0','--group=0','--mode=a-s','--sort=name','--mtime=@1772021759','-c','apk-3.0.5'],cwd=d,stdout=subprocess.PIPE)
   try:subprocess.run(['xz','-zc','-7e'],stdin=tar.stdout,stdout=f,check=True)
   finally:tar.stdout.close()
   require(tar.wait()==0,'Source archive creation failed')
  require(sha(packed)==ARCHIVE_SHA,'Canonical source archive hash mismatch')
  temp=dest.with_name(dest.name+'.new');require(not temp.exists(),'Unfinished cache update')
  shutil.copy2(packed,temp);temp.replace(dest)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--top',type=Path,required=True);p.add_argument('--snapshot',type=Path);a=p.parse_args();os.umask(0o022);materialize(a.top.resolve(),a.snapshot);print('Verified canonical APK source cache ready.')
