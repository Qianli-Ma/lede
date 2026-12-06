'use strict';
'require view';
'require uci';
'require ui';
'require dashboard-hub.connection as connection';
return view.extend({
 load: function() { return Promise.all(['nikki', 'nginx'].map(function(c) { return uci.load(c).catch(function() { return null; }); })); },
 render: function() {
  var active = uci.get('nikki', 'config', 'enabled') === '1';
  var listen = uci.get('nikki', 'mixin', 'api_listen');
  var controller = connection.controllerURL(listen, window.location.hostname);
  var listeners = uci.get('nginx', 'dashboard_hub', 'listen') || ['10.0.2.1:9092'];
  var hubListen = Array.isArray(listeners) ? listeners[0] : listeners;
  var hubPort = hubListen.split(':').pop();
  var base = active ? controller + '/ui/' : 'http://' + window.location.hostname + ':' + hubPort + '/';
  var panels = [
   ['metacubexd', 'MetaCubeXD', 'Mihomo 官方面板，主题与功能丰富。'],
   ['zashboard', 'Zashboard', '现代界面，连接表、快捷测速与手机 PWA。'],
   ['yacd', 'Yacd-meta', '经典简洁的控制台布局。'],
   ['razord', 'Razord-meta', 'ClashX 风格，节点与日志管理。']
  ];
  return E('div', { 'class': 'cbi-map' }, [
   E('h2', {}, '代理面板'),
   E('p', {}, active ? '四个面板连接同一个 Nikki/Mihomo 核心。切换面板不会切换代理策略。' : '本机当前运行 SSR Plus，没有 Mihomo 控制接口。四个静态面板已安装，可手动连接兼容后端；尚不能管理本机 SSR Plus。'),
   active ? E('p', {}, ['控制接口：', E('code', {}, controller), '；使用现有 Nikki API 密钥。']) : E('p', {}, 'AGC 代理后端尚未迁移。'),
   E('div', { 'style': 'display:flex;flex-wrap:wrap;gap:16px;margin:20px 0' }, panels.map(function(p) {
    return E('div', { 'class': 'cbi-section', 'style': 'flex:1 1 220px;padding:18px;margin:0' }, [
     E('h3', {}, p[1]), E('p', {}, p[2]),
     E('a', { 'class': 'cbi-button cbi-button-apply', 'href': base + p[0] + '/', 'target': '_blank', 'rel': 'noopener noreferrer',
      'click': active ? function(event) {
       event.preventDefault();
       connection.open(base + p[0] + '/', uci.get('nikki', 'mixin', 'api_secret'), function(message) {
        ui.addNotification(null, E('p', {}, message), 'error');
       });
      } : null
     }, '打开 ' + p[1])
    ]);
   })),
   E('p', {}, '只在使用时打开所需面板即可。测速、切换节点和修改策略会作用于同一个核心。'),
   active ? E('p', {}, '默认面板更新目标为 MetaCubeXD。其他面板目录独立保留；Nikki 的 UI Name 与 UI Url 在 LuCI 中管理。') : E('p', {}, '面板文件存放在本机 Web 目录，不运行额外代理核心。')
  ]);
 },
 handleSaveApply: null, handleSave: null, handleReset: null
});
