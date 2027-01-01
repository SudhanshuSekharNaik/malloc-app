// The hero's memory map, and the message box that opens the app.
(() => {
  // [fact, columns of 20, columns of 8 on a phone, kind]
  const FACTS = [
    ["B.Tech IT, 2026", 4, 4], ["Python, FastAPI, PyTorch", 5, 8], ["Built a food detection model", 6, 8, "episodic"], ["Fresher", 2, 3],
    ["AI or ML Engineer", 4, 5], ["Bengaluru or remote", 5, 6], ["Expects 8 to 12 LPA", 4, 6], ["No sales roles", 4, 4],
  ];
  const heap = document.getElementById("hero-heap");
  const narrow = matchMedia("(max-width: 860px)").matches;
  const columns = narrow ? 8 : 20, rows = narrow ? 8 : 5;
  const cell = (kind, text = "") => {
    const element = document.createElement("div"), label = document.createElement("span");
    element.className = `cell ${kind}`;
    label.textContent = text;
    element.append(label);
    return element;
  };
  let used = 0;
  FACTS.forEach(([text, wide, small, kind = ""], i) => {
    const block = cell(`fact ${kind}`, text);
    block.style.cssText = `--n:${wide};--m:${small};--i:${i}`;
    used += narrow ? small : wide;
    heap.append(block);
  });
  for (let i = used; i < columns * rows; i += 1) heap.append(cell(""));
  heap.classList.add("playing");

  document.getElementById("ask-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const text = document.getElementById("ask").value.trim();
    // Kept out of the address bar, because it can hold private details.
    if (text) try { sessionStorage.setItem("malloc_ask", text); } catch { /* storage blocked */ }
    location.href = "/app";
  });
})();
