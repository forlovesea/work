const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
class Element {
    constructor() { this.children = []; this.handlers = {}; this.hidden = true; }
    append(...items) { this.children.push(...items); }
    replaceChildren(...items) { this.children = items; }
    setAttribute(name, value) { this[name] = value; }
    addEventListener(name, handler) { this.handlers[name] = handler; }
}
const elements = new Map();
const element = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
};
const requests = [];
let timer;
const overview = {
    login_count: 2, active_count: 1, login_limit: 30, active_limit: 20,
    connections: [
        { id: 'self', ip: '127.0.0.1', current: true, active: true, is_admin: true, last_active: 1000 },
        { id: 'other', ip: '192.0.2.1', active: false, last_active: 0 },
    ],
    blocked_ips: [{ ip: '192.0.2.2' }],
};
const context = vm.createContext({
    document: { querySelector: element, createElement: () => new Element() },
    window: { confirm: () => true }, loginPanel: { hidden: true },
    setInterval: callback => { timer = callback; }, showLogin: () => {},
    authenticatedFetch: async (url, options = {}) => {
        requests.push([url, options.body ? JSON.parse(options.body) : null]);
        return { ok: true, json: async () => url.endsWith('session') ? { authenticated: true } : overview };
    },
});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname, '../public/assets/connections.js'), 'utf8'), context);
const settle = () => new Promise(resolve => setImmediate(resolve));
(async () => {
    context.setConnectionAdmin(false);
    assert.equal(element('#connectionAdmin').hidden, true);
    assert.equal(requests.length, 0);
    context.setConnectionAdmin(true);
    await settle();
    assert.equal(element('#connectionAdmin').hidden, false);
    assert.match(element('#connectionCounts').textContent, /2 \/ 30/);
    let rows = element('#connectionRows').children;
    assert.equal(rows.length, 3);
    assert.equal(rows[0].children[4].children[0].disabled, true);
    await rows[1].children[3].children[0].handlers.click();
    assert.equal(requests.find(([, body]) => body?.action === 'disconnect_session')[1].id, 'other');
    rows = element('#connectionRows').children;
    let checkbox = rows[1].children[4].children[0];
    checkbox.checked = true;
    await checkbox.handlers.change();
    assert.equal(requests.find(([, body]) => body?.action === 'block_ip')[1].blocked, true);
    rows = element('#connectionRows').children;
    checkbox = rows[2].children[4].children[0];
    checkbox.checked = false;
    await checkbox.handlers.change();
    assert.equal(requests.filter(([, body]) => body?.action === 'block_ip').at(-1)[1].blocked, false);
    context.setConnectionAdmin(false);
    assert.equal(element('#connectionRows').children.length, 0);
    requests.length = 0;
    await timer();
    assert.deepEqual(requests.map(([url]) => url), ['api.php?action=session']);
    console.log('PASS: admin visibility, session counts, self-IP guard, disconnect, block/unblock and passive polling');
})().catch(error => { console.error(error); process.exitCode = 1; });
