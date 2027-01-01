// Shows what the agent did under its reply. Uses escapeHtml and dom from app.js.
(() => {
  const attr = (text) => escapeHtml(String(text)).replace(/"/g, "&quot;");
  const safeUrl = (url) => (/^https?:\/\//i.test(url || "") ? url : "");
  const line = (text) => `<span class="auth-check-detail">${escapeHtml(text)}</span>`;
  const row = (title, details, badge = "", badgeText = "") => `
    <div class="auth-check-row"><div class="auth-check-main"><span class="auth-check-title">${escapeHtml(title)}</span>${details}</div>
    ${badge ? `<span class="ats-status-badge ${badge}">${escapeHtml(badgeText)}</span>` : ""}</div>`;
  const card = (title, body) => `
    <div class="bg-surface-container-low border border-outline-variant p-4 tech-card space-y-2.5">
      <h4 class="font-label-mono text-[11px] text-primary uppercase">${escapeHtml(title)}</h4>${body}</div>`;
  const button = (label, data) => `<button type="button" class="suggestion-chip" ${data}>${escapeHtml(label)}</button>`;
  const ask = (label, message) => button(label, `data-ask="${attr(message)}"`);
  const copy = (text) => button("Copy", `data-copy="${attr(text)}"`);
  const actions = (...buttons) => `<div class="flex flex-wrap gap-2 pt-1">${buttons.join("")}</div>`;
  const link = (url, label) => safeUrl(url)
    ? `<a href="${attr(url)}" target="_blank" rel="noopener noreferrer" class="text-secondary underline text-[12px]">${escapeHtml(label)}</a>` : "";
  const jobName = (job) => [job.role_title, job.company].filter(Boolean).join(" · ") || "This job";

  const DECISIONS = {
    apply: ["APPLY", "text-secondary"], maybe: ["MAYBE", "text-warning"],
    skip: ["SKIP", "text-error"], unknown: ["CAN'T SCORE", "text-on-surface-variant"],
  };
  const OPEN = { active: ["status-pass", "STILL OPEN"], closed: ["status-fail", "CLOSED"], unconfirmed: ["status-warn", "NOT CONFIRMED"] };
  const FIT = { met: "status-pass", partial: "status-warn", missing: "status-fail" };

  const applications = (list) => list.length
    ? list.map((a) => row(`${a.role_title} · ${a.company}`, line(`Applied ${a.applied}${a.follow_up ? `, follow up ${a.follow_up}` : ""}`),
      "status-pass", a.status.replace("_", " ").toUpperCase())).join("")
    : line("Nothing here yet.");

  const CARDS = {
    check_job(r) {
      const [label, color] = DECISIONS[r.decision];
      const evidence = r.requirements.map((q) => row(`${q.requirement}${q.importance === "must" ? " (must have)" : ""}`,
        line(`Job asks: "${q.job_quote}"`) + line(q.resume_quote ? `Your resume: "${q.resume_quote}"` : "Not found in your resume."),
        FIT[q.status], q.status.toUpperCase())).join("");
      const id = `job ${r.job_id}`;
      return card(jobName(r), `
        <p class="text-[26px] font-bold ${color}">${label}${r.score === null ? "" : `<span class="text-[13px] text-on-surface ml-2">${r.score.toFixed(1)} / 5 fit</span>`}</p>
        ${line(r.headline)}
        ${r.liveness ? row(r.liveness.source, line(r.liveness.evidence), ...OPEN[r.liveness.status]) : ""}
        ${r.dealbreakers.map((d) => row(d.reason, line(`Job says: "${d.job_quote}"`) + (d.preference ? line(`You said: "${d.preference}"`) : ""), "status-fail", "DEALBREAKER")).join("")}
        ${r.scam_flags.map((f) => row("Scam warning sign", line(f), "status-warn", "CHECK")).join("")}
        ${evidence ? `<details><summary class="cursor-pointer text-[12px] text-secondary">Evidence (${r.requirements.length})</summary><div class="space-y-2 mt-2">${evidence}</div></details>` : ""}
        ${link(r.job_url, "Open job")}
        ${r.liveness && r.liveness.status === "closed" ? "" : actions(
          ask("Tailor my resume", `Tailor my resume for ${id}`), ask("Draft an email", `Draft an application email for ${id}`),
          ask("I applied", `I applied to ${id}. Save it.`))}`);
    },
    find_jobs(r) {
      const list = r.openings.map((o) => row(`${o.title} · ${o.company}`,
        line(o.location || "Location not stated") + `<div class="flex flex-wrap items-center gap-3 mt-1">${link(o.url, "Open")}${ask("Check this one", `Check this job: ${o.url}`)}</div>`,
        o.is_new ? "status-pass" : "", "NEW")).join("");
      const failed = r.companies_failed.length ? line(`Could not read: ${r.companies_failed.join(", ")}`) : "";
      return card(`${r.matched} matching openings`, line(`Searched ${r.companies_read} companies from ${r.searched}.`) + list + failed);
    },
    research_company(r) {
      const quoted = (items, title) => items.map((i) => row(title(i), line(`"${i.quote}"`))).join("");
      return card(r.company, line(`Taken only from ${r.sources.join(" and ")}.`) + quoted(r.facts, (f) => `${f.label}: ${f.value}`)
        + quoted(r.positives, (p) => `Could suit you: ${p.point}`) + quoted(r.concerns, (c) => `Ask about: ${c.point}`));
    },
    review_scam_risk: (r) => card(`Scam risk: ${r.risk_level}`, line(r.summary) + r.warnings.map((w) => row("Warning", line(w), "status-warn", "CHECK")).join("")),
    tailor_resume(r) {
      const edits = r.suggestions.map((s) => `<div class="auth-check-row"><div class="auth-check-main">
        ${s.original ? `<span class="auth-check-detail line-through">${escapeHtml(s.original)}</span>` : ""}
        <span class="auth-check-title">${escapeHtml(s.suggested)}</span>${line(s.warning_message || s.reason)}
        ${s.original ? copy(s.suggested) : ""}</div></div>`).join("");
      return card("Resume suggestions", edits || line("No honest improvements found for this job."));
    },
    draft_message: (r) => card(r.kind.replace("_", " "), `${r.subject ? row("Subject", line(r.subject)) : ""}
      <p class="whitespace-pre-wrap text-[13px]">${escapeHtml(r.text)}</p>
      ${r.check_before_sending.map((w) => row("Check before sending", line(w), "status-warn", "CHECK")).join("")}
      ${actions(copy(r.subject ? `${r.subject}\n\n${r.text}` : r.text))}`),
    list_applications: (r) => card("Applications", applications(r.applications)),
    save_application: (r) => card("Saved to your tracker", applications([r])),
    update_application: (r) => card("Application updated", applications([r])),
    watch_companies: (r) => card("Companies you watch", line(r.watching.join(", ") || "None yet")),
    stop_watching: (r) => card("Companies you watch", line(r.watching.join(", ") || "None, so the starter list is used")),
  };

  window.renderAgentSteps = (steps) => {
    const box = document.createElement("div");
    box.className = "space-y-3 mt-3";
    box.innerHTML = (steps || []).map((step) => (step.ok && CARDS[step.action] ? CARDS[step.action](step.result) : "")).join("");
    return box;
  };

  document.addEventListener("click", async (event) => {
    const target = event.target.closest("[data-ask], [data-copy]");
    if (!target) return;
    if (target.dataset.copy) {
      await navigator.clipboard.writeText(target.dataset.copy);
      showToast("Copied", "success");
    } else if (!document.getElementById("btn-send").disabled) {
      dom.chatInput.value = target.dataset.ask;
      dom.chatForm.requestSubmit();
    }
  });
})();
