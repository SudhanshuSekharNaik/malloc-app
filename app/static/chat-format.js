// Turns the assistant's Markdown into safe HTML. Model output is untrusted, so it is
// sanitised, and images are removed because loading one could leak chat text in its URL.
const CHAT_HTML = {
  ALLOWED_TAGS: ["p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "strong", "em", "del", "ul", "ol", "li",
    "blockquote", "code", "pre", "a", "table", "thead", "tbody", "tr", "th", "td"],
  ALLOWED_ATTR: ["href", "start"],
};

function formatChatReply(markdown) {
  const box = document.createElement("div");
  box.className = "chat-markdown";
  box.innerHTML = DOMPurify.sanitize(marked.parse(markdown, { breaks: true }), CHAT_HTML);
  box.querySelectorAll("a").forEach((link) => {
    link.target = "_blank";
    link.rel = "noopener noreferrer";
  });
  box.querySelectorAll("table").forEach((table) => {
    const scroller = document.createElement("div");
    scroller.className = "chat-table";
    table.replaceWith(scroller);
    scroller.append(table);
  });
  return box.outerHTML;
}
