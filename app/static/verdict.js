// Apply-or-skip tab. Uses switchTab, showToast, escapeHtml and loadJobs from app.js.
(() => {
  const form = document.getElementById("verdict-form");
  const urlInput = document.getElementById("verdict-url");
  const textInput = document.getElementById("verdict-text");
  const runButton = document.getElementById("verdict-run");
  const result = document.getElementById("verdict-result");

  const CARD = "bg-surface-container border border-outline-variant p-5 tech-card";
  const DECISIONS = {
    apply: { label: "APPLY", color: "text-secondary" },
    maybe: { label: "MAYBE", color: "text-warning" },
    skip: { label: "SKIP", color: "text-error" },
    unknown: { label: "CAN'T SCORE", color: "text-on-surface-variant" },
  };
  const LIVENESS = {
    active: { label: "STILL OPEN", badge: "status-pass" },
    closed: { label: "CLOSED", badge: "status-fail" },
    unconfirmed: { label: "NOT CONFIRMED", badge: "status-warn" },
  };
  const FIT = { met: "status-pass", partial: "status-warn", missing: "status-fail" };

  const row = (title, detail, badge = "", badgeText = "") => `
    <div class="auth-check-row">
      <div class="auth-check-main">
        <span class="auth-check-title">${escapeHtml(title)}</span>
        ${detail}
      </div>
      ${badge ? `<span class="ats-status-badge ${badge}">${escapeHtml(badgeText)}</span>` : ""}
    </div>`;
  const line = (text) => `<span class="auth-check-detail">${escapeHtml(text)}</span>`;
  const section = (title, rows) => rows.length
    ? `<div class="${CARD}"><h3 class="font-label-mono text-[11px] text-primary uppercase mb-3">// ${title}</h3><div class="space-y-2.5">${rows.join("")}</div></div>`
    : "";

  function render(verdict, jobUrl) {
    const decision = DECISIONS[verdict.decision];
    const job = [verdict.role_title, verdict.company].filter(Boolean).join(" · ");
    const live = verdict.liveness;

    result.innerHTML = `
      <div class="${CARD} text-center">
        ${job ? `<p class="font-label-mono text-[11px] text-on-surface-variant">${escapeHtml(job)}</p>` : ""}
        <p class="font-display-lg text-[44px] leading-tight ${decision.color}">${decision.label}</p>
        ${verdict.score === null ? "" : `<p class="font-label-mono text-[13px] text-on-surface">${verdict.score.toFixed(1)} / 5 fit</p>`}
        <p class="text-[13px] text-on-surface mt-2">${escapeHtml(verdict.headline)}</p>
      </div>
      ${section("Is it still open?", live ? [row(live.source, line(live.evidence), LIVENESS[live.status].badge, LIVENESS[live.status].label)] : [])}
      ${section("Dealbreakers", verdict.dealbreakers.map((d) => row(d.reason,
        line(`Job says: "${d.job_quote}"`) + (d.preference ? line(`You said: "${d.preference}"`) : ""))))}
      ${section("Scam warning signs", verdict.scam_flags.map((flag) => row("Warning", line(flag), "status-warn", "CHECK")))}
      ${section("Evidence", verdict.requirements.map((r) => row(
        `${r.requirement}${r.importance === "must" ? " (must have)" : ""}`,
        line(`Job asks: "${r.job_quote}"`) + line(r.resume_quote ? `Your resume: "${r.resume_quote}"` : "Not found in your resume."),
        FIT[r.status], r.status.toUpperCase())))}
      <button type="button" id="verdict-log" class="w-full py-3 border border-secondary text-secondary font-label-mono text-[12px] uppercase hover:bg-secondary/20">I applied: add to tracker</button>`;

    const logButton = document.getElementById("verdict-log");
    if (live && live.status === "closed") logButton.remove();
    else logButton.addEventListener("click", () => logApplication(verdict, jobUrl, logButton));
  }

  async function post(path, body) {
    const resp = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
    return data;
  }

  async function logApplication(verdict, jobUrl, button) {
    const company = verdict.company || window.prompt("Company name?");
    if (!company) return;
    const role = verdict.role_title || window.prompt("Role title?");
    if (!role) return;
    button.disabled = true;
    try {
      await post("/jobs", {
        company,
        role_title: role,
        job_url: jobUrl || null,
        match_score: verdict.score === null ? null : Math.round(verdict.score * 20),
        notes: `Verdict: ${verdict.decision}. ${verdict.headline}`,
      });
      showToast("Added to your job tracker", "success");
      switchTab("tab-jobs");
    } catch (err) {
      showToast(err.message, "error");
      button.disabled = false;
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const jobUrl = urlInput.value.trim();
    const jobText = textInput.value.trim();
    if (!jobUrl && !jobText) {
      showToast("Paste a job link or the job description", "warning");
      return;
    }
    runButton.disabled = true;
    runButton.textContent = "CHECKING...";
    result.innerHTML = `<div class="${CARD} text-center"><div class="spinner mx-auto"></div></div>`;
    try {
      render(await post("/verdict", {
        job_url: jobUrl || null,
        job_text: jobText || null,
      }), jobUrl);
    } catch (err) {
      result.innerHTML = `<div class="${CARD} text-center text-error font-label-mono text-[12px]">${escapeHtml(err.message)}</div>`;
    } finally {
      runButton.disabled = false;
      runButton.textContent = "SHOULD I APPLY?";
    }
  });
})();
