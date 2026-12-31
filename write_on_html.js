// Injected by write_on_html.py. The interface lives in a shadow DOM, so the page itself is left alone.
(() => {
  const script = document.currentScript;
  const api = new URL(".", script.src).href;
  const loaded = Number(script.dataset.loaded);
  const page = location.pathname, file = script.dataset.file;
  const T = navigator.language.startsWith("ja") ? {
    draft: "未送信", sent: "送信済み", seen: "対応中", done: "完了",
    comment: "コメント", pick: "コメントする", picking: "場所を選んでください", reload: "更新を表示",
    list: (n) => `一覧 ${n}`, send: (n) => `${n}件を送る`, empty: "コメントはまだありません",
    lost: "場所が見つかりません", answered: "返信あり", placeholder: "Ctrl+Enter で追加",
    offline: "サーバーにつながりません", stale: "別のページに替わっています。URL を開き直してください", unsaved: "保存できませんでした。もう一度試してください。",
    add: "追加", cancel: "やめる", reply: "返信", close: "閉じる", finish: "完了", remove: "削除", me: "自分", agent: "エージェント",
  } : {
    draft: "Not sent", sent: "Sent", seen: "In progress", done: "Done",
    comment: "Comment", pick: "Comment", picking: "Pick a spot", reload: "Show update",
    list: (n) => `List ${n}`, send: (n) => `Send ${n}`, empty: "No comments yet",
    lost: "place not found", answered: "replied", placeholder: "Ctrl+Enter to add",
    offline: "Cannot reach the server", stale: "This tab is out of date. Open the URL again", unsaved: "Could not save. Please try again.",
    add: "Add", cancel: "Cancel", reply: "Reply", close: "Close", finish: "Done", remove: "Delete", me: "You", agent: "Agent",
  };

  let threads = [];
  let picking = false;
  let card = null; // the open card {el, id}
  let targets = new Map(); // comment id -> {el, range}
  const pins = new Map();

  // ---- Parts ----
  const h = (tag, props = {}, ...children) => {
    const el = Object.assign(document.createElement(tag), props);
    el.append(...children);
    return el;
  };
  const host = h("div");
  host.style.cssText = "all:initial;position:fixed;inset:0;z-index:2147483647;pointer-events:none";
  const root = host.attachShadow({ mode: "open" });
  const css = new CSSStyleSheet();
  css.replaceSync(`
    * { box-sizing: border-box; }
    :host { --text: #1d2129;
      --line: #d5d9e0; --accent: #2457d6; --bg: #fff; --soft: #f1f3f7; --sub: #596273; }
    @media (prefers-color-scheme: dark) { :host { --text: #e8ebf0;
      --line: #434a57; --accent: #7ea2ff; --bg: #20242c; --soft: #2c323d; --sub: #a5aebd; } }
    .bar, .card, .list, .add, .pin { font: 14px/1.5 system-ui, "Noto Sans JP", sans-serif; color: var(--text); }
    [hidden] { display: none !important; }
    button { font: inherit; color: inherit; background: var(--bg); border: 1px solid var(--line);
      border-radius: 6px; padding: 5px 11px; cursor: pointer; white-space: nowrap; }
    button:hover { background: var(--soft); }
    button.main, button[aria-pressed=true] { background: var(--accent); border-color: var(--accent); color: var(--bg); }
    button:focus-visible, textarea:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
    .bar, .card, .list, .add { position: fixed; pointer-events: auto; }
    .bar { right: 12px; bottom: 12px; display: flex; gap: 6px; padding: 5px; touch-action: none; }
    .bar.left, .list.left { left: 12px; right: auto; }
    .bar.top { top: 12px; bottom: auto; }
    .list.top { top: 64px; bottom: auto; }
    .bar.idle { padding: 0; border-radius: 50%; opacity: .6; }
    .bar.idle:hover, .bar.idle:focus-within { opacity: 1; }
    .bar.idle button { border: 0; border-radius: 50%; }
    .pick { min-width: 32px; height: 32px; padding: 0 8px; }
    .bar, .card, .list { background: var(--bg); border: 1px solid var(--line); border-radius: 10px;
      box-shadow: 0 4px 18px #0003; }
    .card { width: min(320px, calc(100vw - 16px)); padding: 12px; }
    .list { right: 12px; bottom: 64px; width: min(340px, calc(100vw - 32px)); max-height: 60vh;
      overflow: auto; padding: 6px; }
    .item { display: block; width: 100%; text-align: left; white-space: normal; border: 0; padding: 8px; }
    .meta { font-size: 12px; color: var(--sub); }
    .clip { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    .msgs { max-height: 40vh; overflow: auto; }
    .msg { margin-bottom: 10px; white-space: pre-wrap; overflow-wrap: anywhere; }
    textarea { width: 100%; min-height: 68px; resize: vertical; font: inherit; font-size: 16px; color: inherit;
      background: var(--bg); border: 1px solid var(--line); border-radius: 6px; padding: 7px; }
    .row { display: flex; gap: 6px; margin-top: 8px; }
    .row .main { margin-left: auto; }
    .error { color: #c62f2f; font-size: 12px; }
    .pin { position: fixed; left: 0; top: 0; pointer-events: auto; min-width: 26px; height: 26px; padding: 0 6px;
      border-radius: 13px 13px 13px 3px; background: var(--accent); border-color: var(--bg); color: var(--bg);
      font-size: 12px; font-weight: 600; }
    .pin:hover { background: var(--accent); }
    .box { position: fixed; border: 2px solid var(--accent); border-radius: 3px; }
  `);
  root.adoptedStyleSheets = [css];
  const pageCss = new CSSStyleSheet();
  pageCss.replaceSync("::highlight(write-on-html){background-color:#ffd84d88}");
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, pageCss];

  const box = h("div", { className: "box", hidden: true });
  const pickButton = h("button", { className: "pick", onclick: () => setPicking(!picking) });
  const listButton = h("button", { onclick: () => { list.hidden = !list.hidden; renderList(); } });
  const sendButton = h("button", { className: "main", onclick: () => {
    post({ action: "send", shown: Object.fromEntries(threads.filter(unsent).map((t) => [t.id, t.messages.length])) }).catch(fail);
  } });
  const reloadButton = h("button", { textContent: T.reload, hidden: true, onclick: () => location.reload() });
  const error = h("span", { className: "error", hidden: true });
  const bar = h("div", { className: "bar" }, error, reloadButton, pickButton, listButton, sendButton);
  const list = h("div", { className: "list", hidden: true });
  const addButton = h("button", { className: "add main", textContent: T.comment, hidden: true });
  root.append(box, bar, list, addButton);
  document.documentElement.append(host);

  // The bar can be dragged to another corner when it is in the way.
  const moveTo = (corner) => {
    for (const el of [bar, list]) for (const side of ["left", "top"]) el.classList.toggle(side, corner.includes(side));
  };
  try { moveTo(localStorage.getItem("write-on-html:corner") || ""); } catch {}
  let drag = null;
  bar.addEventListener("pointerdown", (e) => { drag = e.button ? null : { x: e.clientX, y: e.clientY, down: true }; });
  addEventListener("pointermove", (e) => {
    if (!drag?.down) return;
    const x = e.clientX - drag.x, y = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(x, y) < 6) return;
    if (!drag.moved) bar.setPointerCapture(e.pointerId);
    drag.moved = true;
    list.hidden = true;
    bar.style.transform = `translate(${x}px, ${y}px)`;
  }, true);
  for (const type of ["pointerup", "pointercancel"]) addEventListener(type, (e) => {
    if (!drag?.down) return;
    drag.down = false;
    bar.style.transform = "";
    if (!drag.moved || type === "pointercancel") return;
    const corner = (e.clientX < innerWidth / 2 ? "left " : "") + (e.clientY < innerHeight / 2 ? "top" : "");
    moveTo(corner);
    try { localStorage.setItem("write-on-html:corner", corner); } catch {}
  }, true);
  bar.addEventListener("click", (e) => { if (drag?.moved) e.stopPropagation(); drag = null; }, true);

  // Keep typing away from the page's own shortcuts.
  for (const type of ["keydown", "keyup", "keypress"]) host.addEventListener(type, (e) => e.stopPropagation());

  // ---- Server ----
  let version = 0;
  const receive = async (response) => {
    const state = response.ok && await response.json();
    // Another project may be using this port now.
    if (response.status === 409 || response.status === 404 || (state && state.file !== file)) throw new Error("stale");
    if (!state) throw new Error(response.status);
    return state;
  };
  const accept = (state) => {
    error.hidden = true;
    reloadButton.hidden = state.newest <= loaded;
    showBar();
    const changed = JSON.stringify(threads) !== JSON.stringify(state.threads);
    threads = state.threads;
    if (changed) render();
    else if (open().some((t) => {
      const target = targets.get(t.id);
      return !target?.el.isConnected || target.range?.collapsed; // the page may have redrawn itself
    })) locate();
  };
  async function post(body) {
    version++;
    const state = await receive(await fetch(api, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ page, file, ...body }),
    }));
    version++;
    accept(state);
  }
  async function poll() {
    const before = version;
    try {
      const state = await receive(await fetch(`${api}state?page=${encodeURIComponent(page)}`));
      if (before === version) accept(state); // drop an answer that crossed with an action
    } catch (e) { fail(e); }
    setTimeout(poll, 2000);
  }
  function fail(e) {
    error.textContent = e?.message === "stale" ? T.stale : T.offline;
    error.hidden = false;
    showBar();
  }

  // ---- Remembering and finding places ----
  const squash = (text, max) => [...(text || "").replace(/\s+/g, " ").trim()].slice(0, max).join(""); // whole characters

  function pageText() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, (n) =>
      /^(SCRIPT|STYLE|NOSCRIPT)$/.test(n.parentElement?.tagName) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT);
    const nodes = [];
    let text = "";
    while (walker.nextNode()) {
      nodes.push({ node: walker.currentNode, start: text.length });
      text += walker.currentNode.data;
    }
    return { text, nodes };
  }

  function selectorOf(el) {
    const parts = [];
    for (let e = el; e && e !== document.documentElement; e = e.parentElement) {
      if (e.id && document.querySelectorAll("#" + CSS.escape(e.id)).length === 1) {
        parts.unshift("#" + CSS.escape(e.id));
        break;
      }
      const same = e.parentElement ? [...e.parentElement.children].filter((c) => c.localName === e.localName) : [e];
      parts.unshift(CSS.escape(e.localName) + (same.length > 1 ? `:nth-of-type(${same.indexOf(e) + 1})` : ""));
    }
    return parts.join(" > ") || "html";
  }

  function describe(el, range, point) {
    const rect = el.getBoundingClientRect();
    const ratio = (v, start, size) => (size ? Math.min(1, Math.max(0, (v - start) / size)) : 0);
    const heading = [...document.querySelectorAll("h1,h2,h3,h4,h5,h6")]
      .filter((x) => x === el || x.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING).pop();
    const anchor = {
      selector: selectorOf(el), tag: el.cloneNode(false).outerHTML.slice(0, 300),
      text: squash(el.innerText ?? el.textContent, 160), heading: squash(heading?.textContent, 100),
      x: ratio(point.x, rect.left, rect.width), y: ratio(point.y, rect.top, rect.height),
      viewport: `${innerWidth}×${innerHeight}`, hash: location.hash,
    };
    if (range) {
      const { text, nodes } = pageText();
      const hit = nodes.filter(({ node }) => range.intersectsNode(node));
      if (hit.length) {
        const first = hit[0], last = hit.at(-1);
        const start = first.start + (first.node === range.startContainer ? range.startOffset : 0);
        const end = last.start + (last.node === range.endContainer ? range.endOffset : last.node.length);
        Object.assign(anchor, { quote: text.slice(start, end), before: text.slice(Math.max(0, start - 40), start),
          after: text.slice(end, end + 40) });
      }
    }
    return anchor;
  }

  function find(anchor, index) {
    let el = null;
    try { el = document.querySelector(anchor.selector); } catch {}
    if (anchor.quote) {
      const { text, nodes } = index();
      const common = (a, b) => { let i = 0; while (i < a.length && a[i] === b[i]) i++; return i; };
      const back = (s) => [...s].reverse().join("");
      let best = -1, bestScore = -1;
      for (let at = text.indexOf(anchor.quote); at >= 0; at = text.indexOf(anchor.quote, at + 1)) {
        const end = at + anchor.quote.length;
        const score = common(back(anchor.before), back(text.slice(Math.max(0, at - 40), at))) +
          common(anchor.after, text.slice(end, end + 40)) +
          (el?.contains(nodes.findLast((n) => n.start <= at).node) ? 0.5 : 0); // same text twice: keep to the element
        if (score > bestScore) [best, bestScore] = [at, score];
      }
      if (best >= 0) {
        const end = best + anchor.quote.length;
        const first = nodes.findLast((n) => n.start <= best), last = nodes.findLast((n) => n.start < end);
        const range = document.createRange();
        range.setStart(first.node, best - first.start);
        range.setEnd(last.node, end - last.start);
        return { el: first.node.parentElement, range };
      }
    }
    const textOf = (e) => squash(e.innerText ?? e.textContent, 160);
    if (anchor.text && !anchor.quote && (!el || textOf(el) !== anchor.text)) {
      // If elements moved, look for the one of the same kind with the same text.
      const name = anchor.tag.match(/^<([^\s>/]+)/)?.[1];
      const same = name ? [...document.getElementsByTagName(name)].filter((e) => textOf(e) === anchor.text) : [];
      if (same.length === 1) el = same[0];
    }
    return el && { el };
  }

  const open = () => threads.filter((t) => t.status !== "done");
  const unsent = (t) => t.status === "draft" || t.messages.some((m) => m.draft);
  const statusOf = (t) => T[unsent(t) ? "draft" : t.status];

  function locate() {
    let cached;
    const index = () => (cached ??= pageText());
    targets = new Map(open().map((t) => [t.id, find(t.anchor, index)]));
    if (window.Highlight) {
      CSS.highlights.set("write-on-html", new Highlight(...[...targets.values()].flatMap((t) => t?.range ?? [])));
    }
  }

  function pointOf(thread) {
    const target = targets.get(thread.id);
    if (!target?.el.isConnected) return null;
    if (target.range) {
      const rect = [...target.range.getClientRects()].at(-1);
      return rect && { x: rect.right, y: rect.top };
    }
    const rect = target.el.getBoundingClientRect();
    if (!rect.width && !rect.height) return null;
    return { x: rect.left + rect.width * thread.anchor.x, y: rect.top + rect.height * thread.anchor.y };
  }

  // ---- Display ----
  // With nothing to show, the bar is one small round button.
  function showBar() {
    const label = picking ? T.picking : T.pick;
    pickButton.textContent = picking ? label : "✎";
    pickButton.title = label;
    pickButton.setAttribute("aria-label", label);
    pickButton.setAttribute("aria-pressed", picking);
    bar.classList.toggle("idle", !picking && !threads.length && reloadButton.hidden && error.hidden);
  }

  function render() {
    locate();
    const drafts = threads.filter(unsent).length;
    listButton.textContent = T.list(open().length);
    listButton.hidden = !threads.length;
    sendButton.textContent = T.send(drafts);
    sendButton.hidden = !drafts;
    for (const pin of pins.values()) pin.remove();
    pins.clear();
    for (const t of open()) {
      const pin = h("button", { className: "pin", textContent: threads.indexOf(t) + 1, onclick: () => showThread(t.id) });
      pin.setAttribute("aria-label", `${T.comment} ${threads.indexOf(t) + 1}`);
      pins.set(t.id, pin);
      root.insertBefore(pin, bar);
    }
    showBar();
    renderList();
    if (card?.id) {
      const thread = threads.find((t) => t.id === card.id);
      if (thread) fillMessages(thread);
      else closeCard();
    }
    place();
  }

  function renderList() {
    if (list.hidden) return;
    const sorted = [...threads].sort((a, b) => (a.status === "done") - (b.status === "done"));
    list.replaceChildren(...sorted.map((t) => {
      const lost = t.status !== "done" && !targets.get(t.id) ? ` · ${T.lost}` : "";
      const answered = t.messages.at(-1).by === "agent" ? ` · ${T.answered}` : "";
      return h("button", { className: "item", onclick: () => {
        list.hidden = true;
        // On pages that switch views by hash, go back to the view the comment was made in.
        const away = t.status !== "done" && !pointOf(t) && t.anchor.hash !== location.hash;
        if (away) location.hash = t.anchor.hash || "";
        setTimeout(() => {
          if (away) locate();
          targets.get(t.id)?.el.scrollIntoView({ block: "center" });
          showThread(t.id);
        }, away ? 100 : 0);
      } }, h("div", { className: "meta", textContent: `${threads.indexOf(t) + 1} · ${statusOf(t)}${answered}${lost}` }),
      h("div", { className: "clip", textContent: t.messages[0].text }));
    }));
    if (!threads.length) list.append(h("div", { className: "item meta", textContent: T.empty }));
  }

  function place() {
    for (const [id, pin] of pins) {
      const at = pointOf(threads.find((t) => t.id === id));
      pin.hidden = !at || at.y < -20 || at.y > innerHeight + 20;
      if (at) {
        const x = Math.min(innerWidth - 28, Math.max(0, at.x));
        pin.style.transform = `translate(${x}px, ${Math.max(0, at.y - 26)}px)`;
      }
    }
  }
  (function follow() {
    if (pins.size) place();
    requestAnimationFrame(follow);
  })();

  function openCard(point, id, ...children) {
    closeCard();
    addButton.hidden = true;
    const el = h("div", { className: "card" }, ...children);
    card = { el, id, point };
    root.append(el);
    fitCard();
    el.querySelector("textarea")?.focus({ preventScroll: true });
  }
  function fitCard() {
    const { el, point } = card;
    const x = Math.min(point.x + 8, innerWidth - el.offsetWidth - 8);
    const y = Math.min(point.y + 8, innerHeight - el.offsetHeight - 72);
    el.style.left = `${Math.max(8, x)}px`;
    el.style.top = `${Math.max(8, y)}px`;
  }
  function closeCard() {
    card?.el.remove();
    card = null;
    box.hidden = true;
  }

  function form(label, submit, ...extra) {
    const input = h("textarea", { placeholder: T.placeholder });
    input.setAttribute("aria-label", T.comment);
    const note = h("div", { className: "error" });
    const button = h("button", { className: "main", textContent: label });
    const run = async () => {
      if (!input.value.trim() || button.disabled) return;
      button.disabled = input.readOnly = true; // nothing typed while saving can get lost
      try {
        await submit(input.value);
        input.value = "";
        note.textContent = "";
      } catch { note.textContent = T.unsaved; }
      button.disabled = input.readOnly = false;
    };
    button.onclick = run;
    input.onkeydown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !e.isComposing) run(); };
    return [input, note, h("div", { className: "row" }, ...extra, button)];
  }

  function compose(el, range, point) {
    setPicking(false);
    const anchor = describe(el, range, point);
    openCard(point, null,
      ...form(T.add, async (text) => {
        const mine = card;
        await post({ action: "add", anchor, text });
        if (card === mine) closeCard();
      },
        h("button", { textContent: T.cancel, onclick: closeCard })));
    outline(range ?? el);
  }

  function showThread(id) {
    const thread = threads.find((t) => t.id === id);
    const point = (thread.status !== "done" && pointOf(thread)) || { x: innerWidth, y: innerHeight / 3 };
    const act = (action) => () => post({ action, id }).then(closeCard, fail);
    openCard(point, id, h("div", { className: "msgs" }),
      ...form(T.reply, (text) => post({ action: "reply", id, text }),
        h("button", { textContent: T.close, onclick: closeCard }),
        h("button", { className: "finish", textContent: T.finish, onclick: act("done") }),
        h("button", { textContent: T.remove, onclick: act("delete") })));
    fillMessages(thread);
  }
  function fillMessages(thread) {
    const box = card.el.querySelector(".msgs");
    box.replaceChildren(
      h("div", { className: "meta", textContent: statusOf(thread) }),
      ...thread.messages.map((m) => h("div", { className: "msg" },
        h("div", { className: "meta", textContent: m.by === "user" ? T.me : T.agent }), m.text)));
    card.el.querySelector(".finish").hidden = thread.status === "done";
    fitCard();
    box.scrollTop = box.scrollHeight;
  }

  function outline(target) {
    const r = target.getBoundingClientRect();
    box.style.cssText = `left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`;
    box.hidden = false;
  }

  // ---- Picking a place ----
  function setPicking(on) {
    picking = on;
    showBar();
    if (on) { closeCard(); list.hidden = true; addButton.hidden = true; getSelection().removeAllRanges(); }
    box.hidden = true;
  }
  const selected = () => {
    const s = getSelection();
    return s.rangeCount && !s.isCollapsed && s.toString().trim() ? s.getRangeAt(0).cloneRange() : null;
  };
  const elementOf = (node) => (node.nodeType === 1 ? node : node.parentElement);

  addEventListener("pointermove", (e) => {
    if (!picking) return;
    if (e.target === host || !(e.target instanceof Element)) box.hidden = true;
    else outline(e.target);
  }, true);
  // While picking, the page's buttons and links stay still.
  for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "touchstart", "touchend", "dblclick"]) {
    addEventListener(type, (e) => {
      if (!picking || e.target === host) return;
      e.stopImmediatePropagation();
      if (type === "mousedown" && e.target.closest?.("button,select,input,textarea,label,summary,a,img")) e.preventDefault();
    }, { capture: true, passive: false });
  }
  addEventListener("click", (e) => {
    if (!picking || e.target === host) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const range = selected();
    compose(range ? elementOf(range.commonAncestorContainer) : e.target, range, { x: e.clientX, y: e.clientY });
  }, true);
  addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || e.isComposing) return;
    if (picking) setPicking(false);
    else if (card && !card.el.querySelector("textarea").value) closeCard();
  }, true);

  // Ordinary text selection offers a comment button too.
  document.addEventListener("selectionchange", () => {
    const range = !picking && !card && selected();
    const rect = range && document.body.contains(range.commonAncestorContainer) && [...range.getClientRects()].at(-1);
    addButton.hidden = !rect;
    if (!rect) return;
    addButton.style.left = `${Math.max(4, Math.min(rect.right, innerWidth - 90))}px`;
    addButton.style.top = `${Math.max(4, Math.min(rect.bottom + 6, innerHeight - 40))}px`;
  });
  addButton.onpointerdown = (e) => e.preventDefault(); // keep the selection
  addButton.onmousedown = (e) => e.preventDefault();
  addButton.onclick = () => {
    const range = selected();
    if (!range) return;
    const rect = [...range.getClientRects()].at(-1);
    compose(elementOf(range.commonAncestorContainer), range, { x: rect.right, y: rect.bottom });
  };
  addEventListener("scroll", () => { addButton.hidden = true; }, true);

  render();
  poll();
})();
