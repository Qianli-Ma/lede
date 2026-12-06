const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.join(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'files/www/luci-static/resources/dashboard-hub/connection.js'), 'utf8');
const connection = new Function('baseclass', source)({ extend: value => value });
for (const [listen, host, expected] of [
 ['[::]:19090', 'router.example', 'http://router.example:19090'],
 ['[0:0:0:0:0:0:0:0]:9091', '10.0.2.1', 'http://10.0.2.1:9091'],
 ['0.0.0.0:29090', '[2001:db8::1]', 'http://[2001:db8::1]:29090'],
 ['[::]:9090', '[2001:db8::2]', 'http://[2001:db8::2]:9090'],
 ['10.0.2.1:9092', 'router.example', 'http://10.0.2.1:9092'],
 ['[2001:db8::3]:9090', '10.0.2.1', 'http://[2001:db8::3]:9090'],
 ['controller.example:9093', '10.0.2.1', 'http://controller.example:9093'],
 [undefined, 'router.example', 'http://router.example:9090'],
]) assert.equal(connection.controllerURL(listen, host), expected);

const overview = fs.readFileSync(process.argv[2] || path.join(root, 'files/www/luci-static/resources/view/dashboard-hub/overview.js'), 'utf8');
const get = (config, section, option) => ({ nikki: { config: { enabled: '0' } }, nginx: { dashboard_hub: { listen: ['10.0.2.1:9092'] } } })[config]?.[section]?.[option];
const window = { location: { hostname: '[2001:db8::1]' } };
const E = (tag, attrs, children) => ({ tag, attrs, children });
const view = new Function('view', 'uci', 'ui', 'connection', 'window', 'E', overview)({ extend: value => value }, { get }, {}, connection, window, E);
const anchors = [];
function visit(node) {
 if (!node || typeof node !== 'object') return;
 if (node.tag === 'a') anchors.push(node);
 if (Array.isArray(node.children)) node.children.forEach(visit);
}
visit(view.render());
assert.equal(anchors.length, 4);
assert.deepEqual(anchors.map(a => a.attrs.href), ['metacubexd', 'zashboard', 'yacd', 'razord'].map(panel => 'http://[2001:db8::1]:9092/' + panel + '/'));
assert(anchors.every(a => !a.attrs.click));
const activeGet = (config, section, option) => config === 'nikki' && section === 'config' && option === 'enabled' ? '1' : config === 'nikki' && option === 'api_listen' ? '[::]:19090' : get(config, section, option);
const activeView = new Function('view', 'uci', 'ui', 'connection', 'window', 'E', overview)({ extend: value => value }, { get: activeGet }, {}, connection, { location: { hostname: 'router.example' } }, E);
anchors.length = 0;
visit(activeView.render());
assert.equal(anchors[0].attrs.href, 'http://router.example:19090/ui/metacubexd/');
console.log('8 controller address cases and all 4 inactive Nikki links passed');
