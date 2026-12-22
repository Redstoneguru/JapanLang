// Just enough of a DOM to run the page scripts (study.js, deck_editor.js) under node --test.
// Supports simple selectors: tag, .class, #id, [attr] and combinations like button[data-rating],
// plus comma lists. Not a test file itself (no .test.js), so node --test skips it.
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

function parseSelector(one) {
  const tag = (one.match(/^[a-zA-Z]+/) || [""])[0].toUpperCase();
  const ids = [...one.matchAll(/#([\w-]+)/g)].map((m) => m[1]);
  const classes = [...one.matchAll(/\.([\w-]+)/g)].map((m) => m[1]);
  const attrs = [...one.matchAll(/\[([\w-]+)\]/g)].map((m) => m[1]);
  return { tag, ids, classes, attrs };
}

function matchesOne(el, sel) {
  const s = parseSelector(sel.trim());
  if (s.tag && el.tagName !== s.tag) return false;
  if (s.ids.some((id) => el.id !== id)) return false;
  if (s.classes.some((c) => !el.classes.has(c))) return false;
  return s.attrs.every((a) => el.hasAttribute(a));
}

class FakeElement {
  constructor(doc, tagName = "div", props = {}) {
    Object.assign(this, { doc, tagName: tagName.toUpperCase(), children: [], parentNode: null, listeners: {} });
    Object.assign(this, { textContent: "", innerHTML: "", hidden: false, value: "", checked: false });
    Object.assign(this, { defaultChecked: false, dataset: {}, style: {}, attrs: {}, classes: new Set() });
    Object.assign(this, props);
    if (this.id) doc.byId[this.id] = this;
  }

  get classList() {
    const c = this.classes;
    return {
      add: (n) => c.add(n), remove: (n) => c.delete(n), contains: (n) => c.has(n),
      toggle: (n, force) => ((force ?? !c.has(n)) ? c.add(n) : c.delete(n)),
    };
  }

  hasAttribute(name) {
    if (name.startsWith("data-")) return name.slice(5).replace(/-(\w)/g, (_, l) => l.toUpperCase()) in this.dataset;
    return name in this.attrs;
  }

  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }
  removeAttribute(name) { delete this.attrs[name]; }
  matches(sel) { return sel.split(",").some((one) => matchesOne(this, one)); }
  closest(sel) { return this.matches(sel) ? this : this.parentNode && this.parentNode.closest ? this.parentNode.closest(sel) : null; }
  focus() { this.doc.activeElement = this; }

  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }

  dispatch(type, extra = {}) {
    const event = { type, target: this, defaultPrevented: false, stopped: false, ...extra };
    event.preventDefault = () => { event.defaultPrevented = true; };
    event.stopImmediatePropagation = () => { event.stopped = true; };
    for (let el = this; el && !event.stopped; el = el.parentNode) {
      for (const fn of el.listeners[type] || []) if (!event.stopped) fn(event);
    }
    return event;
  }

  click() { return this.dispatch("click"); }

  append(...kids) { kids.forEach((k) => this.appendChild(k)); }

  appendChild(kid) {
    kid.parentNode = this;
    this.children.push(kid);
    return kid;
  }

  remove() {
    if (!this.parentNode) return;
    this.parentNode.children = this.parentNode.children.filter((k) => k !== this);
    this.parentNode = null;
  }

  replaceChildren(...kids) {
    this.children.forEach((k) => { k.parentNode = null; });
    this.children = [];
    this.append(...kids);
  }

  get firstElementChild() { return this.children[0] || null; }
  get lastElementChild() { return this.children[this.children.length - 1] || null; }

  get nextElementSibling() {
    const sibs = this.parentNode ? this.parentNode.children : [];
    return sibs[sibs.indexOf(this) + 1] || null;
  }

  querySelectorAll(sel) {
    return this.children.flatMap((k) => (k.matches(sel) ? [k] : []).concat(k.querySelectorAll(sel)));
  }

  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }

  cloneNode() {
    const { doc, tagName, children, parentNode, listeners, classes, dataset, style, attrs, ...rest } = this;
    const copy = new FakeElement(doc, tagName, { ...rest, id: undefined });
    Object.assign(copy, { classes: new Set(classes), dataset: { ...dataset }, attrs: { ...attrs } });
    children.forEach((k) => copy.appendChild(k.cloneNode()));
    return copy;
  }
}

class FakeDocument {
  constructor() {
    Object.assign(this, { byId: {}, listeners: {}, events: [], cookie: "csrftoken=abc", activeElement: null });
    this.body = this.create("body");
  }

  create(tag, props = {}, kids = []) {
    const el = new FakeElement(this, tag, props);
    (props.className || "").split(" ").filter(Boolean).forEach((c) => el.classes.add(c));
    el.append(...kids);
    return el;
  }

  getElementById(id) { return this.byId[id] || null; }
  createElement(tag) { return this.create(tag); }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }

  dispatchEvent(event) {
    this.events.push(event);
    (this.listeners[event.type] || []).forEach((fn) => fn(event));
  }

  key(key, target = this.activeElement || this.body, extra = {}) {
    const event = { key, target, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...extra };
    (this.listeners.keydown || []).forEach((fn) => fn(event));
    return event;
  }
}

function fakeStorage(values = {}) {
  return { values, getItem: (k) => (k in values ? values[k] : null), setItem(k, v) { values[k] = String(v); } };
}

// A browser-like global scope for running page scripts with vm.
function browserContext(doc, extra = {}) {
  const windowListeners = {};
  const ctx = {
    document: doc, console, performance, Intl, setTimeout, clearTimeout,
    localStorage: fakeStorage(),
    CustomEvent: class { constructor(type, opts = {}) { this.type = type; this.detail = opts.detail; } },
    addEventListener: (type, fn) => (windowListeners[type] ||= []).push(fn),
    fire: (type, event = { type }) => { (windowListeners[type] || []).forEach((fn) => fn(event)); return event; },
    ...extra,
  };
  ctx.window = ctx;
  return vm.createContext(ctx);
}

function runScript(ctx, file) {
  vm.runInContext(fs.readFileSync(path.join(__dirname, "..", file), "utf8"), ctx, { filename: file });
}

// Lets pending promise callbacks run (answers, the session start).
const flush = () => new Promise((resolve) => setImmediate(resolve));

module.exports = { FakeDocument, FakeElement, browserContext, runScript, fakeStorage, flush };
