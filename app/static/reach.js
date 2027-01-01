// The Reach out screen: read a company's site, pick a contact, review the message, send it once.
// Uses escapeHtml, icon, showToast, formatDay, loadJobs and switchTab from app.js.
(() => {
  const $ = (id) => document.getElementById(id);
  const attr = (text) => escapeHtml(String(text)).replace(/"/g, "&quot;");
  const box = $("reach-result"), draftBox = $("reach-draft"), form = $("reach-form");
  const KINDS = { careers: "Careers inbox", person: "Another address", general: "General inbox" };
  let found = null, draft = null;  // draft: { url, extra, kind }

  async function post(path, body) {
    const resp = await fetch(`/reach/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    const data = await resp.json().catch(() => ({}));
    if (resp.ok) return data;
    const error = new Error(typeof data.detail === "string" ? data.detail : "Check the email address, subject and message.");
    error.status = resp.status;
    throw error;
  }
  const page = (url, label) => {
    let path = url;
    try { path = new URL(url).pathname.replace(/\/$/, "") || "the home page"; } catch { /* shown as it is */ }
    return /^https?:/i.test(url) ? `<a href="${attr(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label || `Found on ${path}`)}</a>` : "";
  };
  const item = (title, body, tag = "", kind = "") => `<div class="item"><div><h4>${escapeHtml(title)}</h4>${body}</div>${tag ? `<span class="tag ${kind}">${escapeHtml(tag)}</span>` : ""}</div>`;

  // --- 1. Read the company ---------------------------------------------------
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = $("btn-reach-find");
    button.disabled = true;
    found = draft = null;
    draftBox.innerHTML = "";
    box.innerHTML = `<p class="shimmer">Reading the company's website</p>`;
    try {
      found = await post("find", { website: $("reach-website").value });
      showCompany();
    } catch (err) {
      box.innerHTML = `<p class="bad">${escapeHtml(err.message)}</p>`;
    } finally {
      button.disabled = false;
    }
  });

  function showCompany() {
    const c = found, advice = { "reach out": ["apply", "Write to them"], "weak fit": ["skip", "Weak fit"], "no resume": ["", "Add your resume"] }[c.advice];
    const why = { "reach out": `${c.matches.length} ${c.matches.length === 1 ? "thing" : "things"} you have done ${c.matches.length === 1 ? "matches" : "match"} what they do.`,
      "weak fit": "Nothing in your resume clearly matches what their site says they do.", "no resume": "Then malloc() can compare it with what they do." }[c.advice];
    // A named person comes before a shared inbox only when the company published that person's address.
    const people = c.people.filter((p) => p.email), named = new Set(people.map((p) => p.email));
    const contacts = [...people.map((p) => ({ ...c.emails.find((e) => e.address === p.email), person: p })), ...c.emails.filter((e) => !named.has(e.address))];
    const others = c.people.filter((p) => !p.email);
    box.innerHTML = `
      <div class="split even">
        <section>
          <h2>${escapeHtml(c.name)}</h2>
          <p>${page(c.website, c.domain)}</p>
          <div class="verdict ${advice[0]}"><b>${advice[1]}</b></div>
          <p class="muted">${why}</p>
          ${c.earlier_contact ? `<p class="note warn">${escapeHtml(c.earlier_contact)}</p>` : ""}
          ${c.matches.map((m) => item(m.point, `<p>They say: "${escapeHtml(m.company_quote)}" ${page(m.source, "Source")}</p><p>Your resume: "${escapeHtml(m.resume_quote)}"</p>`)).join("")}
          ${c.facts.length ? `<details><summary>About the company (${c.facts.length})</summary>${c.facts.map((f) => item(`${f.label}: ${f.value}`, `<p>"${escapeHtml(f.quote)}" ${page(f.source, "Source")}</p>`)).join("")}</details>` : ""}
        </section>
        <section>
          <h2>Who to write to</h2>
          ${contacts.length ? contacts.map((e, i) => `<div class="role-option-card contact"><label><input type="radio" name="reach-contact" value="${i}" ${i ? "" : "checked"}/>
            <span><strong>${escapeHtml(e.person ? `${e.person.name}, ${e.person.title}` : KINDS[e.kind])}</strong><br>${escapeHtml(e.address)}<br>
            <small>${page(e.source)}. ${e.accepts_mail === false ? `<span class="bad">This domain takes no email.</span>` : e.accepts_mail ? "The domain takes email; this inbox isn't tested." : "The domain could not be checked."}${e.own_domain ? "" : " It isn't on the company's own domain."}</small></span></label></div>`).join("")
    : `<p class="muted">No email address is published on the pages malloc() read. It won't guess one.</p>`}
          ${others.length ? `<h3 class="sub">Named on the site, no email published</h3>${others.map((p, i) => item(`${p.name}, ${p.title}`, `<div class="tools">${page(p.source)}<button type="button" class="button small" data-linkedin="${i}">Write a LinkedIn message</button></div>`)).join("")}` : ""}
          <h3 class="sub">Current openings</h3>
          <p>${c.openings.count === null ? (c.careers_page ? `Not listed in a way malloc() can read. ${page(c.careers_page, "Open their careers page")}` : "No careers page found.")
    : c.openings.count ? `${c.openings.count} on their job board. If one fits, apply there first.` : "None on their job board right now, so a direct message makes sense."}</p>
          ${c.openings.jobs.map((j) => item(j.title, `<div class="tools">${page(j.url, "Open")}<button type="button" class="button small" data-ask="Check this job: ${attr(j.url)}" data-shown="${attr(`Check ${j.title}, ${c.name}`)}" onclick="switchTab('tab-chat')">Check</button></div>`)).join("")}
          ${contacts.length ? `<div class="tools"><button type="button" class="button primary" id="btn-reach-draft">${c.advice === "no resume" ? "Add your resume" : "Write the email"}</button></div>` : ""}
        </section>
      </div>`;
    found.contacts = contacts;
    found.others = others;
  }

  // --- 2. Write the message --------------------------------------------------
  async function write(kind, contact, person) {
    const role = $("reach-role").value.trim();
    if (found.advice === "no resume") return switchTab("tab-matcher");
    if (!role) { showToast("Type the kind of role you want", "warning"); return $("reach-role").focus(); }
    await showDraft(() => post("draft", { website: found.website, company: found.name, role, kind, person: person && person.name }), {
      kind, path: "send", to: contact ? contact.address : "", title: kind === "email" ? "Your email" : `LinkedIn message to ${person.name}`,
      extra: { company: found.name, role, domain: found.domain } });
  }

  async function showDraft(load, next) {
    draftBox.innerHTML = `<p class="shimmer">Writing from their site and your resume</p>`;
    draftBox.scrollIntoView({ block: "start" });
    let written, resumes = [];
    try {
      [written, resumes] = await Promise.all([load(), fetch("/reach/resumes").then((r) => (r.ok ? r.json() : []), () => [])]);
    } catch (err) {
      draftBox.innerHTML = `<p class="bad">${escapeHtml(err.message)}</p>`;
      return;
    }
    draft = { ...next, to: written.to || next.to };
    const email = draft.kind === "email";
    draftBox.innerHTML = `
      <h2>${escapeHtml(draft.title)}</h2>
      ${written.check_before_sending.length ? `<div class="note"><p class="bad">Check these before sending</p>${written.check_before_sending.map((r) => `<p class="flag">${escapeHtml(r)}</p>`).join("")}</div>` : ""}
      ${email ? `<label class="field"><span>To</span><input type="email" id="reach-to" value="${attr(draft.to)}"/></label>
      <label class="field"><span>Subject</span><input type="text" id="reach-subject" maxlength="200" value="${attr(written.subject)}"/></label>` : ""}
      <label class="field"><span>Message</span><textarea id="reach-text" rows="${email ? 14 : 7}">${escapeHtml(written.text)}</textarea></label>
      ${written.used.length ? `<details><summary>What this is based on (${written.used.length})</summary>${written.used.map((u) => item(`"${u.company_quote}"`, `<p>${page(u.source, "Their site")}</p><p>Your resume: "${escapeHtml(u.resume_quote)}"</p>`)).join("")}</details>` : ""}
      ${email ? `<label class="field"><span>Attach</span><select id="reach-resume"><option value="">No attachment</option>${resumes.map((r) => `<option value="${r.id}">Resume PDF: ${escapeHtml(r.name)}</option>`).join("")}</select></label>
      <div class="tools"><button type="button" class="button primary" id="btn-reach-send">${state.gmailConnected ? "Send with Gmail" : "Connect Gmail to send"}</button>
        <button type="button" class="button" data-copy-draft>Copy</button><button type="button" class="link" id="btn-reach-sent">I sent it myself</button></div>
      <p class="muted small-text">Read every line first. If they say no or ask you to stop, don't write again.</p>`
    : `<div class="tools"><button type="button" class="button primary" data-copy-draft>Copy message</button></div>`}`;
  }

  // --- 3. Send it, once ------------------------------------------------------
  async function send(sentBy, button, again = false) {
    if (sentBy === "gmail" && !state.gmailConnected) return dom.btnOutreachConnectGmail.click();
    button.disabled = true;
    try {
      const result = await post(draft.path, { to: $("reach-to").value, subject: $("reach-subject").value, text: $("reach-text").value,
        resume_id: $("reach-resume").value || null, sent_by: sentBy, again, ...draft.extra });
      draftBox.innerHTML = `<div class="note good"><p><strong>${sentBy === "gmail" ? "Email sent" : "Saved"}</strong></p>
        <p>${result.follow_up ? `No reply by ${formatDay(result.follow_up)}? Your applications list will remind you to follow up once.` : "That was your one follow-up. Move on to the next company."}</p>
        <button type="button" class="link" onclick="switchTab('tab-jobs')">See applications</button></div>`;
      draft = null;
      loadJobs();
    } catch (err) {
      button.disabled = false;
      if (err.status === 409 && draft.path === "send" && !again) {
        if (confirm(`${err.message} Send another message to this company?`)) send(sentBy, button, true);
      } else {
        showToast(err.message, "error");
      }
    }
  }

  document.addEventListener("click", async (event) => {
    const target = event.target.closest("button");
    if (!target) return;
    if (target.id === "btn-reach-draft") {
      const contact = found.contacts[box.querySelector("[name=reach-contact]:checked").value];
      write("email", contact, contact.person);
    } else if (target.dataset.linkedin) {
      write("linkedin", null, found.others[target.dataset.linkedin]);
    } else if (target.id === "btn-reach-send") {
      send("gmail", target);
    } else if (target.id === "btn-reach-sent") {
      send("me", target);
    } else if (target.hasAttribute("data-copy-draft")) {
      await navigator.clipboard.writeText([$("reach-subject")?.value, $("reach-text").value].filter(Boolean).join("\n\n"));
      showToast("Copied", "success");
    } else if (target.dataset.followUp) {
      const id = target.dataset.followUp;
      switchTab("tab-reach");
      box.innerHTML = "";
      showDraft(() => post(`follow-up/${id}/draft`), { kind: "email", path: `follow-up/${id}/send`, to: "", title: "Your follow-up", extra: {} });
    }
  });
  // Gmail is connected in a popup, so the button changes when it closes.
  window.addEventListener("message", () => setTimeout(() => { const b = $("btn-reach-send"); if (b && state.gmailConnected) b.textContent = "Send with Gmail"; }, 1500));
})();
