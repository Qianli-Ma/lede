"""Run only inside an unshared network namespace, against a disposable image copy."""
from pathlib import Path
import json, os, re, selectors, shlex, shutil, signal, subprocess, sys, time

phase, image, audit_path, qemu_root = sys.argv[1:5]
audit = Path(audit_path).resolve()
folder = Path('/tmp/agc-test') / phase
folder.mkdir(mode=0o700)
qroot = Path(qemu_root).resolve()
subprocess.run(['qemu-img', 'create', '-q', '-f', 'qcow2', '-F', 'raw', '-b', image, str(folder/'disk.qcow2'), '250059350016'], check=True)
shutil.copy2(qroot/'usr/share/OVMF/OVMF_VARS_4M.fd', folder/'vars.fd')
cmd = [str(qroot/'usr/bin/qemu-system-x86_64'), '-machine', 'q35,accel=tcg', '-cpu', 'max', '-m', '3072', '-smp', '4', '-display', 'none', '-vga', 'none', '-monitor', 'none', '-serial', 'stdio', '-net', 'none', '-netdev', 'user,id=lan,restrict=on,net=192.0.2.0/24,ipv6=off,hostfwd=tcp:127.0.0.1:18080-192.0.2.15:8080,hostfwd=tcp:127.0.0.1:19090-192.0.2.15:19090', '-device', 'virtio-net-pci,netdev=lan,romfile=', '-no-reboot', '-L', str(qroot/'usr/share/qemu'), '-drive', 'if=pflash,format=raw,readonly=on,file='+str(qroot/'usr/share/OVMF/OVMF_CODE_4M.fd'), '-drive', 'if=pflash,format=raw,file='+str(folder/'vars.fd'), '-drive', 'file='+str(folder/'disk.qcow2')+',format=qcow2,if=none,id=disk', '-device', 'nvme,drive=disk,serial=DASHBOARD-ISOLATED-TEST']
env = os.environ.copy()
env['LD_LIBRARY_PATH'] = str(qroot/'usr/lib/x86_64-linux-gnu')
env['QEMU_MODULE_DIR'] = str(qroot/'usr/lib/x86_64-linux-gnu/qemu')
core = '''external-controller: '[::]:19090'
secret: dashboard-hub-synthetic-only
external-ui: /usr/share/dashboard-hub
mode: rule
ipv6: false
find-process-mode: off
proxy-groups:
  - name: AGC-TEST
    type: select
    proxies: [DIRECT, REJECT]
rules:
  - DOMAIN,example.test,AGC-TEST
  - MATCH,DIRECT
'''
guest = '''import os,pathlib as p,select,subprocess as s,time,urllib.request as u,urllib.error as ue
def run(*args):s.run(args,check=True,stdout=s.DEVNULL,stderr=s.DEVNULL)
s.run(['/etc/init.d/nikki','stop'],stdout=s.DEVNULL,stderr=s.DEVNULL)
run('/etc/init.d/tailscale','stop')
run('/etc/init.d/zerotier','stop')
run('/etc/init.d/cron','stop')
run('uci','set','network.lan.device=eth0')
run('uci','set','network.lan.ipaddr=192.0.2.15')
run('uci','set','network.lan.netmask=255.255.255.0')
run('uci','commit','network')
run('/etc/init.d/network','restart')
run('/etc/init.d/firewall','stop')
run('ip','link','set','lo','up')
run('ip','address','replace','127.0.0.1/8','dev','lo')
run('ip','address','replace','192.0.2.15/24','dev','eth0')
run('ip','link','set','eth0','up')
s.run(['/bin/passwd','root'],input='DashboardTest2026\\nDashboardTest2026\\n',text=True,check=True,stdout=s.DEVNULL,stderr=s.DEVNULL)
run('uci','set','nikki.config.enabled=1')
run('uci','set','nikki.mixin.api_listen=[::]:19090')
run('uci','set','nikki.mixin.api_secret=dashboard-hub-synthetic-only')
run('uci','commit','nikki')
p.Path('/tmp/dashboard-core').mkdir()
p.Path('/tmp/dashboard-test.yaml').write_text(__CORE_CONFIG__)
corelog=open('/tmp/dashboard-core.log','wb')
process=s.Popen(['/usr/libexec/mihomo','-d','/tmp/dashboard-core','-f','/tmp/dashboard-test.yaml'],env=dict(os.environ,SAFE_PATHS='/usr/share/dashboard-hub'),stdout=s.PIPE,stderr=s.STDOUT,bufsize=0)
run('/etc/init.d/rpcd','restart')
run('/etc/init.d/uhttpd','restart')
time.sleep(3)
captured=b''
deadline=time.monotonic()+120
while b'RESTful API listening at:' not in captured:
 remaining=deadline-time.monotonic()
 if remaining<=0 or not select.select([process.stdout],[],[],remaining)[0]:raise TimeoutError('Test core startup timed out')
 data=os.read(process.stdout.fileno(),65536)
 if not data:raise RuntimeError('Test core exited: '+captured.decode(errors='replace'))
 captured+=data
 corelog.write(data);corelog.flush()
assert process.poll() is None,p.Path('/tmp/dashboard-core.log').read_text()
assert u.urlopen(u.Request('http://127.0.0.1:19090/version',headers={'Authorization':'Bearer dashboard-hub-synthetic-only'}),timeout=10).status==200
print('DASHBOARD_CORE_READY',flush=True)
# An unauthenticated LuCI login form is intentionally returned with HTTP 403.
try:
 response=u.urlopen('http://127.0.0.1:8080/cgi-bin/luci/',timeout=10)
 assert response.status==200
except ue.HTTPError as error:
 assert error.code==403 and b'luci_password' in error.read()
print('DASHBOARD_GUEST_READY',flush=True)
'''.replace('__CORE_CONFIG__', repr(core), 1)
if phase.startswith('baseline-address-only'):
    guest = guest.replace("p.Path('/tmp/dashboard-core').mkdir()", """view=p.Path('/www/luci-static/resources/view/dashboard-hub/overview.js')
view.write_text(view.read_text().replace("var addr = listen && listen !== '0.0.0.0:9090' ? listen : window.location.hostname + ':9090';", "var addr = window.location.hostname + ':19090';"))
p.Path('/tmp/dashboard-core').mkdir()""")
wrapped = "try:\n" + ''.join(' '+line+'\n' for line in guest.splitlines()) + "except BaseException as e:\n import traceback\n traceback.print_exc()\n s.run(['ip','-4','address','show','dev','lo'])\n s.run(['ip','-4','route','get','127.0.0.1'])\n print('PROXY_ENV_KEYS '+repr([key for key in os.environ if 'proxy' in key.lower()]),flush=True)\n print('DASHBOARD_GUEST_ERROR '+repr(e),flush=True)\n"
compile(wrapped, '<guest-setup>', 'exec')
encoded = wrapped.encode().hex()
commands = ['stty -echo', ': > /tmp/dashboard-check.hex']
commands += ['printf %s '+encoded[i:i+256]+' >> /tmp/dashboard-check.hex' for i in range(0, len(encoded), 256)]
commands += ['python3 -c '+shlex.quote("exec(bytes.fromhex(open('/tmp/dashboard-check.hex').read()))")]
with (folder/'console.log').open('wb') as logfile:
 child = subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, bufsize=0)
 sel=selectors.DefaultSelector();sel.register(child.stdout,selectors.EVENT_READ)
 start=time.monotonic();last_enter=0;sent=False;console=b'';client=None;client_deadline=None
 try:
  while child.poll() is None and time.monotonic()-start<600:
   for key,_ in sel.select(timeout=.5):
    data=os.read(key.fd,65536)
    if data:logfile.write(data);logfile.flush();console=(console+data)[-300000:]
   elapsed=time.monotonic()-start
   if elapsed-last_enter>15:
    child.stdin.write(b'\n');child.stdin.flush();last_enter=elapsed
   if elapsed>95 and not sent and re.search(rb'root@OpenWrt:/# ',console):
    for command in commands:
     child.stdin.write((command+'\n').encode());child.stdin.flush();time.sleep(.1)
    sent=True
   if re.search(rb'DASHBOARD_GUEST_ERROR [^\r\n]+[\r\n]',console):raise RuntimeError('Guest setup failed; inspect private console.log')
   if b'SyntaxError:' in console:raise RuntimeError('Guest setup script syntax error; inspect private console.log')
   if b'DASHBOARD_GUEST_READY' in console and client is None:
    testenv=os.environ.copy();testenv['PLAYWRIGHT_BROWSERS_PATH']=str(audit/'browsers')
    client=subprocess.Popen(['node',str(audit/'browser.mjs'),'fixed' if phase=='fixed' else 'baseline',str(folder/'browser-results.json')],env=testenv)
    client_deadline=time.monotonic()+240
   if client is not None:
    code=client.poll()
    if code==0:break
    if code is not None:raise subprocess.CalledProcessError(code,client.args)
    if time.monotonic()>client_deadline:raise TimeoutError('Browser acceptance timed out')
  else:raise RuntimeError('Disposable guest did not become ready')
 finally:
  if client is not None and client.poll() is None:
   client.terminate()
   try:client.wait(timeout=10)
   except subprocess.TimeoutExpired:client.kill();client.wait()
  if child.poll() is None:
   os.killpg(child.pid,signal.SIGTERM)
   try:child.wait(timeout=10)
   except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
  sel.close()
