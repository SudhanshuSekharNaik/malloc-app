// The memory map, the composer's motion, number counting and the theme switch.
// Loaded before app.js, which calls the functions on window.ui.
window.ui = (() => {
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const $ = (selector) => document.querySelector(selector);

  // --- Memory map: one block per saved fact ----------------------------------
  const CHARS_PER_CELL = 28, MAX_SPAN = 6, FREE_CELLS = { rail: 90, wide: 132 };
  const known = new Set();
  let firstLoad = true;

  function renderHeap(memories, openMemory) {
    const fresh = firstLoad ? [] : memories.filter((m) => !known.has(m.id)).map((m) => m.id);
    firstLoad = false;
    known.clear();
    memories.forEach((m) => known.add(m.id));
    const idle = memories.length
      ? "Point at a block to read it"
      : "Nothing saved yet";

    document.querySelectorAll("[data-heap]").forEach((heap) => {
      const read = heap.parentElement.querySelector("[data-heap-read]");
      let used = 0;
      const blocks = memories.map((memory) => {
        const block = document.createElement("button");
        const cells = Math.min(MAX_SPAN, Math.ceil(memory.content.length / CHARS_PER_CELL));
        used += cells;
        block.type = "button";
        block.className = `cell ${memory.memory_type === "episodic" ? "episodic" : ""}`;
        block.style.setProperty("--n", cells);
        block.setAttribute("aria-label", memory.content);
        block.title = memory.content;
        if (fresh.includes(memory.id)) {
          block.classList.add("fresh");
          block.style.setProperty("--i", fresh.indexOf(memory.id));
        }
        if (read) {
          ["mouseenter", "focus"].forEach((e) => block.addEventListener(e, () => { read.textContent = memory.content; }));
          ["mouseleave", "blur"].forEach((e) => block.addEventListener(e, () => { read.textContent = idle; }));
        }
        block.addEventListener("click", () => openMemory(memory.id));
        return block;
      });
      const size = heap.classList.contains("wide") ? FREE_CELLS.wide : FREE_CELLS.rail;
      const free = Array.from({ length: Math.max(10, size - used) }, () => {
        const cell = document.createElement("span");
        cell.className = "cell";
        return cell;
      });
      heap.replaceChildren(...blocks, ...free);
      if (read) {
        const latest = fresh.length && memories.find((m) => m.id === fresh[0]);
        read.textContent = latest ? `Just saved: ${latest.content}` : idle;
      }
    });
  }

  // --- Numbers count to their new value --------------------------------------
  function countTo(element, value, suffix = "") {
    const from = parseInt(element.textContent, 10) || 0;
    if (calm.matches || from === value) { element.textContent = value + suffix; return; }
    const start = performance.now();
    const token = (element.countToken = {});
    const step = (now) => {
      if (element.countToken !== token) return;  // a newer value took over
      const t = Math.min(1, (now - start) / 600);
      element.textContent = Math.round(from + (value - from) * (1 - (1 - t) ** 3)) + suffix;
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // --- Sidebar marker slides to the open screen ------------------------------
  function moveMarker() {
    const active = $(".nav-list .nav-item.active"), marker = $(".nav-marker");
    if (active) marker.style.transform = `translateY(${active.offsetTop}px)`;
  }

  // --- Composer --------------------------------------------------------------
  function setBusy(busy) { $("#composer").classList.toggle("busy", busy); }

  function setupComposer() {
    const form = $("#chat-form"), input = $("#chat-input"), hint = $("#chat-placeholder"), menu = $("#command-menu");
    const commands = [...document.querySelectorAll("#command-list button")].map((b) => ({
      text: b.dataset.fill || b.dataset.ask, needsLink: "fill" in b.dataset, about: b.querySelector("span").textContent }));
    let matches = [], chosen = 0;

    const refresh = () => {
      hint.classList.toggle("hidden", input.value !== "");
      input.style.height = "auto";
      input.style.height = `${input.scrollHeight}px`;
      matches = /^\/\S*$/.test(input.value) ? commands.filter((c) => c.text.startsWith(input.value)) : [];
      chosen = 0;
      drawMenu();
    };
    const drawMenu = () => {
      menu.classList.toggle("hidden", !matches.length);
      menu.replaceChildren(...matches.map((command, i) => {
        const item = document.createElement("li"), name = document.createElement("code"), about = document.createElement("span");
        name.textContent = command.text.trim();
        about.textContent = command.about;
        item.append(name, about);
        item.setAttribute("role", "option");
        item.setAttribute("aria-selected", i === chosen);
        item.addEventListener("mousedown", (e) => { e.preventDefault(); pick(command); });
        return item;
      }));
    };
    const pick = (command) => {
      input.value = command.text;
      refresh();
      matches = [];
      drawMenu();
      input.focus();
      if (!command.needsLink) form.requestSubmit();
    };

    input.addEventListener("input", refresh);
    input.addEventListener("blur", () => { matches = []; drawMenu(); });
    input.addEventListener("keydown", (e) => {
      if (e.isComposing) return;
      if (matches.length && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
        e.preventDefault();
        chosen = (chosen + (e.key === "ArrowDown" ? 1 : matches.length - 1)) % matches.length;
        drawMenu();
      } else if (matches.length && e.key === "Escape") {
        matches = [];
        drawMenu();
      } else if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        if (matches.length) pick(matches[chosen]); else form.requestSubmit();
      }
    });
    // app.js also sets the text from code, which fires no input event.
    const value = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value");
    Object.defineProperty(input, "value", { get() { return value.get.call(this); }, set(text) { value.set.call(this, text); refresh(); } });

    hint.textContent = "Paste a job link or ask for openings";
  }

  // --- Theme: the new one spreads from the button ----------------------------
  function setupTheme() {
    const root = document.documentElement;
    const showIcon = () => document.querySelectorAll("[data-theme-toggle] use").forEach((use) =>
      use.setAttribute("href", `/static/icons.svg#${root.dataset.theme === "dark" ? "sun" : "moon"}`));
    showIcon();
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => button.addEventListener("click", async () => {
      const change = () => {
        root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
        try { localStorage.setItem("malloc_theme", root.dataset.theme); } catch { /* storage blocked */ }
        showIcon();
      };
      if (calm.matches || !document.startViewTransition) return change();
      const box = button.getBoundingClientRect(), x = box.left + box.width / 2, y = box.top + box.height / 2;
      const reach = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      await document.startViewTransition(change).ready;
      root.animate({ clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${reach}px at ${x}px ${y}px)`] },
        { duration: 480, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)", pseudoElement: "::view-transition-new(root)" });
    }));
  }

  // --- Dialogs: Escape closes, focus goes in and comes back -------------------
  function setupDialogs() {
    document.querySelectorAll(".modal").forEach((modal) => {
      let before = null, wasOpen = false;
      new MutationObserver(() => {
        const open = !modal.classList.contains("hidden");
        if (open === wasOpen) return;
        wasOpen = open;
        [...document.body.children].forEach((element) => { if (element !== modal && element.id !== "toast-container") element.inert = open; });
        if (open) { before = document.activeElement; (modal.querySelector("input:not([type=hidden]), textarea") || modal.querySelector("button")).focus(); }
        else before?.focus();
      }).observe(modal, { attributes: true, attributeFilter: ["class"] });
      modal.addEventListener("mousedown", (e) => { if (e.target === modal) modal.classList.add("hidden"); });
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") document.querySelectorAll(".modal:not(.hidden)").forEach((m) => m.classList.add("hidden"));
      if ((e.key === "Enter" || e.key === " ") && e.target.matches(".dropzone")) { e.preventDefault(); e.target.click(); }
    });
  }

  // --- Drawings: any element with data-figure gets one when it appears ---------
  function setupFigures() {
    const draw = () => document.querySelectorAll("[data-figure]:not([data-hairline])").forEach((box) => {
      const figure = hairline[box.dataset.figure](box, { label: "" });
      if (box.dataset.figure === "jobs") box.dispatchEvent(new CustomEvent("pull", { detail: 2 }));
      box.setAttribute("aria-hidden", "true");  // decoration here, so screen readers and Tab skip it
      box.removeAttribute("tabindex");
      return figure;
    });
    new MutationObserver(draw).observe(document.querySelector("main"), { childList: true, subtree: true });
    draw();
  }

  document.addEventListener("DOMContentLoaded", () => { setupComposer(); setupTheme(); setupDialogs(); setupFigures(); });
  return { renderHeap, countTo, moveMarker, setBusy };
})();
