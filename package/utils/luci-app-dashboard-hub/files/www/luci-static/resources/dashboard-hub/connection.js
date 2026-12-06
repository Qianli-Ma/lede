'use strict';
'require baseclass';

return baseclass.extend({
 controllerURL: function(listen, hostname) {
  var url = new URL('http://' + (listen || '0.0.0.0:9090'));
  if (url.hostname === '0.0.0.0' || url.hostname === '[::]')
   url.hostname = hostname;
  return url.origin;
 },

 open: function(href, secret, onError) {
  if (typeof secret !== 'string' || !secret.length) {
   onError('Nikki API 密钥未配置；请先在 Nikki 中确认当前控制接口密钥。');
   return;
  }
  var target = new URL(href);
  target.hash = 'dashboard-hub=' + encodeURIComponent(window.location.origin);
  var popup;
  var timer = window.setTimeout(function() {
   window.removeEventListener('message', receive);
   onError('面板未完成连接交接，请确认控制接口和静态面板可访问。');
  }, 15000);
  function receive(event) {
   if (event.source !== popup || event.origin !== target.origin ||
       !event.data || event.data.type !== 'dashboard-hub-ready') return;
   window.clearTimeout(timer);
   window.removeEventListener('message', receive);
   popup.postMessage({ type: 'dashboard-hub-connection', controller: target.origin, secret: secret }, target.origin);
  }
  window.addEventListener('message', receive);
  popup = window.open(target.href, '_blank');
  if (!popup) {
   window.clearTimeout(timer);
   window.removeEventListener('message', receive);
   onError('浏览器阻止了新窗口，请允许此 LuCI 页面打开面板。');
  }
 }
});
