// Storage contracts are tied to assets.lock.json; check them before updating a panel.
function configure(panel, controller, secret) {
 const url = new URL(controller);
 const id = 'dashboard-hub';
 const read = (key, empty) => {
  const value = localStorage.getItem(key);
  return value === null ? empty : JSON.parse(value);
 };
 switch (panel) {
  case 'metacubexd': {
   const endpoints = read('endpointList', []);
   const existing = endpoints.find(item => item.url === controller);
   const endpoint = { id: existing ? existing.id : id, url: controller, secret };
   localStorage.setItem('endpointList', JSON.stringify([endpoint, ...endpoints.filter(item => item.id !== endpoint.id)]));
   localStorage.setItem('selectedEndpoint', endpoint.id);
   break;
  }
  case 'zashboard': {
   const endpoints = read('setup/api-list', []);
   const existing = endpoints.find(item => item.host === url.hostname && item.port === url.port && !item.secondaryPath);
   const endpoint = { uuid: existing ? existing.uuid : id, type: 'clash', protocol: url.protocol.slice(0, -1), host: url.hostname, port: url.port, password: secret };
   localStorage.setItem('setup/api-list', JSON.stringify([endpoint, ...endpoints.filter(item => item.uuid !== endpoint.uuid)]));
   localStorage.setItem('setup/active-uuid', endpoint.uuid);
   break;
  }
  case 'yacd': {
   const app = read('yacd.metacubex.one', {});
   const endpoints = app.clashAPIConfigs || [];
   app.clashAPIConfigs = [{ baseURL: controller, secret, addedAt: Date.now() }, ...endpoints.filter(item => item.baseURL !== controller)];
   app.selectedClashAPIConfigIndex = 0;
   localStorage.setItem('yacd.metacubex.one', JSON.stringify(app));
   break;
  }
  case 'razord': {
   const endpoints = read('externalControllers', []);
   const endpoint = { hostname: url.hostname, port: url.port, protocol: url.protocol, secret };
   localStorage.setItem('externalControllers', JSON.stringify([endpoint, ...endpoints.filter(item => item.hostname !== endpoint.hostname || item.port !== endpoint.port)]));
   break;
  }
  default: throw new Error('Unknown dashboard: ' + panel);
 }
}

// Mihomo's browser WebSocket API otherwise puts its bearer token in the URL.
// The companion core patch accepts this base64url token in a request header.
function useHeaderAuthentication(controller) {
 const NativeWebSocket = window.WebSocket;
 window.WebSocket = class extends NativeWebSocket {
  constructor(address, protocols) {
   const url = new URL(address, window.location.href);
   const token = url.searchParams.get('token');
   const origin = (url.protocol === 'ws:' ? 'http:' : 'https:') + '//' + url.host;
   if (token && origin === controller) {
    url.searchParams.delete('token');
    const encoded = btoa(String.fromCharCode(...new TextEncoder().encode(token)))
     .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    const offered = protocols === undefined ? [] : typeof protocols === 'string' ? [protocols] : protocols;
    super(url.href, [...offered, 'mihomo.auth.' + encoded]);
   } else {
    super(address, protocols);
   }
  }
 };
}

async function receiveConnection() {
 const marker = '#dashboard-hub=';
 if (!window.location.hash.startsWith(marker)) return null;
 const origin = new URL(decodeURIComponent(window.location.hash.slice(marker.length))).origin;
 const opener = window.opener;
 window.history.replaceState(null, '', window.location.pathname + window.location.search);
 if (!opener) throw new Error('LuCI 连接窗口已关闭，请从代理面板重新打开。');
 return new Promise((resolve, reject) => {
  const timer = window.setTimeout(() => {
   window.removeEventListener('message', receive);
   window.opener = null;
   reject(new Error('未收到 LuCI 连接信息，请从代理面板重新打开。'));
  }, 12000);
  function receive(event) {
   if (event.source !== opener || event.origin !== origin || !event.data ||
       event.data.type !== 'dashboard-hub-connection') return;
   window.clearTimeout(timer);
   window.removeEventListener('message', receive);
   window.opener = null;
   if (event.data.controller !== window.location.origin || typeof event.data.secret !== 'string' || !event.data.secret.length) {
    reject(new Error('LuCI 连接信息无效。'));
    return;
   }
   resolve(event.data);
  }
  window.addEventListener('message', receive);
  opener.postMessage({ type: 'dashboard-hub-ready' }, origin);
 });
}

export async function start(panel, boot) {
 try {
  const connection = await receiveConnection();
  if (connection) {
   configure(panel, connection.controller, connection.secret);
   localStorage.setItem('dashboard-hub/controller', connection.controller);
  }
  const controller = localStorage.getItem('dashboard-hub/controller');
  if (controller) useHeaderAuthentication(controller);
  await boot();
 } catch (error) {
  const message = document.createElement('p');
  message.textContent = '面板启动失败：' + error.message;
  document.body.replaceChildren(message);
  throw error;
 }
}
