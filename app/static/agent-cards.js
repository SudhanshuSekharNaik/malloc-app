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

  const jobCard = (r) => {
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
          ask("Make resume PDF", `Make a tailored resume PDF for ${id}`), ask("Prepare the form", `Prepare my application form answers for ${id}`), ask("Draft an email", `Draft an application email for ${id}`),
          ask("I applied", `I applied to ${id}. Save it.`))}`);
    };

  const openings = (list) => list.map((o) => row(`${o.title} · ${o.company}`,
    line([o.location || "Location not stated", o.site].filter(Boolean).join(" · "))
    + `<div class="flex flex-wrap items-center gap-3 mt-1">${link(o.url, "Open")}${o.earlier_verdict ? "" : ask("Check this one", `Check this job: ${o.url}`)}</div>`,
    o.earlier_verdict || o.is_new ? "status-pass" : "", o.earlier_verdict ? `CHECKED: ${o.earlier_verdict.toUpperCase()}` : "NEW")).join("");

  const CARDS = {
    check_job: (r) => jobCard(r),
    score_jobs: (r) => r.jobs.map(jobCard).join("")
      + (r.could_not_read.length ? card("Could not read", r.could_not_read.map((u) => link(u, u)).join("<br>") + line("Open these and paste the description here.")) : ""),
    find_jobs(r) {
      const failed = r.companies_failed.length ? line(`Could not read: ${r.companies_failed.join(", ")}`) : "";
      const fresh = r.openings.filter((o) => !o.earlier_verdict).slice(0, 5).map((o) => o.url);
      return card(`${r.matched} matching openings`, line(`Read ${r.companies_read} job boards from ${r.searched}.`) + openings(r.openings)
        + (fresh.length > 1 ? actions(ask(`Score the top ${fresh.length}`, `Score these jobs: ${fresh.join(" ")}`)) : "") + failed);
    },
    read_job_alert: (r) => card(`${r.matched} jobs in this alert`, openings(r.openings)),
    suggest_job_titles: (r) => card("Titles you could also search", r.titles.map((t) => row(t.title, line(t.why) + line(`Your resume: "${t.resume_quote}"`), "status-pass", t.kind.toUpperCase())).join("")
      + (r.titles.length ? actions(ask("Search these titles", `Find jobs with these titles: ${r.titles.map((t) => t.title).join(", ")}`)) : line("No titles had clear support in your resume."))),
    research_company(r) {
      const quoted = (items, title) => items.map((i) => row(title(i), line(`"${i.quote}"`))).join("");
      return card(r.company, line(`Taken only from ${r.sources.join(" and ")}.`) + quoted(r.facts, (f) => `${f.label}: ${f.value}`)
        + quoted(r.positives, (p) => `Could suit you: ${p.point}`) + quoted(r.concerns, (c) => `Ask about: ${c.point}`));
    },
    review_scam_risk: (r) => card(`Scam risk: ${r.risk_level}`, line(r.summary) + r.warnings.map((w) => row("Warning", line(w), "status-warn", "CHECK")).join("")),
    make_resume: (r) => card("Your tailored resume", `
      <a href="${attr(r.download)}" download class="suggestion-chip inline-block">Download PDF</a>
      ${line("Read every line before you send it.")}
      ${r.rewrites_refused ? line(`Rewrites refused for adding something new: ${r.rewrites_refused}. Your own words were kept.`) : ""}
      ${r.changes.length ? `<details><summary class="cursor-pointer text-[12px] text-secondary">What changed (${r.changes.length})</summary><div class="space-y-2 mt-2">${r.changes.map((c) => `<div class="auth-check-row"><div class="auth-check-main"><span class="auth-check-detail line-through">${escapeHtml(c.before)}</span><span class="auth-check-title">${escapeHtml(c.after)}</span></div></div>`).join("")}</div></details>` : line("No wording was changed, only the order.")}
      ${r.left_out.length ? `<details><summary class="cursor-pointer text-[12px] text-secondary">Left out (${r.left_out.length})</summary>${r.left_out.map(line).join("")}</details>` : ""}`),
    prepare_application: (r) => card(`Answers for ${r.source}`, r.answers.map((a) => row(a.question,
      a.answer ? `<p class="whitespace-pre-wrap text-[13px] my-1">${escapeHtml(a.answer)}</p>${a.check_before_sending.map(line).join("")}${copy(a.answer)}` : line("You need to answer this one."),
      !a.answer || a.check_before_sending.length ? "status-warn" : "", a.answer ? "CHECK" : "YOURS")).join("")
      + line("Paste these in, check them, then press Submit yourself.") + link(r.job_url, "Open the application")),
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
