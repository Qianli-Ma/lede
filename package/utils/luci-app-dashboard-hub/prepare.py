from pathlib import Path
import argparse,hashlib,json,re,shutil,zipfile
p=argparse.ArgumentParser();p.add_argument('--cache',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
lock=json.loads((Path(__file__).parent/'assets.lock.json').read_text())
root=a.output/'usr/share/dashboard-hub';root.mkdir(parents=True,exist_ok=True)
versions=root/'versions';versions.mkdir(exist_ok=True)
for name,item in lock.items():
 archive=a.cache/item['file'];assert hashlib.sha256(archive.read_bytes()).hexdigest()==item['sha256'],name+' archive checksum mismatch'
 dest=root/name
 with zipfile.ZipFile(archive) as z:
  assert sum(i.file_size for i in z.infolist())<100*1024*1024
  indexes=[i for i in z.infolist() if i.filename.endswith('/index.html')];assert len(indexes)==1
  prefix=indexes[0].filename.removesuffix('index.html')
  for i in z.infolist():
   path=Path(i.filename);assert not path.is_absolute() and '..' not in path.parts
   assert (i.external_attr>>16)&0o170000!=0o120000
   if not i.filename.startswith(prefix) or i.is_dir():continue
   out=dest/i.filename[len(prefix):];out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(z.read(i));out.chmod(0o644)
 (versions/(name+'.json')).write_text(json.dumps(item,indent=2)+'\n')
 # Start the pinned application only after LuCI's authenticated handoff completes.
 index=dest/'index.html'
 html=index.read_text()
 entry=re.compile(r'<script\b(?=[^>]*\btype="module")(?=[^>]*\bsrc="([^"]+)")[^>]*></script>')
 def bootstrap(match):
  return '<script type="module">import { start } from "../handoff.js"; await start('+json.dumps(name)+', () => import('+json.dumps(match[1])+'));</script>'
 html,count=entry.subn(bootstrap,html)
 assert count==1,name+' must have one module entry'
 index.write_text(html)
shutil.copyfile(Path(__file__).parent/'handoff.js',root/'handoff.js')
(root/'handoff.js').chmod(0o644)
for p in a.output.rglob('*'):
 if p.is_dir():p.chmod(0o755)
root.joinpath('index.html').write_text('<!doctype html><meta charset="utf-8"><title>MetaCubeXD</title><script>location.replace("./metacubexd/"+location.search+location.hash)</script><a href="metacubexd/">MetaCubeXD</a>')
(root/'dashboards').mkdir(exist_ok=True)
(root/'dashboards/index.html').write_text('<!doctype html><meta charset="utf-8"><title>代理面板</title><h1>代理面板</h1><p>四个面板共用同一控制接口与策略。AGC 若仍运行 SSR Plus，只能连接其他兼容后端。</p>'+''.join('<p><a href="../'+n+'/">'+n+'</a></p>' for n in lock))
print('Prepared four checksum-pinned dashboards')
