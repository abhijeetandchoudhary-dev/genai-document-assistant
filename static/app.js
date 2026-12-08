/**
 * DocuMind — GenAI Document Intelligence Studio Frontend
 */
(() => {
  const state = {
    theme: "dark",
    view: "dashboard",
    documents: [],
    selectedDocIds: new Set(),
    conversations: [],
    activeConvId: null,
    activeSummaryId: null,
    quizQuestions: [],
    ollamaOnline: false,
    models: [],
  };

  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderMarkdown(text) {
    let html = escapeHtml(text || "");
    html = html.replace(/```(\w*)\n([\s\S]*?)```/g, (_, _l, c) => `<pre><code>${c}</code></pre>`);
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/^### (.+)$/gm, "<h4>$1</h4>");
    html = html.replace(/^## (.+)$/gm, "<h3>$1</h3>");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    html = html.replace(/\n/g, "<br>");
    return html;
  }

  /* ── Navigation ─────────────────────────────────────────────────────── */
  function switchView(viewName, event = null) {
    if (viewName === state.view) return;
    window.DocuMindFX.triggerClickReveal(event, "rgba(99, 102, 241, 0.14)", () => {
      state.view = viewName;
      document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
      document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
      if (viewName === "dashboard") loadDashboard();
      if (viewName === "documents") loadDocuments();
      if (viewName === "workspace") { loadDocuments(); loadConversations(); }
      if (viewName === "summarizer" || viewName === "quiz") loadDocuments();
      if (viewName === "settings") { loadHealth(); loadDiagnostics(); }
    });
  }

  /* ── Health & Diagnostics ───────────────────────────────────────────── */
  async function loadHealth() {
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      state.ollamaOnline = Boolean(data.ollama_connected);
      state.models = data.chat_models || data.models || [];

      const badge = $("sidebar-ollama-status");
      const text = $("sidebar-ollama-text");
      badge.classList.toggle("online", state.ollamaOnline);
      badge.classList.toggle("offline", !state.ollamaOnline);
      text.textContent = state.ollamaOnline ? `Ollama • ${data.active_model}` : "Ollama Offline";

      $("set-ollama-url").value = data.ollama_base_url || "http://localhost:11434";
      $("set-embed-model").value = data.embed_model || "nomic-embed-text:latest";
      const sel = $("set-chat-model");
      sel.innerHTML = "";
      const list = state.models.length ? state.models : [data.active_model || "llama3.2:1b"];
      for (const m of list) {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = m;
        if (m === data.active_model) opt.selected = true;
        sel.appendChild(opt);
      }
    } catch {
      $("sidebar-ollama-text").textContent = "Server Error";
    }
  }

  async function loadDiagnostics() {
    try {
      const res = await fetch("/api/diagnostics");
      const d = await res.json();
      $("diagnostics-body").innerHTML = `
        <div class="list-row"><span>Operating System</span><strong>${escapeHtml(d.os)}</strong></div>
        <div class="list-row"><span>Python Version</span><strong>${escapeHtml(d.python_version)}</strong></div>
        <div class="list-row"><span>SQLite Index Size</span><strong>${d.db_size_kb} KB</strong></div>
        <div class="list-row"><span>Uploaded Files Size</span><strong>${d.uploads_size_mb} MB</strong></div>
        <div class="list-row"><span>Indexed Chunks</span><strong>${d.stats.total_chunks}</strong></div>
      `;
    } catch {}
  }

  /* ── Dashboard ──────────────────────────────────────────────────────── */
  async function loadDashboard() {
    try {
      const res = await fetch("/api/dashboard");
      const d = await res.json();
      $("kpi-docs").textContent = d.stats.total_documents;
      $("kpi-chunks").textContent = d.stats.total_chunks;
      $("kpi-convs").textContent = d.stats.total_conversations;
      $("kpi-quizzes").textContent = d.stats.total_quizzes;

      const docsEl = $("dash-recent-docs");
      if (!d.recent_documents.length) {
        docsEl.innerHTML = `<div class="empty-state">No documents uploaded yet.</div>`;
      } else {
        docsEl.innerHTML = d.recent_documents
          .map(
            (doc) => `
          <div class="list-row">
            <span><strong>${escapeHtml(doc.filename)}</strong> (${doc.pages}p)</span>
            <span class="badge">${escapeHtml(doc.collection)}</span>
          </div>`
          )
          .join("");
      }

      const actEl = $("dash-recent-activity");
      const items = [
        ...d.recent_conversations.map((c) => `💬 Chat: ${escapeHtml(c.title)}`),
        ...d.recent_quizzes.map((q) => `◎ Quiz (${escapeHtml(q.filename)}): ${q.score}/${q.total}`),
      ];
      actEl.innerHTML = items.length
        ? items.map((t) => `<div class="list-row"><span>${t}</span></div>`).join("")
        : `<div class="empty-state">Start a conversation or quiz to see activity.</div>`;
    } catch {}
  }

  /* ── Upload with Agentic Pipeline Visualization ─────────────────────── */
  function setPipelineStep(stepName) {
    const bar = $("ingest-pipeline");
    bar.classList.remove("hidden");
    const order = ["extract", "ocr", "chunk", "embed", "done"];
    const idx = order.indexOf(stepName);
    bar.querySelectorAll(".p-step").forEach((el) => {
      const sIdx = order.indexOf(el.dataset.step);
      el.classList.toggle("done", sIdx < idx || stepName === "done");
      el.classList.toggle("active", sIdx === idx && stepName !== "done");
    });
  }

  async function handleFileUpload(fileList, collection = "General", enableOcr = true) {
    if (!fileList || !fileList.length) return;
    const form = new FormData();
    for (const f of fileList) form.append("files", f);
    form.append("collection", collection);
    form.append("enable_ocr", String(enableOcr));

    setPipelineStep("extract");
    const t1 = setTimeout(() => setPipelineStep("ocr"), 350);
    const t2 = setTimeout(() => setPipelineStep("chunk"), 700);
    const t3 = setTimeout(() => setPipelineStep("embed"), 1100);

    try {
      const res = await fetch("/api/documents/upload", { method: "POST", body: form });
      clearTimeout(t1); clearTimeout(t2); clearTimeout(t3);
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Upload failed" }));
        alert(err.detail || "Upload failed");
        $("ingest-pipeline").classList.add("hidden");
        return;
      }
      setPipelineStep("done");
      setTimeout(() => $("ingest-pipeline").classList.add("hidden"), 1800);
      await loadDocuments();
      await loadDashboard();
    } catch (e) {
      alert(`Upload error: ${e.message}`);
      $("ingest-pipeline").classList.add("hidden");
    }
  }

  /* ── Documents & Semantic Search ────────────────────────────────────── */
  async function loadDocuments() {
    const search = $("doc-search-input")?.value || "";
    const collection = $("doc-collection-filter")?.value || "All";
    const params = new URLSearchParams({ search, collection });
    try {
      const res = await fetch(`/api/documents?${params.toString()}`);
      const data = await res.json();
      state.documents = data.documents || [];

      // Populate collection filter
      const colSel = $("doc-collection-filter");
      const currentCol = colSel.value;
      colSel.innerHTML = (data.collections || ["All"]).map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
      if ([...colSel.options].some((o) => o.value === currentCol)) colSel.value = currentCol;

      // Render document cards
      const grid = $("docs-grid");
      if (!state.documents.length) {
        grid.innerHTML = `<div class="empty-state panel">No documents match your filter. Upload a PDF or TXT file above.</div>`;
      } else {
        grid.innerHTML = "";
        for (const doc of state.documents) {
          const card = document.createElement("div");
          card.className = "doc-card";
          const ocrNote = doc.ocr_pages?.length ? ` • OCR: p.${doc.ocr_pages.join(",")}` : "";
          card.innerHTML = `
            <div class="doc-card-top">
              <div class="doc-name">${escapeHtml(doc.filename)}</div>
              <span class="badge">${escapeHtml(doc.file_type)}</span>
            </div>
            <div class="doc-meta">${doc.pages} page(s) • ${doc.characters.toLocaleString()} chars • ${escapeHtml(doc.collection)}${ocrNote}</div>
            <div class="doc-actions">
              <a class="btn-subtle" href="/api/documents/${doc.id}/file" target="_blank">View</a>
              <button class="btn-subtle btn-rename">Rename</button>
              <button class="btn-subtle btn-del">Delete</button>
            </div>
          `;
          card.querySelector(".btn-rename").addEventListener("click", async () => {
            const next = prompt("New document name:", doc.filename);
            if (!next || !next.trim()) return;
            await fetch(`/api/documents/${doc.id}`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ filename: next.trim() }),
            });
            loadDocuments();
          });
          card.querySelector(".btn-del").addEventListener("click", async () => {
            window.DocuMindFX.disintegrateElement(card);
            await fetch(`/api/documents/${doc.id}`, { method: "DELETE" });
            state.selectedDocIds.delete(doc.id);
            setTimeout(() => { loadDocuments(); loadDashboard(); }, 180);
          });
          grid.appendChild(card);
        }
      }

      // Sync dropdowns & scope pills
      populateDocSelects();
      renderScopePills();
    } catch {}
  }

  function populateDocSelects() {
    const targets = [$("sum-doc-select"), $("quiz-doc-select")];
    for (const sel of targets) {
      if (!sel) continue;
      const prev = sel.value;
      sel.innerHTML = state.documents.length
        ? state.documents.map((d) => `<option value="${d.id}">${escapeHtml(d.filename)}</option>`).join("")
        : `<option value="">No documents uploaded</option>`;
      if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
    }
  }

  function renderScopePills() {
    const container = $("doc-scope-pills");
    if (!container) return;
    if (!state.documents.length) {
      container.innerHTML = `<span class="muted">Upload a document first</span>`;
      return;
    }
    container.innerHTML = "";
    const allPill = document.createElement("button");
    allPill.type = "button";
    allPill.className = `scope-pill${state.selectedDocIds.size === 0 ? " active" : ""}`;
    allPill.textContent = "All Documents";
    allPill.addEventListener("click", () => {
      state.selectedDocIds.clear();
      renderScopePills();
    });
    container.appendChild(allPill);

    for (const doc of state.documents) {
      const pill = document.createElement("button");
      pill.type = "button";
      pill.className = `scope-pill${state.selectedDocIds.has(doc.id) ? " active" : ""}`;
      pill.textContent = doc.filename;
      pill.addEventListener("click", () => {
        if (state.selectedDocIds.has(doc.id)) state.selectedDocIds.delete(doc.id);
        else state.selectedDocIds.add(doc.id);
        renderScopePills();
      });
      container.appendChild(pill);
    }
  }

  async function runSemanticSearch() {
    const q = $("semantic-query-input").value.trim();
    const out = $("semantic-results");
    if (!q) return;
    out.innerHTML = `<div class="muted">Searching vector index...</div>`;
    const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
    const data = await res.json();
    if (!data.results?.length) {
      out.innerHTML = `<div class="empty-state">No matching passages found.</div>`;
      return;
    }
    out.innerHTML = data.results
      .map(
        (r) => `
      <div class="list-row" style="flex-direction:column;align-items:flex-start;gap:6px;">
        <div style="display:flex;justify-content:space-between;width:100%;">
          <a class="cite-chip" href="/api/documents/${r.doc_id}/file#page=${r.page_number}" target="_blank">
            📄 ${escapeHtml(r.filename)} • Page ${r.page_number}
          </a>
          <span class="badge">Score ${(r.score * 100).toFixed(0)}%</span>
        </div>
        <div class="muted">${escapeHtml(r.content)}</div>
      </div>`
      )
      .join("");
  }

  /* ── AI Workspace (Conversations & RAG Stream) ──────────────────────── */
  async function loadConversations() {
    const res = await fetch("/api/conversations");
    const data = await res.json();
    state.conversations = data.conversations || [];
    const list = $("conv-list");
    if (!state.conversations.length) {
      list.innerHTML = `<div class="empty-state">No conversations yet.</div>`;
      return;
    }
    list.innerHTML = "";
    for (const c of state.conversations) {
      const item = document.createElement("div");
      item.className = `conv-item${state.activeConvId === c.id ? " active" : ""}`;
      item.innerHTML = `
        <span class="conv-title">${escapeHtml(c.title)}</span>
        <button class="btn-subtle btn-conv-rename" title="Rename">✎</button>
        <button class="btn-subtle btn-conv-del" title="Delete">🗑</button>
      `;
      item.querySelector(".conv-title").addEventListener("click", () => openConversation(c.id));
      item.querySelector(".btn-conv-rename").addEventListener("click", async (e) => {
        e.stopPropagation();
        const title = prompt("Rename conversation:", c.title);
        if (!title || !title.trim()) return;
        await fetch(`/api/conversations/${c.id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title: title.trim() }),
        });
        loadConversations();
      });
      item.querySelector(".btn-conv-del").addEventListener("click", async (e) => {
        e.stopPropagation();
        window.DocuMindFX.disintegrateElement(item);
        await fetch(`/api/conversations/${c.id}`, { method: "DELETE" });
        if (state.activeConvId === c.id) {
          state.activeConvId = null;
          renderChatMessages([]);
        }
        setTimeout(loadConversations, 180);
      });
      list.appendChild(item);
    }
  }

  async function openConversation(convId) {
    const res = await fetch(`/api/conversations/${convId}`);
    if (!res.ok) return;
    const conv = await res.json();
    state.activeConvId = conv.id;
    renderChatMessages(conv.messages || []);
    loadConversations();
  }

  function renderChatMessages(messages) {
    const container = $("chat-messages");
    if (!messages.length) {
      container.innerHTML = `
        <div class="empty-chat">
          <h3>Ask anything about your documents</h3>
          <p>Answers are strictly grounded in retrieved chunks with clickable page-level citations.</p>
          <div class="suggested-qs" id="suggested-qs">
            <button class="suggest-pill momentum-btn">What is the main objective of this document?</button>
            <button class="suggest-pill momentum-btn">List the key findings or conclusions.</button>
            <button class="suggest-pill momentum-btn">What limitations or risks are mentioned?</button>
          </div>
        </div>`;
      container.querySelectorAll(".suggest-pill").forEach((b) =>
        b.addEventListener("click", () => sendRagQuestion(b.textContent))
      );
      return;
    }
    container.innerHTML = "";
    for (const m of messages) appendChatMessage(m.role, m.content, m.citations || []);
  }

  function appendChatMessage(role, content, citations = []) {
    const container = $("chat-messages");
    const empty = container.querySelector(".empty-chat");
    if (empty) empty.remove();

    const wrap = document.createElement("div");
    wrap.className = `chat-msg ${role}`;
    const bubble = document.createElement("div");
    bubble.className = "chat-bubble";
    bubble.innerHTML = renderMarkdown(content);
    wrap.appendChild(bubble);

    const citesDiv = document.createElement("div");
    citesDiv.className = "citations-row";
    renderCitationChips(citesDiv, citations);
    wrap.appendChild(citesDiv);

    container.appendChild(wrap);
    container.scrollTop = container.scrollHeight;
    return { bubble, citesDiv };
  }

  function renderCitationChips(container, citations) {
    if (!citations || !citations.length) return;
    container.innerHTML = citations
      .map(
        (c) => `
      <a class="cite-chip" href="/api/documents/${c.doc_id}/file#page=${c.page_number}" target="_blank" title="${escapeHtml(c.passage)}">
        📄 ${escapeHtml(c.filename)} · p.${c.page_number}
      </a>`
      )
      .join("");
  }

  async function sendRagQuestion(questionText) {
    const q = questionText.trim();
    if (!q) return;
    $("rag-chat-input").value = "";
    appendChatMessage("user", q);
    const { bubble, citesDiv } = appendChatMessage("assistant", "Thinking...");

    const statusBar = $("rag-agentic-status");
    const statusText = $("rag-agentic-text");
    statusBar.classList.remove("hidden");
    statusText.textContent = "Searching vector index & grounding citations...";

    let full = "";
    try {
      const res = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_id: state.activeConvId,
          question: q,
          doc_ids: [...state.selectedDocIds],
        }),
      });
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const p of parts) {
          if (!p.startsWith("data: ")) continue;
          const payload = JSON.parse(p.slice(6));
          if (payload.meta) {
            state.activeConvId = payload.meta.conversation_id;
            renderCitationChips(citesDiv, payload.meta.citations);
            statusText.textContent = "Streaming grounded response...";
          }
          if (payload.token) {
            full += payload.token;
            bubble.innerHTML = renderMarkdown(full);
            $("chat-messages").scrollTop = $("chat-messages").scrollHeight;
          }
          if (payload.error) {
            bubble.innerHTML = renderMarkdown(payload.error);
          }
        }
      }
    } catch (e) {
      bubble.innerHTML = renderMarkdown(`Connection error: ${e.message}`);
    } finally {
      statusBar.classList.add("hidden");
      loadConversations();
    }
  }

  /* ── Summarization Studio ───────────────────────────────────────────── */
  async function generateSummary() {
    const docId = $("sum-doc-select").value;
    if (!docId) return alert("Upload a document first.");
    const style = $("sum-style-select").value;
    $("summary-output").innerHTML = `<div class="muted">Generating ${style} summary locally...</div>`;
    $("summary-export-btns").classList.add("hidden");

    const res = await fetch("/api/summaries", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ doc_id: docId, style }),
    });
    const data = await res.json();
    if (!res.ok) {
      $("summary-output").innerHTML = `<div class="empty-state">${escapeHtml(data.detail || "Failed")}</div>`;
      return;
    }
    state.activeSummaryId = data.summary.id;
    $("summary-title").textContent = `${data.summary.filename} — ${style.toUpperCase()}`;
    $("summary-output").innerHTML = renderMarkdown(data.summary.content);
    $("summary-export-btns").classList.remove("hidden");
  }

  /* ── Quiz & Learning Studio (3D Flip Cards) ──────────────────────────── */
  async function generateQuiz() {
    const docId = $("quiz-doc-select").value;
    if (!docId) return alert("Upload a document first.");
    const grid = $("quiz-cards-grid");
    grid.innerHTML = `<div class="empty-state panel">Generating grounded quiz questions...</div>`;
    $("quiz-footer").classList.add("hidden");
    $("quiz-score-pill").textContent = "Score: —";

    const res = await fetch("/api/quiz/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        doc_id: docId,
        count: parseInt($("quiz-count-input").value || "3", 10),
        difficulty: $("quiz-diff-select").value,
        q_type: $("quiz-type-select").value,
        topic: $("quiz-topic-input").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      grid.innerHTML = `<div class="empty-state panel">${escapeHtml(data.detail || "Quiz generation failed")}</div>`;
      return;
    }

    state.quizQuestions = data.questions || [];
    grid.innerHTML = "";
    state.quizQuestions.forEach((q, idx) => {
      const card = document.createElement("div");
      card.className = "quiz-flip-card";
      const optsHtml =
        q.options && q.options.length
          ? `<div class="quiz-options">${q.options
              .map(
                (o) => `
              <label class="quiz-opt">
                <input type="radio" name="quiz_q_${idx}" value="${escapeHtml(o)}" />
                <span>${escapeHtml(o)}</span>
              </label>`
              )
              .join("")}</div>`
          : `<input type="text" class="input" id="quiz_text_${idx}" placeholder="Type your short answer..." />`;

      card.innerHTML = `
        <div class="quiz-flip-inner">
          <div class="quiz-face quiz-front">
            <div>
              <span class="badge">Q${idx + 1} • ${escapeHtml(q.type)}</span>
              <p style="font-weight:600;margin:10px 0;">${escapeHtml(q.question)}</p>
              ${optsHtml}
            </div>
            <button type="button" class="btn-subtle momentum-btn btn-flip">Reveal Answer &amp; Citation ↻</button>
          </div>
          <div class="quiz-face quiz-back">
            <div>
              <span class="badge">Answer • Page ${q.page_number}</span>
              <p style="font-weight:700;margin:10px 0;">${escapeHtml(q.answer)}</p>
              <p class="muted">${escapeHtml(q.explanation)}</p>
            </div>
            <button type="button" class="btn-subtle momentum-btn btn-flip">Back to Question ↻</button>
          </div>
        </div>
      `;
      card.querySelectorAll(".btn-flip").forEach((b) =>
        b.addEventListener("click", () => card.classList.toggle("flipped"))
      );
      grid.appendChild(card);
    });
    $("quiz-footer").classList.remove("hidden");
  }

  async function submitQuiz() {
    if (!state.quizQuestions.length) return;
    let score = 0;
    state.quizQuestions.forEach((q, idx) => {
      const checked = document.querySelector(`input[name="quiz_q_${idx}"]:checked`);
      const textInput = document.getElementById(`quiz_text_${idx}`);
      const userAns = (checked ? checked.value : textInput?.value || "").trim().toLowerCase();
      const target = q.answer.trim().toLowerCase();
      if (userAns && (userAns === target || target.includes(userAns) || userAns.includes(target))) {
        score += 1;
      }
    });
    const total = state.quizQuestions.length;
    $("quiz-score-pill").textContent = `Score: ${score} / ${total}`;
    await fetch("/api/quiz/attempt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        doc_id: $("quiz-doc-select").value,
        difficulty: $("quiz-diff-select").value,
        score,
        total,
      }),
    });
    loadDashboard();
  }

  /* ── Bind Events ────────────────────────────────────────────────────── */
  function bindEvents() {
    document.querySelectorAll(".nav-item").forEach((b) =>
      b.addEventListener("click", (e) => switchView(b.dataset.view, e))
    );
    document.querySelectorAll("[data-goto]").forEach((b) =>
      b.addEventListener("click", (e) => switchView(b.dataset.goto, e))
    );

    $("btn-theme-toggle").addEventListener("click", (e) => {
      const next = state.theme === "dark" ? "light" : "dark";
      const color = next === "light" ? "rgba(246, 248, 251, 0.9)" : "rgba(10, 12, 16, 0.9)";
      window.DocuMindFX.triggerClickReveal(e, color, () => {
        state.theme = next;
        document.documentElement.setAttribute("data-theme", next);
        e.currentTarget.textContent = next === "dark" ? "☀️ Light" : "🌙 Dark";
      });
    });

    $("btn-fx-toggle").addEventListener("click", (e) => {
      const next = !window.DocuMindFX.isEnabled();
      window.DocuMindFX.setEnabled(next);
      e.currentTarget.classList.toggle("active", next);
    });

    $("quick-upload-input").addEventListener("change", (e) => handleFileUpload(e.target.files));
    $("docs-upload-input").addEventListener("change", (e) =>
      handleFileUpload(e.target.files, $("doc-collection-input").value, $("doc-ocr-toggle").checked)
    );
    $("doc-search-input").addEventListener("input", loadDocuments);
    $("doc-collection-filter").addEventListener("change", loadDocuments);
    $("btn-semantic-search").addEventListener("click", runSemanticSearch);

    $("btn-new-conv").addEventListener("click", () => {
      state.activeConvId = null;
      renderChatMessages([]);
      loadConversations();
    });
    $("rag-chat-form").addEventListener("submit", (e) => {
      e.preventDefault();
      sendRagQuestion($("rag-chat-input").value);
    });
    document.querySelectorAll(".suggest-pill").forEach((b) =>
      b.addEventListener("click", () => sendRagQuestion(b.textContent))
    );

    $("btn-generate-summary").addEventListener("click", generateSummary);
    $("btn-export-txt").addEventListener("click", () => {
      if (state.activeSummaryId) window.open(`/api/summaries/${state.activeSummaryId}/export?fmt=txt`, "_blank");
    });
    $("btn-export-pdf").addEventListener("click", () => {
      if (state.activeSummaryId) window.open(`/api/summaries/${state.activeSummaryId}/export?fmt=pdf`, "_blank");
    });

    $("btn-generate-quiz").addEventListener("click", generateQuiz);
    $("btn-submit-quiz").addEventListener("click", submitQuiz);

    $("btn-save-settings").addEventListener("click", async () => {
      await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ollama_base_url: $("set-ollama-url").value,
          ollama_model: $("set-chat-model").value,
          embed_model: $("set-embed-model").value,
        }),
      });
      await loadHealth();
      await loadDiagnostics();
    });
  }

  async function init() {
    bindEvents();
    window.DocuMindFX.initLiquidCursor();
    window.DocuMindFX.initClickMomentum();
    await loadHealth();
    await loadDashboard();
    await loadDocuments();
  }

  init();
})();
