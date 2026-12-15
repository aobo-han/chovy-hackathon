const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const { JSDOM } = require('jsdom');

const root = path.resolve(__dirname, '..');
const markup = '<img src=x onerror="alert(1)"><svg onload="alert(2)"> & 中文';
const option = '\" autofocus onfocus=\"alert(3)\"><img src=x>选项';

function setup() {
  const dom = new JSDOM(fs.readFileSync(path.join(root, 'index.html'), 'utf8'), {
    url: 'http://localhost/', runScripts: 'outside-only',
  });
  const { window } = dom;
  const state = new Map();
  state.set('contestants', JSON.parse(fs.readFileSync(path.join(root, 'data/battles.json'), 'utf8')).products.slice(0, 4));
  window.ChovyAppState = { get: key => state.get(key), set: (key, value) => state.set(key, value) };
  window.ChovyStorage = { getFaceProfile: () => null, recordSession: () => {} };
  window.ChovyRouter = { navigate: route => state.set('route', route) };
  window.setTimeout = callback => { queueMicrotask(callback); return 1; };
  window.clearTimeout = () => {};
  window.TextDecoder = TextDecoder;
  let calls = 0;
  window.fetch = async (url, init) => {
    assert.equal(url, '/api/arena/stream');
    calls++;
    const request = JSON.parse(init.body);
    const active = request.contestants.filter(item => !request.eliminated_ids.includes(item.id));
    const decision = request.phase === 'finale'
      ? { type: 'champion', product_id: active[0].id }
      : { type: 'eliminate', product_id: active.at(-1).id, exit_line: markup };
    const events = [
      { speaker: 'dm', text: markup },
      { speaker: 'product_a', text: markup },
      { type: 'feedback_prompt', question: markup, options: [option, '普通选项'], context: markup },
      decision,
    ];
    const bytes = new TextEncoder().encode(events.map(event => `data: ${JSON.stringify(event)}\n\n`).join('') + 'data: [DONE]\n\n');
    // Split at byte boundaries to exercise the actual UTF-8 SSE consumer.
    const chunks = [bytes.slice(0, 37), bytes.slice(37)];
    return { ok: true, body: { getReader: () => ({ read: async () => chunks.length
      ? { done: false, value: chunks.shift() } : { done: true } }) } };
  };
  for (const [file, publicName] of [['arena.js', 'ChovyArena'], ['result.js', 'ChovyResult']]) {
    window.eval(fs.readFileSync(path.join(root, 'js', file), 'utf8') + `\nwindow.${publicName} = ${publicName};`);
  }
  return { dom, window, state, calls: () => calls };
}

test('model dialogue, feedback and exit lines stay text across a complete arena', async () => {
  const fixture = setup();
  try {
    await fixture.window.ChovyArena.startArena();
    const document = fixture.window.document;
    assert.equal(fixture.calls(), 3);
    assert.equal(fixture.state.get('route'), '/result');
    assert.equal(fixture.state.get('championQuote'), markup);
    assert.equal(document.querySelector('#chatGroup img, #chatGroup svg'), null);
    assert.ok([...document.querySelectorAll('.dm-message')].some(item => item.textContent === markup));
    assert.ok([...document.querySelectorAll('.product-message')].some(item => item.textContent === markup));
    const button = document.querySelector('.feedback-dim-btn');
    assert.equal(button.textContent, option);
    assert.equal(button.dataset.value, option);
    assert.equal(button.hasAttribute('onfocus'), false);
    button.click();
    assert.equal(fixture.state.get('userSignals')[0].value, option);
  } finally {
    fixture.dom.window.close();
  }
});

test('model quotes and elimination history stay text on the result page', () => {
  const fixture = setup();
  try {
    fixture.state.set('champion', fixture.state.get('contestants')[0]);
    fixture.state.set('championQuote', markup);
    fixture.state.set('roundHistory', [{ round: 1, eliminated_id: 'b004', exit_line: markup }]);
    fixture.window.ChovyResult.showResult();
    const document = fixture.window.document;
    assert.equal(document.querySelector('.share-card-quote').textContent, `"${markup}"`);
    assert.equal(document.querySelector('.recap-winner').textContent, markup);
    assert.equal(document.querySelector('.share-card-quote img, .share-card-quote svg, #recapList img, #recapList svg'), null);
  } finally {
    fixture.dom.window.close();
  }
});
