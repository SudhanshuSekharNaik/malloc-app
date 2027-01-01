// The Interview screen: one question at a time, with feedback. Uses escapeHtml, icon and showToast from app.js.
(() => {
  const $ = (id) => document.getElementById(id);
  const setup = $("interview-setup"), stage = $("interview-stage"), picker = $("interview-job"), role = $("interview-role");
  const STATUS = { yes: ["pass", "Yes"], partly: ["warn", "Partly"], no: ["fail", "Not yet"] };
  let round = null;  // { target, questions, at, results }

  async function post(path, body) {
    const resp = await fetch(`/interview/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That did not work. Try again.");
    return data;
  }

  async function loadJobs(selected) {
    const resp = await fetch("/interview/jobs");
    const jobs = resp.ok ? await resp.json() : [];
    const before = selected || picker.value;
    picker.innerHTML = `<option value="">Another role</option>` + jobs.map((j) => `<option value="${j.id}">${escapeHtml(j.name)}</option>`).join("");
    picker.value = (jobs.find((j) => before && j.id.startsWith(before)) || (!round && jobs[0]) || { id: "" }).id;
    showRole();
  }
  const showRole = () => $("interview-role-field").classList.toggle("hidden", picker.value !== "");

  async function start() {
    const button = $("btn-start-interview");
    const target = picker.value ? { job_id: picker.value } : { role: role.value.trim() };
    if (!target.job_id && !target.role) return showToast("Type the role you are interviewing for", "warning");
    button.disabled = true;
    button.textContent = "Writing questions";
    try {
      round = { target, questions: await post("questions", target), at: 0, results: [] };
      setup.classList.add("hidden");
      showQuestion();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      button.disabled = false;
      button.textContent = "Start practice";
    }
  }

  function showQuestion() {
    const q = round.questions[round.at];
    const from = { job: "From the job post", resume: "From your resume" }[q.source];
    stage.innerHTML = `
      <p class="muted">Question ${round.at + 1} of ${round.questions.length}</p>
      <h2 class="question">${escapeHtml(q.question)}</h2>
      ${from ? `<p class="muted">${from}: "${escapeHtml(q.quote)}"</p>` : ""}
      <label class="field"><span>Your answer</span><textarea id="interview-answer" rows="8" placeholder="Answer as you would say it"></textarea></label>
      <div class="tools">
        <button type="button" class="button primary" data-do="feedback">Get feedback</button>
        <button type="button" class="button" data-do="speak">${icon("mic")}<span>Speak</span></button>
        <button type="button" class="link" data-do="next">Skip</button>
      </div>
      <div id="interview-feedback" aria-live="polite"></div>`;
    stage.classList.remove("hidden");
    $("interview-answer").focus();
  }

  async function getFeedback(button) {
    const q = round.questions[round.at], asked = round, box = $("interview-feedback");
    button.disabled = true;
    box.innerHTML = `<p class="shimmer">Reading your answer</p>`;
    try {
      const result = await post("feedback", { ...round.target, question: q.question, kind: q.kind, answer: $("interview-answer").value });
      if (round !== asked || round.questions[round.at] !== q) return;  // the user moved on
      round.results[round.at] = result;
      box.innerHTML = `<div class="results arriving"><section class="result">
        ${result.checks.map((c) => `<div class="item"><div><h4>${escapeHtml(c.name)}</h4>
          ${c.quote ? `<p>You said: "${escapeHtml(c.quote)}"</p>` : ""}${c.status !== "yes" && c.tip ? `<p>${escapeHtml(c.tip)}</p>` : ""}</div>
          <span class="tag ${STATUS[c.status][0]}">${STATUS[c.status][1]}</span></div>`).join("")}
        ${result.mistakes.map((m) => `<div class="item"><div><h4>"${escapeHtml(m.quote)}"</h4><p>${escapeHtml(m.correction)}</p></div><span class="tag fail">Look this up</span></div>`).join("")}
        ${result.better_answer ? `<details><summary>A stronger version</summary><p class="better">${escapeHtml(result.better_answer)}</p></details>` : ""}
        <div class="tools"><button type="button" class="button primary" data-do="next">${round.at + 1 < round.questions.length ? "Next question" : "See summary"}</button></div>
      </section></div>`;
      button.querySelector("span")?.remove();
      button.textContent = "Check again";
      button.classList.remove("primary");
    } catch (err) {
      box.innerHTML = "";
      showToast(err.message, "error");
    } finally {
      button.disabled = false;
    }
  }

  function showSummary() {
    const answered = round.questions.map((q, i) => [q, round.results[i]]).filter(([, r]) => r);
    // The same gap in several answers is the thing to practise.
    const gaps = {};
    answered.forEach(([, r]) => r.checks.filter((c) => c.status !== "yes").forEach((c) => { (gaps[c.name] ||= []).push(c.tip); }));
    const top = Object.entries(gaps).sort((a, b) => b[1].length - a[1].length)[0];
    stage.innerHTML = `
      <h2 class="question">${answered.length ? (top ? "Work on this next" : "Every check passed") : "No answers checked"}</h2>
      ${top ? `<p><strong>${escapeHtml(top[0])}</strong>, in ${top[1].length} of ${answered.length} ${answered.length === 1 ? "answer" : "answers"}. ${escapeHtml(top[1][0])}</p>` : ""}
      <div>${answered.map(([q, r]) => `<div class="item"><div><h4>${escapeHtml(q.question)}</h4></div>
        <span class="tag">${r.checks.filter((c) => c.status === "yes").length} of ${r.checks.length}</span></div>`).join("")}</div>
      <div class="tools"><button type="button" class="button primary" data-do="restart">Practise again</button></div>`;
  }

  // Click to start, click to stop. The text is added to the answer.
  let recorder = null;
  async function speak(button) {
    if (recorder) return recorder.stop();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [], label = button.querySelector("span"), box = $("interview-answer");
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.onstop = async () => {
        recorder = null;
        stream.getTracks().forEach((track) => track.stop());
        label.textContent = "Reading";
        const form = new FormData();
        form.append("file", new Blob(chunks, { type: "audio/webm" }), "answer.webm");
        try {
          const resp = await fetch("/media/transcribe", { method: "POST", body: form });
          if (!resp.ok) throw new Error();
          box.value = `${box.value} ${(await resp.json()).text}`.trim();
        } catch {
          showToast("The recording could not be read. Type your answer instead.", "error");
        }
        label.textContent = "Speak";
      };
      recorder.start();
      label.textContent = "Stop recording";
    } catch {
      showToast("The microphone is not available. Type your answer instead.", "error");
    }
  }

  stage.addEventListener("click", (event) => {
    const button = event.target.closest("[data-do]");
    if (!button) return;
    const action = button.dataset.do;
    if (action === "feedback") getFeedback(button);
    if (action === "speak") speak(button);
    if (action === "next" || action === "restart") recorder?.stop();
    if (action === "next") { round.at += 1; if (round.at < round.questions.length) showQuestion(); else showSummary(); }
    if (action === "restart") { round = null; stage.classList.add("hidden"); setup.classList.remove("hidden"); loadJobs(); }
  });
  picker.addEventListener("change", showRole);
  $("btn-start-interview").addEventListener("click", start);
  role.addEventListener("keydown", (e) => { if (e.key === "Enter") start(); });
  document.addEventListener("click", (event) => {
    const practise = event.target.closest("[data-practise]");
    if (!practise) return;
    round = null;
    stage.classList.add("hidden");
    setup.classList.remove("hidden");
    switchTab("tab-interview");
    loadJobs(practise.dataset.practise);
  });
  document.querySelector('[data-tab="tab-interview"]').addEventListener("click", () => loadJobs());
})();
