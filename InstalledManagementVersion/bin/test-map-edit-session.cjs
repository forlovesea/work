const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(require('node:path').join(__dirname, '../public/assets/app.js'), 'utf8');
function extract(name) {
    const start = source.indexOf(`function ${name}(`);
    const end = source.indexOf('\nfunction ', start + 1);
    return source.slice(start, end);
}
async function main() {
    let requests = 0;
    let now = 100000;
    const context = vm.createContext({
        Date: { now: () => now }, Element: class {},
        document: { hidden: false, addEventListener() {} }, window: { addEventListener() {} },
        loginPanel: { hidden: true }, sessionExtensionPending: false,
        lastSessionActivityRequest: 0, extendSession: () => { requests++; },
    });
    vm.runInContext(extract('handleSessionActivity').split('const visitDateInput')[0], context);
    context.handleSessionActivity({ isTrusted: true });
    context.handleSessionActivity({ isTrusted: true });
    assert.equal(requests, 1);
    now += 30000;
    context.handleSessionActivity({ isTrusted: true });
    assert.equal(requests, 2);
    now += 30000;
    context.document.hidden = true;
    context.handleSessionActivity({ isTrusted: true });
    context.document.hidden = false;
    context.loginPanel.hidden = false;
    context.handleSessionActivity({ isTrusted: true });
    context.loginPanel.hidden = true;
    context.handleSessionActivity({ isTrusted: false });
    assert.equal(requests, 2);
    let edited;
    let choices;
    let error;
    Object.assign(context, {
        authenticatedFetch: async () => ({ ok: true, json: async () => ({ records: [{ id: 1 }, { id: 2 }] }) }),
        startEditingRecord: record => { edited = record.id; },
        chooseLocationMatch: async (matches, editOnly) => { choices = matches; assert.equal(editOnly, true); return { action: 'edit', record: matches[1].record }; },
        window: { alert: message => { error = message; } },
    });
    vm.runInContext('async ' + extract('editModuleMapSite'), context);
    const button = {};
    await context.editModuleMapSite({ recordIds: [1] }, button);
    assert.equal(edited, 1);
    assert.equal(button.disabled, false);
    await context.editModuleMapSite({ recordIds: [1, 2] }, button);
    assert.equal(choices.length, 2);
    assert.equal(edited, 2);
    await context.editModuleMapSite({ recordIds: [3] }, button);
    assert.match(error, /삭제/);
    assert.equal(button.disabled, false);
    console.log('PASS: activity throttling, hidden/logged-out/synthetic events, direct edit, multiple records and deleted record');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
