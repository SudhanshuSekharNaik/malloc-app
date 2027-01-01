// Shows what the agent did under its reply. Uses escapeHtml and dom from app.js.
(() => {
  const attr = (text) => escapeHtml(String(text)).replace(/"/g, "&quot;");
  const safeUrl = (url) => (/^https?:\/\//i.test(url || "") ? url : "");
  const line = (text) => `<p>${escapeHtml(text)}</p>`;
  const row = (title, details, kind = "", label = "") => `
    <div class="item"><div><h4>${escapeHtml(title)}</h4>${details}</div>${label ? `<span class="tag ${kind}">${escapeHtml(label)}</span>` : ""}</div>`;
  const card = (title, body) => `<section class="result"><h3>${escapeHtml(title)}</h3>${body}</section>`;
  const more = (title, body) => `<details><summary>${escapeHtml(title)}</summary>${body}</details>`;
  const ask = (label, message) => `<button type="button" class="button small" data-ask="${attr(message)}">${escapeHtml(label)}</button>`;
  const copy = (text) => `<button type="button" class="button small" data-copy="${attr(text)}">Copy</button>`;
  const actions = (...buttons) => `<div class="tools">${buttons.join("")}</div>`;
  const link = (url, label) => safeUrl(url)
    ? `<a href="${attr(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)}</a>` : "";
  const jobName = (job) => [job.role_title, job.company].filter(Boolean).join(", ") || "This job";

  const DECISIONS = { apply: "Apply", maybe: "Maybe", skip: "Skip", unknown: "Can't score this" };
  const OPEN = { active: ["pass", "Open"], closed: ["fail", "Closed"], unconfirmed: ["warn", "Not confirmed"] };
  const FIT = { met: ["pass", "Met"], partial: ["warn", "Partly"], missing: ["fail", "Missing"] };
  const sentence = (text) => { const words = text.replaceAll("_", " "); return words[0].toUpperCase() + words.slice(1); };
  // Five cells, filled to the score, in the same shape as the memory map.
  const meter = (score) => `<span><span class="meter" aria-hidden="true">${[0, 1, 2, 3, 4].map((i) =>
    `<i style="--s:${i};--f:${Math.max(0, Math.min(1, score - i))}"></i>`).join("")}</span>${score.toFixed(1)} out of 5</span>`;

  const applications = (list) => list.length
    ? list.map((a) => row(`${a.role_title}, ${a.company}`, line(`Applied ${a.applied}${a.follow_up ? `, follow up ${a.follow_up}` : ""}`),
      "pass", sentence(a.status))).join("")
    : line("Nothing here yet.");

  const jobCard = (r) => {
      const evidence = r.requirements.map((q) => row(`${q.requirement}${q.importance === "must" ? " (must have)" : ""}`,
        line(`Job asks: "${q.job_quote}"`) + line(q.resume_quote ? `Your resume: "${q.resume_quote}"` : "Not found in your resume."),
        ...FIT[q.status])).join("");
      const id = `job ${r.job_id}`;
      return card(jobName(r), `
        <div class="verdict ${r.decision}"><b>${DECISIONS[r.decision]}</b>${r.score === null ? "" : meter(r.score)}</div>
        ${line(r.headline)}
        ${r.liveness ? row(r.liveness.source, line(r.liveness.evidence), ...OPEN[r.liveness.status]) : ""}
        ${r.dealbreakers.map((d) => row(d.reason, line(`Job says: "${d.job_quote}"`) + (d.preference ? line(`You said: "${d.preference}"`) : ""), "fail", "Dealbreaker")).join("")}
        ${r.scam_flags.map((f) => row("Scam warning sign", line(f), "warn", "Check")).join("")}
        ${evidence ? more(`Evidence (${r.requirements.length})`, evidence) : ""}
        ${r.liveness && r.liveness.status === "closed" ? actions(link(r.job_url, "Open job")) : actions(link(r.job_url, "Open job"),
          ask("Make resume PDF", `Make a tailored resume PDF for ${id}`), ask("Prepare the form", `Prepare my application form answers for ${id}`), ask("Draft an email", `Draft an application email for ${id}`),
          ask("I applied", `I applied to ${id}. Save it.`))}`);
    };

  const openings = (list) => list.map((o) => row(`${o.title}, ${o.company}`,
    line([o.location || "Location not stated", o.site].filter(Boolean).join(", "))
    + `<div class="tools">${link(o.url, "Open")}${o.earlier_verdict ? "" : ask("Check this one", `Check this job: ${o.url}`)}</div>`,
    "pass", o.earlier_verdict ? `Checked: ${o.earlier_verdict}` : o.is_new ? "New" : "")).join("");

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
    suggest_job_titles: (r) => card("Titles you could also search", r.titles.map((t) => row(t.title, line(t.why) + line(`Your resume: "${t.resume_quote}"`), "pass", sentence(t.kind))).join("")
      + (r.titles.length ? actions(ask("Search these titles", `Find jobs with these titles: ${r.titles.map((t) => t.title).join(", ")}`)) : line("No titles had clear support in your resume."))),
    research_company(r) {
      const quoted = (items, title) => items.map((i) => row(title(i), line(`"${i.quote}"`))).join("");
      return card(r.company, line(`Taken only from ${r.sources.join(" and ")}.`) + quoted(r.facts, (f) => `${f.label}: ${f.value}`)
        + quoted(r.positives, (p) => `Could suit you: ${p.point}`) + quoted(r.concerns, (c) => `Ask about: ${c.point}`));
    },
    review_scam_risk: (r) => card(`Scam risk: ${r.risk_level}`, line(r.summary) + r.warnings.map((w) => row("Warning", line(w), "warn", "Check")).join("")),
    make_resume: (r) => card("Your tailored resume", `
      <div class="tools"><a href="${attr(r.download)}" download class="button primary">Download PDF</a></div>
      ${line("Read every line before you send it.")}
      ${r.rewrites_refused ? line(`Rewrites refused for adding something new: ${r.rewrites_refused}. Your own words were kept.`) : ""}
      ${r.changes.length ? more(`What changed (${r.changes.length})`, r.changes.map((c) => `<div class="item"><div><del>${escapeHtml(c.before)}</del><p class="said">${escapeHtml(c.after)}</p></div></div>`).join("")) : line("No wording was changed, only the order.")}
      ${r.left_out.length ? more(`Left out (${r.left_out.length})`, r.left_out.map((t) => row(t, "")).join("")) : ""}`),
    prepare_application: (r) => card(`Answers for ${r.source}`, r.answers.map((a) => row(a.question,
      a.answer ? `<p class="said">${escapeHtml(a.answer)}</p>${a.check_before_sending.map(line).join("")}${copy(a.answer)}` : line("You need to answer this one."),
      "warn", !a.answer ? "Yours to answer" : a.check_before_sending.length ? "Check" : "")).join("")
      + line("Paste these in, check them, then press Submit yourself.") + link(r.job_url, "Open the application")),
    draft_message: (r) => card(sentence(r.kind), `${r.subject ? row("Subject", line(r.subject)) : ""}
      <p class="said">${escapeHtml(r.text)}</p>
      ${r.check_before_sending.map((w) => row("Check before sending", line(w), "warn", "Check")).join("")}
      ${actions(copy(r.subject ? `${r.subject}\n\n${r.text}` : r.text))}`),
    list_applications: (r) => card("Applications", applications(r.applications)),
    save_application: (r) => card("Saved to your tracker", applications([r])),
    update_application: (r) => card("Application updated", applications([r])),
    watch_companies: (r) => card("Companies you watch", line(r.watching.join(", ") || "None yet")),
    stop_watching: (r) => card("Companies you watch", line(r.watching.join(", ") || "None, so the starter list is used")),
  };

  window.renderAgentSteps = (steps) => {
    const box = document.createElement("div");
    box.className = "results arriving";
    box.innerHTML = (steps || []).map((step) => (step.ok && CARDS[step.action] ? CARDS[step.action](step.result) : "")).join("");
    box.hidden = !box.children.length;
    box.querySelectorAll(".result").forEach((result, i) => result.style.setProperty("--i", Math.min(i, 6)));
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
