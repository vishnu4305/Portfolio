(() => {
  const panel = document.getElementById("chat-panel");
  const openBtn = document.getElementById("chat-open");
  const closeBtn = document.getElementById("chat-close");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");
  const log = document.getElementById("chat-log");
  const history = [];

  const show = (open) => {
    panel.hidden = !open;
    openBtn.hidden = open;
    if (open) input.focus();
  };
  openBtn.addEventListener("click", () => show(true));
  closeBtn.addEventListener("click", () => show(false));

  const add = (cls, text) => {
    const p = document.createElement("p");
    p.className = cls;
    p.textContent = text;           // textContent: model output is never parsed as HTML
    log.appendChild(p);
    log.scrollTop = log.scrollHeight;
    return p;
  };

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    add("me", text);
    history.push({ role: "user", content: text });
    const pending = add("bot", "Thinking…");
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: history.slice(-8) }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Please keep questions under 600 characters.");
      pending.textContent = data.reply;
      history.push({ role: "assistant", content: data.reply });
    } catch (err) {
      pending.textContent = err.message;
      history.pop();                 // let the visitor retry the same question
    }
  });
})();
