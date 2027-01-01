// The hero's memory map, and the message box that opens the app.
(() => {
  // [fact, columns of 20, columns of 8 on a phone, kind, the line in the job card that it matches]
  const FACTS = [
    ["B.Tech IT, 2026", 4, 4], ["Python, FastAPI, PyTorch", 5, 8, "", 0], ["Fresher", 2, 4, "", 1],
    ["Built a food detection model", 6, 8, "episodic"], ["AI or ML Engineer", 5, 5, "", 2],
    ["Bengaluru or remote", 5, 6, "", 3], ["Expects 8 to 12 LPA", 6, 6],
    ["No sales roles", 4, 4],
  ];
  const ROW_WIDTH = 11;  // keeps every fact clear of the job card on the right
  const heap = document.getElementById("hero-heap");
  const narrow = matchMedia("(max-width: 1000px)").matches;
  const columns = narrow ? 8 : 20, rows = narrow ? 8 : 6;
  const cell = (kind, text = "") => {
    const element = document.createElement("div"), label = document.createElement("span");
    element.className = `cell ${kind}`;
    label.textContent = text;
    element.append(label);
    return element;
  };
  let used = 0, column = 0, row = 0;
  FACTS.forEach(([text, wide, small, kind = "", match], i) => {
    const block = cell(`fact ${kind} ${match === undefined ? "" : "match"}`, text);
    block.style.cssText = `--n:${wide};--m:${small};--i:${i};--s:${match}`;
    if (column === 0 || column + wide > ROW_WIDTH) { row += 1; column = 0; }
    block.style.cssText += `--row:${row};--col:${column + 1};`;
    column += wide;
    used += narrow ? small : wide;
    heap.append(block);
  });
  for (let i = used; i < columns * rows; i += 1) heap.append(cell(""));
  heap.classList.add("playing");

  // Pointing at a line in the card shows the saved fact behind it.
  const lines = document.querySelectorAll(".hero-job li");
  const matches = heap.querySelectorAll(".match");
  lines.forEach((line, i) => {
    const fact = [...matches].find((block) => Number(block.style.getPropertyValue("--s")) === i);
    line.addEventListener("mouseenter", () => { heap.classList.add("asking"); fact.classList.add("asked"); });
    line.addEventListener("mouseleave", () => { heap.classList.remove("asking"); fact.classList.remove("asked"); });
  });

  document.querySelectorAll("#try-sample, [data-sample]").forEach((button) => button.addEventListener("click", () => {
    try { sessionStorage.setItem("malloc_sample", "1"); } catch { /* storage blocked */ }
    location.href = "/app";
  }));

  document.getElementById("ask-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const text = document.getElementById("ask").value.trim();
    // Kept out of the address bar, because it can hold private details.
    if (text) try { sessionStorage.setItem("malloc_ask", text); } catch { /* storage blocked */ }
    location.href = "/app";
  });
})();
