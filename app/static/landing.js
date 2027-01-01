// The job tray, the step drawings, and the message box that opens the app.
(() => {
  // Made-up jobs. Each one shows something malloc() really checks.
  const JOBS = [
    ["AI Engineer, Kaveri Labs", "apply", 4.4, "Asks for Python and FastAPI. The resume shows both."],
    ["ML Engineer, Northbay", "skip", 2.1, "Asks for five years in production. The resume shows none."],
    ["Data Scientist, Ambli Health", "maybe", 3.3, "SQL is a must. The resume never mentions it."],
    ["Prompt Writer, Orbit Hiring", "skip", 0, "Wants a registration fee. Real employers don’t charge you."],
    ["Backend Intern, Tarang", "apply", 4.2, "Open to 2026 graduates, and the resume has a FastAPI project."],
    ["Vision Engineer, Meru", "maybe", 3.4, "PyTorch matches. The on-device work it asks for is missing."],
    ["GenAI Developer, Solace", "skip", 0, "The link still opens, but this job has closed."],
    ["AI Associate, Pragati", "apply", 4.7, "An entry-level role in Bengaluru, as you asked for."],
  ];
  const WORDS = { apply: "Apply", maybe: "Maybe", skip: "Skip" };
  const $ = (id) => document.getElementById(id);
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const tray = $("tray"), figure = $("tray-figure"), slip = $("slip");
  let shown = 1, touched = false;

  function show(number) {
    const [job, verdict, score, why] = JOBS[number - 1];
    shown = number;
    tray.dataset.verdict = verdict;
    $("slip-job").textContent = job;
    $("slip-count").textContent = `Made-up job ${number} of ${JOBS.length}`;
    $("slip-word").textContent = WORDS[verdict];
    $("slip-score").textContent = score ? `${score.toFixed(1)} out of 5` : "";
    $("slip-why").textContent = why;
    slip.classList.remove("changed");
    void slip.offsetWidth;  // restarts the animation
    slip.classList.add("changed");
  }
  const pull = (number) => figure.dispatchEvent(new CustomEvent("pull", { detail: number }));

  hairline.jobs(figure, {
    label: "Tray of eight made-up jobs. Use the arrow keys to pull a card.",
    onRead: (text) => { if (/^\d+$/.test(text)) show(Number(text)); },
  });
  $("tray-next").addEventListener("click", () => { touched = true; pull((shown % JOBS.length) + 1); });
  ["pointerenter", "keydown"].forEach((e) => tray.addEventListener(e, () => { touched = true; }, { once: true }));
  pull(1);
  // One card changes by itself, so people see that the tray answers.
  if (!calm) setTimeout(() => { if (!touched) pull(2); }, 2600);

  // --- Steps: the drawing follows the open step -----------------------------
  const steps = document.querySelectorAll(".steps details"), drawing = $("steps-figure");
  let current = null;
  const draw = (step) => {
    current?.destroy();
    current = hairline[step.dataset.figureName](drawing, { label: `Drawing for: ${step.querySelector("h3").textContent}`, play: !calm });
  };
  steps.forEach((step) => step.addEventListener("toggle", () => { if (step.open) draw(step); }));
  draw(steps[0]);

  // --- Into the app ---------------------------------------------------------
  const openApp = (key, value) => {
    // Kept out of the address bar, because it can hold private details.
    try { sessionStorage.setItem(key, value); } catch { /* storage blocked */ }
    location.href = "/app";
  };
  document.querySelectorAll("[data-sample]").forEach((button) => button.addEventListener("click", () => openApp("malloc_sample", "1")));
  $("ask-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const text = $("ask").value.trim();
    if (text) openApp("malloc_ask", text); else $("ask").focus();
  });
})();
