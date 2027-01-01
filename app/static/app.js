/**
 * Memora — Intelligent Career & Memory Engine
 * Client Application Logic
 */

// ============================================================================
// State Management
// ============================================================================
const state = {
  conversationId: localStorage.getItem("memora_conv_id") || null,
  isRecording: false,
  mediaRecorder: null,
  audioChunks: [],
  selectedImageFile: null,
  recordingStartTime: null,
  recordingTimerInterval: null,
  memories: [],
  activeMemoryFilter: "all",
  resumes: [],
  activeResumeId: null,
  jobs: [],
  dueJobs: [],
  activeJobFilter: "all",
  activeJobSort: "newest",
  lastAtsResult: null,
  outreachParsedJD: null,
  outreachSelectedRole: null,
  outreachDraft: null,
  gmailConnected: false
};

// Older versions kept a guessable user ID here. The server now uses a private cookie.
localStorage.removeItem("memora_user_id");

// ============================================================================
// DOM Element Cache
// ============================================================================
const dom = {
  // Sidebar & Navigation
  convIdDisplay: document.getElementById("conv-id-display"),
  btnNewChat: document.getElementById("btn-new-chat"),
  btnSwitchUser: document.getElementById("btn-switch-user"),
  serverStatus: document.getElementById("server-status"),
  navItems: document.querySelectorAll(".nav-item"),
  tabPanes: document.querySelectorAll(".tab-pane"),
  currentTabTitle: document.getElementById("current-tab-title"),
  currentTabSubtitle: document.getElementById("current-tab-subtitle"),
  memoryCountBadge: document.getElementById("memory-count-badge"),
  jobsDueBadge: document.getElementById("jobs-due-badge"),
  
  // Chat
  chatMessages: document.getElementById("chat-messages"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  chatSuggestions: document.getElementById("chat-suggestion-chips"),
  btnVoiceRecord: document.getElementById("btn-voice-record"),
  voiceRecordingBar: document.getElementById("voice-recording-bar"),
  recordingTimer: document.getElementById("recording-timer"),
  btnStopVoice: document.getElementById("btn-stop-voice"),
  btnAttachImage: document.getElementById("btn-attach-image"),
  imageFileInput: document.getElementById("image-file-input"),
  mediaPreview: document.getElementById("media-preview"),
  previewContent: document.getElementById("preview-content"),
  btnCancelMedia: document.getElementById("btn-cancel-media"),
  
  // Memory Vault
  memoriesGrid: document.getElementById("memories-grid"),
  btnRefreshMemories: document.getElementById("btn-refresh-memories"),
  memorySearchInput: document.getElementById("memory-search-input"),
  memoryFilterPills: document.getElementById("memory-filter-pills"),
  countAllMemories: document.getElementById("count-all-memories"),
  countSemanticMemories: document.getElementById("count-semantic-memories"),
  countEpisodicMemories: document.getElementById("count-episodic-memories"),
  
  // Matcher
  resumeSelectPicker: document.getElementById("resume-select-picker"),
  btnDeleteActiveResume: document.getElementById("btn-delete-active-resume"),
  resumeDropzone: document.getElementById("resume-dropzone"),
  resumeFileInput: document.getElementById("resume-file-input"),
  resumeTitleInput: document.getElementById("resume-title-input"),
  matcherResumeText: document.getElementById("matcher-resume-text"),
  btnSaveResume: document.getElementById("btn-save-resume"),
  
  // Suggested Resume Edits

  // ATS Checker
  atsResumeSelectPicker: document.getElementById("ats-resume-select-picker"),
  atsResumeDropzone: document.getElementById("ats-resume-dropzone"),
  atsResumeFileInput: document.getElementById("ats-resume-file-input"),
  atsResumeText: document.getElementById("ats-resume-text"),
  btnRunAtsCheck: document.getElementById("btn-run-ats-check"),
  atsEmptyState: document.getElementById("ats-empty-state"),
  atsLoadingState: document.getElementById("ats-loading-state"),
  atsResultsView: document.getElementById("ats-results-view"),
  atsScoreVal: document.getElementById("ats-score-val"),
  atsGaugeCircle: document.getElementById("ats-gauge-circle"),
  atsVerdictPill: document.getElementById("ats-verdict-pill"),
  atsL1Val: document.getElementById("ats-l1-val"),
  atsL2Val: document.getElementById("ats-l2-val"),
  atsRuleChecksList: document.getElementById("ats-rule-checks-list"),
  atsMlChecksList: document.getElementById("ats-ml-checks-list"),
  atsRecommendationsList: document.getElementById("ats-recommendations-list"),

  // Authenticity Checker

  // Company Insights

  // Jobs Tracker
  jobsAlertBanner: document.getElementById("jobs-alert-banner"),
  jobsAlertText: document.getElementById("jobs-alert-text"),
  jobsList: document.getElementById("jobs-list"),
  jobSearchInput: document.getElementById("job-search-input"),
  jobStatusFilter: document.getElementById("job-status-filter"),
  jobSortSelect: document.getElementById("job-sort-select"),
  btnOpenJobModal: document.getElementById("btn-open-job-modal"),
  jobModal: document.getElementById("job-modal"),
  btnCloseModal: document.getElementById("btn-close-modal"),
  btnCancelModal: document.getElementById("btn-cancel-modal"),
  jobForm: document.getElementById("job-form"),
  
  // Stats
  statTotalJobs: document.getElementById("stat-total-jobs"),
  statActiveJobs: document.getElementById("stat-active-jobs"),
  statOfferJobs: document.getElementById("stat-offer-jobs"),
  statRejectedJobs: document.getElementById("stat-rejected-jobs"),
  statDueJobs: document.getElementById("stat-due-jobs"),
  
  // Modals
  profileModal: document.getElementById("profile-modal"),
  btnCloseProfileModal: document.getElementById("btn-close-profile-modal"),
  btnDeleteMyData: document.getElementById("btn-delete-my-data"),
  
  editMemoryModal: document.getElementById("edit-memory-modal"),
  btnCloseEditMemory: document.getElementById("btn-close-edit-memory"),
  btnCancelEditMemory: document.getElementById("btn-cancel-edit-memory"),
  editMemoryForm: document.getElementById("edit-memory-form"),
  editMemoryId: document.getElementById("edit-memory-id"),
  editMemoryContent: document.getElementById("edit-memory-content"),
  editMemoryImportance: document.getElementById("edit-memory-importance"),
  

  // Apply via Email (Outreach)
  outreachHeaderAuthPill: document.getElementById("outreach-header-auth-pill"),
  outreachAuthIndicatorDot: document.getElementById("outreach-auth-indicator-dot"),
  outreachHeaderAuthText: document.getElementById("outreach-header-auth-text"),
  outreachStep1Indicator: document.getElementById("outreach-step1-indicator"),
  outreachStep2Indicator: document.getElementById("outreach-step2-indicator"),
  outreachStep3Indicator: document.getElementById("outreach-step3-indicator"),
  outreachStep4Indicator: document.getElementById("outreach-step4-indicator"),
  btnOutreachPresetRayo: document.getElementById("btn-outreach-preset-rayo"),
  outreachResumeSelectPicker: document.getElementById("outreach-resume-select-picker"),
  outreachUrlInput: document.getElementById("outreach-url-input"),
  btnOutreachFetchUrl: document.getElementById("btn-outreach-fetch-url"),
  outreachJdText: document.getElementById("outreach-jd-text"),
  btnParseOutreach: document.getElementById("btn-parse-outreach"),
  outreachStep2Panel: document.getElementById("outreach-step2-panel"),
  outreachStep2Empty: document.getElementById("outreach-step2-empty"),
  outreachStep2Content: document.getElementById("outreach-step2-content"),
  outreachFieldCompany: document.getElementById("outreach-field-company"),
  outreachFieldEmail: document.getElementById("outreach-field-email"),
  outreachEmailMissingNote: document.getElementById("outreach-email-missing-note"),
  outreachFieldPhone: document.getElementById("outreach-field-phone"),
  outreachFieldLocation: document.getElementById("outreach-field-location"),
  outreachFieldExp: document.getElementById("outreach-field-exp"),
  outreachFieldDays: document.getElementById("outreach-field-days"),
  outreachRoleRecommendationBox: document.getElementById("outreach-role-recommendation-box"),
  outreachRoleRecommendationText: document.getElementById("outreach-role-recommendation-text"),
  outreachRoleOptionsContainer: document.getElementById("outreach-role-options-container"),
  outreachApplicantName: document.getElementById("outreach-applicant-name"),
  outreachCustomInstructions: document.getElementById("outreach-custom-instructions"),
  btnDraftOutreach: document.getElementById("btn-draft-outreach"),
  outreachStep3Empty: document.getElementById("outreach-step3-empty"),
  outreachStep3Loading: document.getElementById("outreach-step3-loading"),
  outreachStep3Content: document.getElementById("outreach-step3-content"),
  outreachEmailSubject: document.getElementById("outreach-email-subject"),
  outreachEmailBody: document.getElementById("outreach-email-body"),
  outreachClicheStatusTag: document.getElementById("outreach-cliche-status-tag"),
  outreachFabricationAuditBox: document.getElementById("outreach-fabrication-audit-box"),
  outreachFabricationSummaryTag: document.getElementById("outreach-fabrication-summary-tag"),
  outreachFabricationFlagsList: document.getElementById("outreach-fabrication-flags-list"),
  outreachAiDetectorBox: document.getElementById("outreach-ai-detector-box"),
  outreachDetectorScoreText: document.getElementById("outreach-detector-score-text"),
  outreachEmailRecipientConfirm: document.getElementById("outreach-email-recipient-confirm"),
  outreachAuthCardDot: document.getElementById("outreach-auth-card-dot"),
  outreachAuthCardStatus: document.getElementById("outreach-auth-card-status"),
  outreachAuthCardDesc: document.getElementById("outreach-auth-card-desc"),
  btnOutreachConnectGmail: document.getElementById("btn-outreach-connect-gmail"),
  btnOutreachDisconnectGmail: document.getElementById("btn-outreach-disconnect-gmail"),
  outreachAttachResumeCheckbox: document.getElementById("outreach-attach-resume-checkbox"),
  outreachLogTrackerCheckbox: document.getElementById("outreach-log-tracker-checkbox"),
  btnSendOutreach: document.getElementById("btn-send-outreach"),
  outreachSendResultCard: document.getElementById("outreach-send-result-card"),
  outreachResultMsgId: document.getElementById("outreach-result-msg-id"),
  outreachResultTimestamp: document.getElementById("outreach-result-timestamp"),
  outreachResultRecipient: document.getElementById("outreach-result-recipient"),
  btnOutreachGotoTracker: document.getElementById("btn-outreach-goto-tracker"),
  
  // Toast
  toastContainer: document.getElementById("toast-container")
};

// ============================================================================
// Initialization
// ============================================================================
document.addEventListener("DOMContentLoaded", () => {
  renderUserInfo();
  setupNavigation();
  setupProfileModal();
  setupChatHandlers();
  setupVoiceAndMedia();
  setupMemoryVaultHandlers();
  setupMatcherHandlers();
  setupAtsCheckerHandlers();
  setupOutreachHandlers();
  setupJobHandlers();
  checkHealth();
  
  // Load initial data
  loadMemories();
  loadResumes();
  loadJobs();
  checkGmailStatus();
  switchTab("tab-chat");
  
  // Poll health and due follow-ups periodically
  setInterval(checkHealth, 30000);
});

function renderUserInfo() {
  if (dom.convIdDisplay) dom.convIdDisplay.textContent = state.conversationId ? state.conversationId.substring(0, 8) + '...' : "(new)";
}

// ============================================================================
// Navigation & Tabs (Desktop Sidebar + Mobile Drawer & Bottom Bar)
// ============================================================================
function setupNavigation() {
  const sidebar = document.getElementById("main-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const btnToggle = document.getElementById("btn-toggle-sidebar");
  const btnClose = document.getElementById("btn-close-sidebar");
  const mobileNavBtns = document.querySelectorAll(".mobile-nav-btn");

  function closeMobileSidebar() {
    if (sidebar) sidebar.classList.remove("mobile-open");
    if (backdrop) backdrop.classList.remove("active");
  }

  function openMobileSidebar() {
    if (sidebar) sidebar.classList.add("mobile-open");
    if (backdrop) backdrop.classList.add("active");
  }

  if (btnToggle) {
    btnToggle.addEventListener("click", () => {
      if (sidebar && sidebar.classList.contains("mobile-open")) {
        closeMobileSidebar();
      } else {
        openMobileSidebar();
      }
    });
  }

  if (btnClose) {
    btnClose.addEventListener("click", closeMobileSidebar);
  }

  if (backdrop) {
    backdrop.addEventListener("click", closeMobileSidebar);
  }

  dom.navItems.forEach(item => {
    item.addEventListener("click", () => {
      const tabId = item.getAttribute("data-tab");
      switchTab(tabId);
      closeMobileSidebar();
    });
  });

  mobileNavBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      const tabId = btn.getAttribute("data-tab");
      switchTab(tabId);
      closeMobileSidebar();
    });
  });

  if (dom.btnNewChat) {
    dom.btnNewChat.addEventListener("click", () => {
      state.conversationId = null;
      localStorage.removeItem("memora_conv_id");
      renderUserInfo();
      resetChatView();
      closeMobileSidebar();
      showToast("Started new terminal session", "info");
    });
  }
}

function switchTab(tabId) {
  dom.navItems.forEach(nav => {
    const isActive = nav.getAttribute("data-tab") === tabId;
    nav.classList.toggle("active", isActive);
  });

  document.querySelectorAll(".mobile-nav-btn").forEach(btn => {
    const isActive = btn.getAttribute("data-tab") === tabId;
    btn.classList.toggle("active", isActive);
  });

  dom.tabPanes.forEach(pane => {
    pane.classList.toggle("active", pane.id === tabId);
  });

  const tabTitles = {
        "tab-chat": { title: "TERMINAL_SESSION", subtitle: "// System initialized. Active memory extraction online." },
    "tab-memory": { title: "MEMORY_VAULT_SYS", subtitle: "// Persistent structured extractions. Synthesized knowledge base." },
    "tab-matcher": { title: "RESUME", subtitle: "// Used by the agent to judge jobs and write drafts" },
    "tab-ats": { title: "ATS_PARSEABILITY_AUDIT", subtitle: "// Can hiring software read your resume?" },
    "tab-outreach": { title: "APPLY_VIA_EMAIL_SYS", subtitle: "// Informal JD extraction, resume-grounded drafting, fabrication audit & Gmail sender" },
    "tab-jobs": { title: "JOB_TRACKER_SYS", subtitle: "// Monitoring active engagements & follow-up timelines" },
    "tab-docs": { title: "API_SWAGGER_EXPLORER", subtitle: "// FastAPI OpenAPI interactive documentation" }
  };

  if (tabTitles[tabId]) {
    if (dom.currentTabTitle) dom.currentTabTitle.textContent = tabTitles[tabId].title;
    if (dom.currentTabSubtitle) dom.currentTabSubtitle.textContent = tabTitles[tabId].subtitle;
  }

  if (tabId === "tab-memory") {
    loadMemories();
  } else if (tabId === "tab-jobs") {
    loadJobs();
  } else if (tabId === "tab-matcher" || tabId === "tab-ats" || tabId === "tab-outreach") {
    loadResumes();
    if (tabId === "tab-outreach") {
      checkGmailStatus();
    }
  }
}

// ============================================================================
// User Profile & Session Modal
// ============================================================================
function setupProfileModal() {
  if (dom.btnSwitchUser) {
    dom.btnSwitchUser.addEventListener("click", () => {
      dom.profileModal.classList.remove("hidden");
    });
  }

  if (dom.btnCloseProfileModal) {
    dom.btnCloseProfileModal.addEventListener("click", () => {
      dom.profileModal.classList.add("hidden");
    });
  }

  if (dom.btnDeleteMyData) {
    dom.btnDeleteMyData.addEventListener("click", async () => {
      if (!confirm("Delete all your chats, memories, resumes and jobs? This cannot be undone.")) return;
      try {
        const resp = await fetch("/session", { method: "DELETE" });
        if (!resp.ok) throw new Error("Could not delete your data. Please try again.");
        localStorage.removeItem("memora_conv_id");
        window.location.reload();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }
}

// ============================================================================
// AI Assistant & Dynamic Chips
// ============================================================================
function setupChatHandlers() {
  dom.chatForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = dom.chatInput.value.trim();
    if (!text && !state.selectedImageFile) return;
    if (document.getElementById("btn-send").disabled) return;  // one request at a time

    let messageToSend = text;
    dom.chatInput.value = "";

    // If an image was attached, caption it first
    if (state.selectedImageFile) {
      const caption = await handleImageCaptioning(state.selectedImageFile);
      if (caption) {
        messageToSend = messageToSend
          ? `${messageToSend}\n[Attached image: "${caption}"]`
          : `[Attached image: "${caption}"]`;
      }
      clearMediaPreview();
    }

    if (!messageToSend.trim()) return;

    appendMessage("user", messageToSend);
    const typingId = showTypingIndicator();
    const sendButton = document.getElementById("btn-send");
    sendButton.disabled = true;

    try {
      const resp = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_id: state.conversationId,
          message: messageToSend
        })
      });

      removeTypingIndicator(typingId);

      if (!resp.ok) {
        const errorData = await resp.json().catch(() => ({}));
        if (resp.status === 404 && errorData.detail && errorData.detail.includes("Conversation not found")) {
          // If conversation ID is from a previous deployment, clear stale ID and retry immediately
          state.conversationId = null;
          localStorage.removeItem("memora_conv_id");
          const retryResp = await fetch("/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              conversation_id: null,
              message: messageToSend
            })
          });
          if (retryResp.ok) {
            const data = await retryResp.json();
            state.conversationId = data.conversation_id;
            localStorage.setItem("memora_conv_id", data.conversation_id);
            renderUserInfo();
            appendMessage("assistant", data.reply, data.steps);
            loadJobs();
            setTimeout(loadMemories, 2500);
            return;
          }
        }
        throw new Error(errorData.detail || `Server returned ${resp.status}`);
      }

      const data = await resp.json();
      state.conversationId = data.conversation_id;
      localStorage.setItem("memora_conv_id", data.conversation_id);
      renderUserInfo();

      appendMessage("assistant", data.reply, data.steps);
            loadJobs();

      // Auto-refresh memories in background after chat turn
      setTimeout(loadMemories, 2500);

    } catch (err) {
      removeTypingIndicator(typingId);
      appendMessage("assistant", `⚠️ Error: ${err.message}`);
      showToast(err.message, "error");
    } finally {
      sendButton.disabled = false;
    }
  });
}

function useSuggestion(text) {
  dom.chatInput.value = text;
  dom.chatInput.focus();
}
window.useSuggestion = useSuggestion;

const SUGGESTION_CHIPS = `
  <button class="suggestion-chip" onclick="useSuggestion('Find AI engineer jobs for me')">🔎 Find jobs</button>
  <button class="suggestion-chip" onclick="useSuggestion('Should I apply to this job? ')">🚦 Check a job</button>
  <button class="suggestion-chip" onclick="useSuggestion('Which follow-ups are due?')">⏰ Follow-ups due</button>
`;

function updateDynamicSuggestionChips() {
  if (!dom.chatSuggestions) return;

  dom.chatSuggestions.innerHTML = SUGGESTION_CHIPS;
}

function appendMessage(role, content, steps = []) {
  const msgEl = document.createElement("div");
  msgEl.className = `w-full my-4 flex ${role === 'user' ? 'justify-end' : 'justify-start'}`;
  
  const now = new Date();
  const timeStr = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  if (role === "user") {
    msgEl.innerHTML = `
      <div class="flex gap-3 max-w-3xl flex-row-reverse w-full">
        <div class="w-9 h-9 border border-secondary/50 bg-secondary/10 flex items-center justify-center shrink-0 shadow-[0_0_10px_rgba(125,244,255,0.2)] rounded-sm">
          <span class="material-symbols-outlined text-secondary text-[20px]">person</span>
        </div>
        <div class="flex-1 flex flex-col items-end">
          <div class="flex items-baseline gap-3 mb-1.5 flex-row-reverse">
            <span class="font-label-mono text-[11px] font-bold text-secondary uppercase">OPERATOR</span>
            <span class="font-label-mono text-[10px] text-on-surface-variant">${timeStr}</span>
          </div>
          <div class="border border-secondary/50 bg-secondary/10 text-on-surface p-4 tech-card font-body-md text-[13.5px] glow-secondary max-w-2xl leading-relaxed text-left">
            ${escapeHtml(content).replace(/\n/g, '<br>')}
          </div>
        </div>
      </div>
    `;
  } else {
    msgEl.innerHTML = `
      <div class="flex gap-3 max-w-3xl w-full">
        <div class="w-9 h-9 border border-primary/50 bg-primary/10 flex items-center justify-center shrink-0 shadow-[0_0_10px_rgba(242,175,255,0.2)] rounded-sm">
          <span class="material-symbols-outlined text-primary text-[20px]" style="font-variation-settings: 'FILL' 1;">smart_toy</span>
        </div>
        <div class="flex-1">
          <div class="flex items-baseline gap-3 mb-1.5">
            <span class="font-label-mono text-[11px] font-bold text-primary">malloc()_core</span>
            <span class="font-label-mono text-[10px] text-on-surface-variant">${timeStr}</span>
          </div>
          <div class="border border-outline-variant bg-surface-container p-4 tech-card font-body-md text-[13.5px] text-on-surface leading-relaxed">
            ${formatChatReply(content)}
          </div>
        </div>
      </div>
    `;
  }

  if (role !== "user") msgEl.querySelector(".chat-markdown").after(renderAgentSteps(steps));
  dom.chatMessages.appendChild(msgEl);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;
}

function showTypingIndicator() {
  const id = `typing-${Date.now()}`;
  const el = document.createElement("div");
  el.id = id;
  el.className = "w-full my-4 flex justify-start";
  el.innerHTML = `
    <div class="flex gap-3 max-w-3xl w-full">
      <div class="w-9 h-9 border border-primary/50 bg-primary/10 flex items-center justify-center shrink-0 shadow-[0_0_10px_rgba(242,175,255,0.2)] rounded-sm">
        <span class="material-symbols-outlined text-primary text-[20px]" style="font-variation-settings: 'FILL' 1;">smart_toy</span>
      </div>
      <div class="flex-1">
        <div class="flex items-baseline gap-3 mb-1.5">
          <span class="font-label-mono text-[11px] font-bold text-primary">malloc()_core</span>
          <span class="font-label-mono text-[10px] text-primary animate-pulse uppercase">Processing...</span>
        </div>
        <div class="border border-outline-variant bg-surface-container p-3 font-label-mono text-[11px] text-primary flex items-center gap-2 w-fit tech-card">
          <span class="w-1.5 h-3.5 bg-primary shadow-[0_0_5px_#f2afff] animate-pulse inline-block"></span>
          <span>Working on it. Checking a job can take up to a minute.</span>
        </div>
      </div>
    </div>
  `;
  dom.chatMessages.appendChild(el);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;
  return id;
}

function removeTypingIndicator(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function resetChatView() {
  dom.chatMessages.innerHTML = `
    <div class="w-full max-w-3xl my-2">
      <div class="assistant-bubble space-y-3">
        <div class="flex items-center gap-2.5">
          <div class="w-7 h-7 rounded-lg bg-indigo-500/20 border border-indigo-500/30 flex items-center justify-center text-indigo-400">
            <span class="material-symbols-outlined text-[16px]" style="font-variation-settings: 'FILL' 1;">smart_toy</span>
          </div>
          <span class="text-[13px] font-semibold text-white">malloc() Assistant</span>
          <span class="text-[10px] font-mono text-indigo-400/80 px-2 py-0.5 rounded-full bg-indigo-500/10 border border-indigo-500/20">Continuous Memory</span>
        </div>
        
        <p class="text-[13.5px] text-slate-300 leading-relaxed">
          New chat. I still remember what you told me before. Paste a job link, or ask me to find openings.
        </p>

        <div class="pt-2 border-t border-white/[0.06]">
          <p class="text-[11px] font-medium text-slate-400 mb-2 uppercase tracking-wide font-mono">Suggested Quick Prompts</p>
          <div class="flex flex-wrap gap-2" id="chat-suggestion-chips">${SUGGESTION_CHIPS}</div>
        </div>
      </div>
    </div>
  `;
}

// ============================================================================
// Voice & Media Handlers
// ============================================================================
function setupVoiceAndMedia() {
  dom.btnVoiceRecord.addEventListener("click", toggleVoiceRecording);
  dom.btnStopVoice.addEventListener("click", toggleVoiceRecording);

  dom.btnAttachImage.addEventListener("click", () => dom.imageFileInput.click());
  dom.imageFileInput.addEventListener("change", (e) => {
    if (e.target.files.length > 0) {
      handleImageSelected(e.target.files[0]);
    }
  });

  dom.btnCancelMedia.addEventListener("click", clearMediaPreview);
}

async function toggleVoiceRecording() {
  if (state.isRecording) {
    // Stop recording
    state.isRecording = false;
    dom.btnVoiceRecord.classList.remove("recording");
    dom.voiceRecordingBar.classList.add("hidden");
    clearInterval(state.recordingTimerInterval);

    if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
      state.mediaRecorder.stop();
    }
  } else {
    // Start recording
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      state.audioChunks = [];
      state.mediaRecorder = new MediaRecorder(stream);

      state.mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) state.audioChunks.push(e.data);
      };

      state.mediaRecorder.onstop = async () => {
        const audioBlob = new Blob(state.audioChunks, { type: "audio/wav" });
        stream.getTracks().forEach(t => t.stop());
        await processAudioTranscription(audioBlob);
      };

      state.mediaRecorder.start();
      state.isRecording = true;
      dom.btnVoiceRecord.classList.add("recording");
      dom.voiceRecordingBar.classList.remove("hidden");

      state.recordingStartTime = Date.now();
      dom.recordingTimer.textContent = "0:00";
      state.recordingTimerInterval = setInterval(() => {
        const sec = Math.floor((Date.now() - state.recordingStartTime) / 1000);
        const mins = Math.floor(sec / 60);
        const remSec = sec % 60;
        dom.recordingTimer.textContent = `${mins}:${remSec < 10 ? '0' : ''}${remSec}`;
      }, 1000);

      showToast("Recording audio... Speak now!", "info");
    } catch (err) {
      showToast(`Microphone access error: ${err.message}`, "error");
    }
  }
}

async function processAudioTranscription(blob) {
  showToast("Transcribing voice with Whisper...", "info");
  const formData = new FormData();
  formData.append("file", blob, "recording.wav");

  try {
    const resp = await fetch("/media/transcribe", { method: "POST", body: formData });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Transcription failed");
    }
    const data = await resp.json();
    if (data.text) {
      dom.chatInput.value = data.text;
      dom.chatInput.focus();
      showToast("Voice transcribed successfully!", "success");
    }
  } catch (err) {
    showToast(`Whisper transcription error: ${err.message}`, "error");
  }
}

function handleImageSelected(file) {
  state.selectedImageFile = file;
  dom.previewContent.innerHTML = `
    <span class="preview-tag">🖼️ Image: <strong>${escapeHtml(file.name)}</strong> (${(file.size / 1024).toFixed(1)} KB)</span>
  `;
  dom.mediaPreview.classList.remove("hidden");
}

function clearMediaPreview() {
  state.selectedImageFile = null;
  dom.imageFileInput.value = "";
  dom.mediaPreview.classList.add("hidden");
  dom.previewContent.innerHTML = "";
}

async function handleImageCaptioning(file) {
  showToast("Analyzing image with BLIP...", "info");
  const formData = new FormData();
  formData.append("file", file);

  try {
    const resp = await fetch("/media/caption", { method: "POST", body: formData });
    if (!resp.ok) {
      return `Image file: ${file.name}`;
    }
    const data = await resp.json();
    return data.caption || `Image file: ${file.name}`;
  } catch {
    return `Image file: ${file.name}`;
  }
}

// ============================================================================
// Memory Vault & Management
// ============================================================================
function setupMemoryVaultHandlers() {
  dom.btnRefreshMemories.addEventListener("click", () => {
    loadMemories();
    showToast("Memory Vault synced!", "info");
  });

  dom.memorySearchInput.addEventListener("input", filterAndRenderMemories);

  if (dom.memoryFilterPills) {
    dom.memoryFilterPills.addEventListener("click", (e) => {
      const pill = e.target.closest(".pill");
      if (!pill) return;
      dom.memoryFilterPills.querySelectorAll(".pill").forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      state.activeMemoryFilter = pill.getAttribute("data-filter");
      filterAndRenderMemories();
    });
  }

  // Edit Memory Modal Handlers
  if (dom.btnCloseEditMemory) {
    dom.btnCloseEditMemory.addEventListener("click", () => dom.editMemoryModal.classList.add("hidden"));
  }
  if (dom.btnCancelEditMemory) {
    dom.btnCancelEditMemory.addEventListener("click", () => dom.editMemoryModal.classList.add("hidden"));
  }
  if (dom.editMemoryForm) {
    dom.editMemoryForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = dom.editMemoryId.value;
      const content = dom.editMemoryContent.value.trim();
      const importance = parseFloat(dom.editMemoryImportance.value) || 0.5;

      try {
        const resp = await fetch(`/memories/${id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ content, importance })
        });
        if (!resp.ok) throw new Error("Failed to update memory");
        dom.editMemoryModal.classList.add("hidden");
        showToast("Memory updated successfully!", "success");
        loadMemories();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }
}

async function loadMemories() {
  try {
    const resp = await fetch(`/memories`);
    if (!resp.ok) return;

    const data = await resp.json();
    state.memories = data;
    document.getElementById("memory-count-card").textContent = state.memories.length;
    if (dom.memoryCountBadge) dom.memoryCountBadge.textContent = data.length;
    const sidebarVaultCount = document.getElementById("sidebar-vault-count");
    if (sidebarVaultCount) sidebarVaultCount.textContent = data.length;

    const semantic = data.filter(m => m.memory_type === "semantic").length;
    const episodic = data.filter(m => m.memory_type === "episodic").length;

    if (dom.countAllMemories) dom.countAllMemories.textContent = data.length;
    if (dom.countSemanticMemories) dom.countSemanticMemories.textContent = semantic;
    if (dom.countEpisodicMemories) dom.countEpisodicMemories.textContent = episodic;

    filterAndRenderMemories();
    updateDynamicSuggestionChips(data);
  } catch (err) {
    console.error("Failed to load memories:", err);
  }
}

function filterAndRenderMemories() {
  const query = (dom.memorySearchInput ? dom.memorySearchInput.value : "").toLowerCase().trim();
  const filter = state.activeMemoryFilter;

  let list = state.memories;
  if (filter !== "all") {
    list = list.filter(m => m.memory_type === filter);
  }
  if (query) {
    list = list.filter(m => m.content.toLowerCase().includes(query));
  }

  if (!list.length) {
    dom.memoriesGrid.innerHTML = `
      <div class="col-span-full py-12 flex items-center justify-center">
        <div class="w-full max-w-5xl grid grid-cols-1 md:grid-cols-12 gap-6">
          <div class="md:col-span-8 bg-surface-container border border-outline-variant/50 p-8 md:p-12 flex flex-col items-center justify-center text-center tech-card glow-primary relative overflow-hidden group">
            <div class="w-20 h-20 mb-6 bg-background border border-primary/50 flex items-center justify-center glow-primary rounded-sm">
              <span class="material-symbols-outlined text-[42px] text-primary text-glow-primary">psychology</span>
            </div>
            <h3 class="font-headline-lg text-[22px] font-bold text-on-surface mb-3">${state.memories.length === 0 ? "NO_MEMORIES_EXTRACTED_YET" : "NO_MATCHING_RECORDS"}</h3>
            <p class="font-body-md text-body-md text-on-surface-variant max-w-md mb-6">
              ${state.memories.length === 0 ? "The Memory Vault is currently empty. As you interact with the AI Assistant or upload resumes, structured entities will be automatically indexed here." : "Try adjusting your search query or filter tags."}
            </p>
            <button onclick="switchTab('tab-chat')" class="px-6 py-2.5 bg-primary/10 border border-primary text-primary font-label-mono text-label-mono font-bold hover:bg-primary/20 transition-all glow-primary flex items-center gap-2">
              <span class="material-symbols-outlined text-[18px]">terminal</span>
              <span>INITIATE_CONVERSATION</span>
            </button>
          </div>

          <div class="md:col-span-4 flex flex-col gap-4">
            <div class="bg-surface-container border border-outline-variant/50 p-5 tech-card glow-secondary flex-1">
              <div class="flex items-center gap-2 mb-3 pb-3 border-b border-outline-variant/30">
                <span class="material-symbols-outlined text-secondary text-[18px]">memory</span>
                <h4 class="font-label-mono text-label-mono text-secondary uppercase">SYSTEM_STATUS</h4>
              </div>
              <ul class="space-y-3 font-label-mono text-[11px] text-on-surface-variant">
                <li class="flex justify-between items-center">
                  <span>EXTRACTION_ENGINE</span>
                  <span class="text-secondary font-bold text-glow-secondary">ONLINE</span>
                </li>
                <li class="flex justify-between items-center">
                  <span>VECTOR_INDEX</span>
                  <span class="text-primary font-bold">${state.memories.length}_ENTITIES</span>
                </li>
                <li class="flex justify-between items-center">
                  <span>SYNC_LATENCY</span>
                  <span class="text-primary font-bold">12ms</span>
                </li>
              </ul>
            </div>

            <div class="bg-surface-container border border-outline-variant/50 p-5 tech-card glow-primary flex-1">
              <div class="flex items-center gap-2 mb-3 pb-3 border-b border-outline-variant/30">
                <span class="material-symbols-outlined text-primary text-[18px]">schema</span>
                <h4 class="font-label-mono text-label-mono text-primary uppercase text-glow-primary">EXPECTED_SCHEMA</h4>
              </div>
              <div class="bg-background border border-outline-variant/30 p-3 font-label-mono text-[10px] text-on-surface-variant rounded-sm">
                <pre class="whitespace-pre-wrap text-primary/80"><code>{
  "entity_type": "Skill",
  "value": "Python, FastAPI",
  "confidence": 0.98
}</code></pre>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
    return;
  }

  dom.memoriesGrid.innerHTML = list.map(m => `
    <div class="memory-card">
      <div class="memory-card-header">
        <span class="memory-type-badge memory-type-${m.memory_type}">
          <span class="material-symbols-outlined text-[14px]">${m.memory_type === 'semantic' ? 'lightbulb' : 'event'}</span>
          <span>${m.memory_type === 'semantic' ? 'Fact / Skill' : 'Experience'}</span>
        </span>
        <div class="flex items-center gap-1">
          <button class="btn-card-action" onclick="openEditMemoryModal('${m.id}')" title="Edit memory">
            <span class="material-symbols-outlined text-[14px] text-slate-300">edit</span>
          </button>
          <button class="btn-card-action danger" onclick="deleteMemory('${m.id}')" title="Delete memory">
            <span class="material-symbols-outlined text-[14px] text-rose-400">delete</span>
          </button>
        </div>
      </div>
      <div class="memory-content">${escapeHtml(m.content)}</div>
      <div class="memory-meta">
        <span>Importance: <strong class="text-indigo-300 font-mono">${Math.round((m.importance || 0.5) * 100)}%</strong></span>
        <span>${(m.created_at || '').substring(0, 10)}</span>
      </div>
    </div>
  `).join("");
}

window.openEditMemoryModal = function(id) {
  const memory = state.memories.find(m => m.id === id);
  if (!memory) return;
  dom.editMemoryId.value = memory.id;
  dom.editMemoryContent.value = memory.content;
  dom.editMemoryImportance.value = memory.importance || 0.5;
  dom.editMemoryModal.classList.remove("hidden");
};

window.deleteMemory = async function(id) {
  if (!confirm("Are you sure you want to remove this memory fact?")) return;
  try {
    const resp = await fetch(`/memories/${id}`, { method: "DELETE" });
    if (!resp.ok) throw new Error("Failed to delete memory");
    showToast("Memory removed", "info");
    loadMemories();
  } catch (err) {
    showToast(err.message, "error");
  }
};

// ============================================================================
// Multi-Resume Management & Job Matcher
// ============================================================================
function setupMatcherHandlers() {
  // 2. Multi-Resume Selector & Drag and Drop
  dom.resumeSelectPicker.addEventListener("change", () => {
    const selectedId = dom.resumeSelectPicker.value;
    if (selectedId === "new") {
      state.activeResumeId = null;
      dom.matcherResumeText.value = "";
      dom.resumeTitleInput.value = "";
      dom.btnDeleteActiveResume.classList.add("hidden");
    } else {
      const resume = state.resumes.find(r => r.id === selectedId);
      if (resume) {
        state.activeResumeId = resume.id;
        dom.matcherResumeText.value = resume.resume_text;
        dom.resumeTitleInput.value = resume.title;
        dom.btnDeleteActiveResume.classList.remove("hidden");
      }
    }
  });

  dom.btnDeleteActiveResume.addEventListener("click", async () => {
    if (!state.activeResumeId) return;
    if (!confirm("Are you sure you want to delete this saved resume profile?")) return;

    try {
      const resp = await fetch(`/matcher/resumes/${state.activeResumeId}`, { method: "DELETE" });
      if (!resp.ok) throw new Error("Failed to delete resume");
      showToast("Resume profile deleted", "info");
      loadResumes();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  dom.resumeDropzone.addEventListener("click", () => dom.resumeFileInput.click());

  dom.resumeDropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dom.resumeDropzone.style.borderColor = "var(--accent-primary)";
  });

  dom.resumeDropzone.addEventListener("dragleave", () => {
    dom.resumeDropzone.style.borderColor = "var(--border-color)";
  });

  dom.resumeDropzone.addEventListener("drop", async (e) => {
    e.preventDefault();
    dom.resumeDropzone.style.borderColor = "var(--border-color)";
    if (e.dataTransfer.files.length > 0) {
      await handleResumeFileUpload(e.dataTransfer.files[0]);
    }
  });

  dom.resumeFileInput.addEventListener("change", async (e) => {
    if (e.target.files.length > 0) {
      await handleResumeFileUpload(e.target.files[0]);
    }
  });

  // 3. Save Resume Button
  dom.btnSaveResume.addEventListener("click", async () => {
    const text = dom.matcherResumeText.value.trim();
    const title = dom.resumeTitleInput.value.trim() || "Master Resume";

    if (!text) {
      showToast("Resume text is empty", "error");
      return;
    }

    try {
      const resp = await fetch("/matcher/save-resume", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: title,
          resume_text: text,
          file_name: "manual_entry.txt"
        })
      });

      if (!resp.ok) throw new Error("Failed to save resume");
      showToast(`Saved resume profile "${title}"!`, "success");
      loadResumes();
    } catch (err) {
      showToast(err.message, "error");
    }
  });


}

// ============================================================================
// ATS Checker Handlers
// ============================================================================
function setupAtsCheckerHandlers() {
  if (!dom.btnRunAtsCheck) return;

  // Picker selection sync
  if (dom.atsResumeSelectPicker) {
    dom.atsResumeSelectPicker.addEventListener("change", () => {
      const selectedId = dom.atsResumeSelectPicker.value;
      if (selectedId === "new") {
        dom.atsResumeText.value = "";
      } else {
        const resume = state.resumes.find(r => r.id === selectedId);
        if (resume) {
          dom.atsResumeText.value = resume.resume_text;
        }
      }
    });
  }

  // Dropzone drag-and-drop
  if (dom.atsResumeDropzone) {
    dom.atsResumeDropzone.addEventListener("click", () => dom.atsResumeFileInput.click());

    dom.atsResumeDropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dom.atsResumeDropzone.style.borderColor = "var(--accent-primary)";
    });

    dom.atsResumeDropzone.addEventListener("dragleave", () => {
      dom.atsResumeDropzone.style.borderColor = "var(--border-color)";
    });

    dom.atsResumeDropzone.addEventListener("drop", async (e) => {
      e.preventDefault();
      dom.atsResumeDropzone.style.borderColor = "var(--border-color)";
      if (e.dataTransfer.files.length > 0) {
        await handleAtsFileUpload(e.dataTransfer.files[0]);
      }
    });
  }

  if (dom.atsResumeFileInput) {
    dom.atsResumeFileInput.addEventListener("change", async (e) => {
      if (e.target.files.length > 0) {
        await handleAtsFileUpload(e.target.files[0]);
      }
    });
  }

  // Run ATS Check Button
  dom.btnRunAtsCheck.addEventListener("click", async () => {
    const text = dom.atsResumeText.value.trim();
    if (!text) {
      showToast("Please select a resume profile or upload a resume file", "error");
      dom.atsResumeText.focus();
      return;
    }

    // Show loading state
    dom.atsEmptyState.classList.add("hidden");
    dom.atsResultsView.classList.add("hidden");
    dom.atsLoadingState.classList.remove("hidden");
    dom.btnRunAtsCheck.disabled = true;

    try {
      const resp = await fetch("/ats/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          resume_text: text,
          file_name: atsFileName(text)
        })
      });

      if (!resp.ok) {
        const errorData = await resp.json().catch(() => ({}));
        throw new Error(errorData.detail || "ATS check failed");
      }

      const result = await resp.json();
      state.lastAtsResult = result;
      renderAtsResults(result);
      showToast(`ATS audit complete: ${result.overall_score}% (${result.label})`, "success");

    } catch (err) {
      showToast(`ATS audit notice: ${err.message}`, "error");
      dom.atsLoadingState.classList.add("hidden");
      dom.atsEmptyState.classList.remove("hidden");
    } finally {
      dom.btnRunAtsCheck.disabled = false;
    }
  });
}

// The real name of the uploaded file, or a neutral one for pasted text.
function atsFileName(text) {
  const saved = state.resumes.find((r) => r.resume_text.trim() === text);
  return (saved && saved.file_name) || "pasted_resume.txt";
}

async function handleAtsFileUpload(file) {
  showToast(`Parsing resume (${file.name})...`, "info");
  const formData = new FormData();
  formData.append("title", file.name.replace(/\.[^/.]+$/, ""));
  formData.append("file", file);

  try {
    const resp = await fetch("/matcher/upload-resume", {
      method: "POST",
      body: formData
    });

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to parse resume");
    }

    const data = await resp.json();
    dom.atsResumeText.value = data.resume_text;
    showToast(`Extracted ${data.char_count} characters from resume!`, "success");
    loadResumes();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    dom.atsResumeFileInput.value = "";
  }
}

function renderAtsResults(res) {
  dom.atsLoadingState.classList.add("hidden");
  dom.atsEmptyState.classList.add("hidden");
  dom.atsResultsView.classList.remove("hidden");

  // Overall Score & Gauge
  dom.atsScoreVal.innerHTML = `${res.overall_score}<span class="text-[32px] text-primary/70">%</span>`;
  if (dom.atsGaugeCircle) {
    dom.atsGaugeCircle.className = "gauge-circle";
    if (res.overall_score >= 80) dom.atsGaugeCircle.classList.add("score-strong");
    else if (res.overall_score >= 65) dom.atsGaugeCircle.classList.add("score-good");
    else if (res.overall_score >= 50) dom.atsGaugeCircle.classList.add("score-moderate");
    else dom.atsGaugeCircle.classList.add("score-low");
  }

  // Verdict Pill
  dom.atsVerdictPill.textContent = res.label.toUpperCase();
  dom.atsVerdictPill.className = "px-4 py-1.5 border border-secondary text-secondary font-label-mono text-[11px] uppercase tracking-widest glow-secondary bg-secondary/10";
  if (res.overall_score < 50) {
    dom.atsVerdictPill.className = "px-4 py-1.5 border border-error text-error font-label-mono text-[11px] uppercase tracking-widest glow-error bg-error/10";
  }

  // Sub-scores
  dom.atsL1Val.textContent = `${res.layer1_score}%`;
  // The optional models only run where they are installed.
  const hasModels = res.layer2_score != null;
  dom.atsL2Val.textContent = `${res.layer2_score}%`;
  dom.atsL2Val.parentElement.classList.toggle("hidden", !hasModels);
  dom.atsMlChecksList.parentElement.classList.toggle("hidden", !hasModels);

  // Layer 1: Rule-Based Checks List
  dom.atsRuleChecksList.innerHTML = (res.rule_based_checks || []).map(c => {
    const badgeCls = c.status === "pass" ? "status-pass" : c.status === "warn" ? "status-warn" : "status-fail";
    const badgeText = c.status === "pass" ? "✓ PASS" : c.status === "warn" ? "⚠️ WARN" : "✗ FAIL";
    const title = formatCheckTitle(c.name);

    return `
      <div class="ats-check-row">
        <div class="ats-check-main">
          <span class="ats-check-title">${escapeHtml(title)}</span>
          <span class="ats-check-detail">${escapeHtml(c.detail)}</span>
        </div>
        <span class="ats-status-badge ${badgeCls}">${badgeText}</span>
      </div>
    `;
  }).join("");

  // Layer 2: ML Signals List
  dom.atsMlChecksList.innerHTML = (res.ml_checks || []).map(c => {
    const badgeCls = c.status === "pass" ? "status-pass" : c.status === "warn" ? "status-warn" : c.status === "fail" ? "status-fail" : "status-unavailable";
    const badgeText = c.status === "pass" ? "✓ PASS" : c.status === "warn" ? "⚠️ WARN" : c.status === "fail" ? "✗ FAIL" : "⚙️ UNAVAILABLE";
    const title = formatCheckTitle(c.name);

    return `
      <div class="ats-check-row">
        <div class="ats-check-main">
          <span class="ats-check-title">${escapeHtml(title)} ${c.model ? `<small class="text-muted" style="font-size:11px;font-weight:normal;">(${escapeHtml(c.model)})</small>` : ''}</span>
          <span class="ats-check-detail">${escapeHtml(c.detail)}</span>
        </div>
        <span class="ats-status-badge ${badgeCls}">${badgeText}</span>
      </div>
    `;
  }).join("");

  // Recommendations Checklist
  dom.atsRecommendationsList.innerHTML = (res.recommendations || []).map(r => `
    <li>${escapeHtml(r)}</li>
  `).join("");
}

function formatCheckTitle(name) {
  const map = {
    "file_format": "File Format Compatibility",
    "filename_conventions": "Filename Hygiene & Conventions",
    "standard_sections": "Standard ATS Section Headers",
    "contact_info": "Contact Information Detectability",
    "multi_column_tables": "Single-Column Layout & Tables",
    "resume_length": "Resume Length & Word Count",
    "bullet_point_density": "Bullet Point Formatting & Scannability",
    "skills_extractable": "Technical Skills Extraction",
    "designation_extractable": "Job Title Extraction",
    "role_coherence": "Role Classification & Domain Coherence",
    "contact_email_domain": "Contact Email & Domain Verification",
    "messaging_channel_screening": "Recruitment & Messaging Channels",
    "upfront_fees_and_equipment": "Upfront Fees & Equipment Demands",
    "unrealistic_pay_and_urgency": "Compensation & Pressure Phrasing",
    "url_security_and_domain": "URL Protocol & Shortener Hygiene",
    "posting_structural_quality": "Structural Hygiene & Formatting"
  };
  return map[name] || name.replace(/_/g, " ").replace(/\b\w/g, l => l.toUpperCase());
}

// ============================================================================
// Apply via Email (Outreach) Handlers & Rendering
// ============================================================================
const OUTREACH_RAYO_EXAMPLE = `🏢 Company: Rayo Innovations Pvt. Ltd.
💼 Open Positions:
* Web Designer
* Graphic Designer
* Android Developer
* iOS Developer
🎯 Experience: 0–1 Year / Freshers
📍 Location: Shyamal, Ahmedabad
🗓️ Working Days: 5 Days a Week
📧 Apply Via: hr@rayoinnovations.com
📞 Contact: +91 8799493952`;

function setOutreachStep(stepNum) {
  const steps = [
    dom.outreachStep1Indicator,
    dom.outreachStep2Indicator,
    dom.outreachStep3Indicator,
    dom.outreachStep4Indicator
  ];
  steps.forEach((el, idx) => {
    if (!el) return;
    const currentStep = idx + 1;
    el.classList.remove("step-indicator-active", "step-indicator-done");
    if (currentStep === stepNum) {
      el.classList.add("step-indicator-active");
    } else if (currentStep < stepNum) {
      el.classList.add("step-indicator-done");
    }
  });
}

function setupOutreachHandlers() {
  if (!dom.btnParseOutreach) return;

  // Preset example button
  if (dom.btnOutreachPresetRayo) {
    dom.btnOutreachPresetRayo.addEventListener("click", () => {
      dom.outreachJdText.value = OUTREACH_RAYO_EXAMPLE;
      showToast("Loaded Rayo Innovations example posting", "info");
      parseOutreachJD();
    });
  }

  // Fetch URL button
  if (dom.btnOutreachFetchUrl) {
    dom.btnOutreachFetchUrl.addEventListener("click", async () => {
      const url = (dom.outreachUrlInput.value || "").trim();
      if (!url) {
        showToast("Please enter a valid job URL to fetch", "warning");
        return;
      }
      showToast("Fetching job description from URL...", "info");
      parseOutreachJD(url);
    });
  }

  // Parse button
  dom.btnParseOutreach.addEventListener("click", () => {
    parseOutreachJD();
  });

  // Draft button
  if (dom.btnDraftOutreach) {
    dom.btnDraftOutreach.addEventListener("click", () => {
      draftOutreachEmail();
    });
  }

  // Connect Gmail button
  if (dom.btnOutreachConnectGmail) {
    dom.btnOutreachConnectGmail.addEventListener("click", async () => {
      try {
        const resp = await fetch(`/api/outreach/gmail/connect`);
        const data = await resp.json();
        if (data.configured && data.auth_url) {
          const authWin = window.open(data.auth_url, "Google OAuth", "width=550,height=650");
          if (!authWin) {
            window.location.href = data.auth_url;
          }
        } else {
          showToast(
            data.message || "Gmail sending is not set up on this server.",
            "warning"
          );
        }
      } catch (err) {
        showToast(`OAuth connection error: ${err.message}`, "error");
      }
    });
  }

  // Disconnect Gmail button
  if (dom.btnOutreachDisconnectGmail) {
    dom.btnOutreachDisconnectGmail.addEventListener("click", async () => {
      try {
        const resp = await fetch(`/api/outreach/gmail/disconnect`, {
          method: "POST"
        });
        if (resp.ok) {
          showToast("Gmail access disconnected successfully", "info");
          checkGmailStatus();
        }
      } catch (err) {
        showToast(`Disconnect error: ${err.message}`, "error");
      }
    });
  }

  // Explicit Send button
  if (dom.btnSendOutreach) {
    dom.btnSendOutreach.addEventListener("click", () => {
      sendOutreachApplication();
    });
  }

  // View in Job Tracker shortcut
  if (dom.btnOutreachGotoTracker) {
    dom.btnOutreachGotoTracker.addEventListener("click", () => {
      switchTab("tab-jobs");
    });
  }

  // Listen for OAuth completion popup message
  window.addEventListener("message", (event) => {
    if (event.data && event.data.type === "GMAIL_CONNECTED") {
      checkGmailStatus();
      showToast(`Gmail account connected: ${event.data.email || ''}`, "success");
    }
  });
}

async function parseOutreachJD(urlParam = null) {
  const text = (dom.outreachJdText.value || "").trim();
  const url = (urlParam || dom.outreachUrlInput.value || "").trim();
  const resumeSelectVal = dom.outreachResumeSelectPicker ? dom.outreachResumeSelectPicker.value : "active";
  const resumeId = resumeSelectVal !== "active" ? resumeSelectVal : (state.activeResumeId || null);

  if (!text && !url) {
    showToast("Please paste job posting text or provide a JD URL", "warning");
    return;
  }

  dom.btnParseOutreach.disabled = true;
  dom.btnParseOutreach.innerHTML = `<span class="spinner" style="width:18px;height:18px;border-width:2px;margin:0;"></span> <span>PARSING JOB DETAILS...</span>`;

  try {
    const resp = await fetch("/api/outreach/parse-jd", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: text || null,
        url: url || null,
        resume_id: resumeId
      })
    });

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to parse job posting");
    }

    const data = await resp.json();
    const parsed = data.parsed || {};
    state.outreachParsedJD = parsed;

    // Populate Step 2 Fields
    dom.outreachFieldCompany.value = parsed.company_name || "";
    dom.outreachFieldEmail.value = parsed.hr_email || "";
    dom.outreachFieldPhone.value = parsed.contact_phone || "";
    dom.outreachFieldLocation.value = parsed.location || "";
    dom.outreachFieldExp.value = parsed.experience_required || "";
    dom.outreachFieldDays.value = parsed.working_days || "";

    // Missing email warning indicator
    if (!parsed.hr_email) {
      dom.outreachEmailMissingNote.classList.remove("hidden");
    } else {
      dom.outreachEmailMissingNote.classList.add("hidden");
    }

    // Role fit recommendation banner
    if (parsed.recommended_role) {
      dom.outreachRoleRecommendationBox.classList.remove("hidden");
      dom.outreachRoleRecommendationText.textContent = parsed.recommendation_reason || `Closest match based on your resume: ${parsed.recommended_role}`;
    } else {
      dom.outreachRoleRecommendationBox.classList.add("hidden");
    }

    // Render positions radio list
    const positions = parsed.open_positions && parsed.open_positions.length > 0
      ? parsed.open_positions
      : [(parsed.company_name ? `${parsed.company_name} Role` : "Software Engineer")];

    state.outreachSelectedRole = parsed.recommended_role || positions[0];

    dom.outreachRoleOptionsContainer.innerHTML = positions.map((pos, idx) => {
      const isSelected = pos === state.outreachSelectedRole;
      const isRecommended = pos === parsed.recommended_role;
      return `
        <div class="role-option-card ${isSelected ? 'selected' : ''}" data-role="${escapeHtml(pos)}">
          <label class="flex items-center gap-3 cursor-pointer w-full">
            <input type="radio" name="outreach_role_selection" value="${escapeHtml(pos)}" ${isSelected ? 'checked' : ''}/>
            <span class="font-label-mono text-[12px] font-bold text-on-surface flex-1">${escapeHtml(pos)}</span>
            ${isRecommended ? '<span class="cyber-badge cyber-badge-cyan text-[9.5px]">RECOMMENDED FIT</span>' : ''}
          </label>
        </div>
      `;
    }).join("");

    // Attach click listeners to role cards
    const roleCards = dom.outreachRoleOptionsContainer.querySelectorAll(".role-option-card");
    roleCards.forEach(card => {
      card.addEventListener("click", () => {
        const radio = card.querySelector("input[type='radio']");
        if (radio) radio.checked = true;
        roleCards.forEach(c => c.classList.remove("selected"));
        card.classList.add("selected");
        state.outreachSelectedRole = card.getAttribute("data-role");
      });
    });

    // Reveal Step 2
    dom.outreachStep2Empty.classList.add("hidden");
    dom.outreachStep2Content.classList.remove("hidden");
    setOutreachStep(2);
    showToast(`Extracted ${positions.length} position(s) from posting`, "success");

  } catch (err) {
    showToast(err.message, "error");
  } finally {
    dom.btnParseOutreach.disabled = false;
    dom.btnParseOutreach.innerHTML = `<span class="material-symbols-outlined text-[18px]">document_scanner</span> <span>PARSE JOB POSTING DETAILS</span>`;
  }
}

async function draftOutreachEmail() {
  const role = state.outreachSelectedRole || dom.outreachFieldCompany.value || "Role";
  const resumeSelectVal = dom.outreachResumeSelectPicker ? dom.outreachResumeSelectPicker.value : "active";
  const resumeId = resumeSelectVal !== "active" ? resumeSelectVal : (state.activeResumeId || null);

  const parsed_jd = {
    company_name: (dom.outreachFieldCompany.value || "").trim(),
    hr_email: (dom.outreachFieldEmail.value || "").trim() || null,
    contact_phone: (dom.outreachFieldPhone.value || "").trim() || null,
    location: (dom.outreachFieldLocation.value || "").trim() || null,
    experience_required: (dom.outreachFieldExp.value || "").trim() || null,
    working_days: (dom.outreachFieldDays.value || "").trim() || null,
    open_positions: state.outreachParsedJD?.open_positions || [role],
    raw_text: dom.outreachJdText.value || ""
  };

  dom.btnDraftOutreach.disabled = true;
  dom.outreachStep3Empty.classList.add("hidden");
  dom.outreachStep3Content.classList.add("hidden");
  dom.outreachStep3Loading.classList.remove("hidden");

  try {
    const resp = await fetch("/api/outreach/draft-email", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        resume_id: resumeId,
        selected_role: role,
        parsed_jd: parsed_jd,
        applicant_name: dom.outreachApplicantName.value.trim() || undefined,
        custom_instructions: dom.outreachCustomInstructions.value.trim() || undefined
      })
    });

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to draft application email");
    }

    const data = await resp.json();
    state.outreachDraft = data;

    // Populate Step 3 inputs
    dom.outreachEmailSubject.value = data.subject || `Application for ${role}`;
    dom.outreachEmailBody.value = data.body || "";
    dom.outreachEmailRecipientConfirm.value = data.recipient || dom.outreachFieldEmail.value || "";

    // Cliché check banner
    if (data.cliches_detected && data.cliches_detected.length > 0) {
      dom.outreachClicheStatusTag.textContent = `⚠️ ${data.cliches_detected.length} CLICHÉ(S) REVIEWED`;
      dom.outreachClicheStatusTag.className = "cyber-badge cyber-badge-alert text-[10px]";
    } else {
      dom.outreachClicheStatusTag.textContent = "✓ ZERO CLICHÉS DETECTED";
      dom.outreachClicheStatusTag.className = "cyber-badge cyber-badge-cyan text-[10px]";
    }

    // Fabrication Flags
    const flags = data.flagged_fabrications || [];
    if (flags.length > 0) {
      dom.outreachFabricationSummaryTag.textContent = `⚠️ ${flags.length} UNGROUNDED TERM(S) FLAGGED`;
      dom.outreachFabricationSummaryTag.className = "text-[10px] text-error font-bold";
      dom.outreachFabricationFlagsList.innerHTML = flags.map(f => `
        <div class="fabrication-flag-item">
          <div class="flex items-center justify-between font-bold text-error">
            <span>⚠️ '${escapeHtml(f.term)}'</span>
            <span class="text-[9.5px] uppercase">UNGROUNDED IN RESUME</span>
          </div>
          <p class="text-[10.5px] text-on-surface/90 mt-0.5">${escapeHtml(f.reason)}</p>
          <div class="text-[10px] text-on-surface-variant italic mt-1">"${escapeHtml(f.snippet)}"</div>
        </div>
      `).join("");
    } else {
      dom.outreachFabricationSummaryTag.textContent = "✓ 100% GROUNDED IN RESUME";
      dom.outreachFabricationSummaryTag.className = "text-[10px] text-success font-bold";
      dom.outreachFabricationFlagsList.innerHTML = `
        <div class="text-on-surface-variant text-[10.5px] italic">
          All technical tools, skills, and qualifications cited are verified against your uploaded resume.
        </div>
      `;
    }

    // Secondary AI Detector Signal
    if (data.ai_detector_score !== null && data.ai_detector_score !== undefined) {
      dom.outreachDetectorScoreText.textContent = `Secondary AI Signal: ${Math.round(data.ai_detector_score * 100)}%`;
    } else {
      dom.outreachDetectorScoreText.textContent = "Secondary AI Signal: Offline Heuristic Active";
    }

    // Reveal Step 3 & activate Step 4
    dom.outreachStep3Loading.classList.add("hidden");
    dom.outreachStep3Content.classList.remove("hidden");
    setOutreachStep(3);
    showToast("Application email drafted successfully!", "success");

  } catch (err) {
    dom.outreachStep3Loading.classList.add("hidden");
    dom.outreachStep3Empty.classList.remove("hidden");
    showToast(err.message, "error");
  } finally {
    dom.btnDraftOutreach.disabled = false;
  }
}

function updateSendButton() {
  dom.btnSendOutreach.disabled = !state.gmailConnected;
  dom.btnSendOutreach.innerHTML = `<span class="material-symbols-outlined text-[20px]">send</span>
    <span>${state.gmailConnected ? "SEND APPLICATION VIA GMAIL" : "CONNECT GMAIL TO SEND"}</span>`;
}

async function checkGmailStatus() {
  try {
    const resp = await fetch(`/api/outreach/gmail/status`);
    if (!resp.ok) return;

    const data = await resp.json();
    state.gmailConnected = data.connected;
    updateSendButton();

    if (data.connected) {
      if (dom.outreachAuthCardDot) dom.outreachAuthCardDot.className = "w-2.5 h-2.5 rounded-full bg-success";
      if (dom.outreachAuthCardStatus) dom.outreachAuthCardStatus.textContent = `Connected as ${data.email || 'Authenticated User'}`;
      if (dom.outreachAuthCardDesc) dom.outreachAuthCardDesc.textContent = "Send-only access is active.";
      if (dom.btnOutreachConnectGmail) dom.btnOutreachConnectGmail.classList.add("hidden");
      if (dom.btnOutreachDisconnectGmail) dom.btnOutreachDisconnectGmail.classList.remove("hidden");

      if (dom.outreachAuthIndicatorDot) dom.outreachAuthIndicatorDot.className = "w-2 h-2 rounded-full bg-success";
      if (dom.outreachHeaderAuthText) {
        dom.outreachHeaderAuthText.textContent = `GMAIL_ONLINE (${(data.email || '').split('@')[0] || 'ACTIVE'})`;
        dom.outreachHeaderAuthText.className = "text-success font-bold";
      }
    } else {
      if (dom.outreachAuthCardDot) dom.outreachAuthCardDot.className = "w-2.5 h-2.5 rounded-full bg-warning";
      if (dom.outreachAuthCardStatus) dom.outreachAuthCardStatus.textContent = "Gmail Not Connected";
      if (dom.outreachAuthCardDesc) dom.outreachAuthCardDesc.textContent = data.configured
        ? "Connect once to allow sending. malloc() can never read your inbox."
        : "Gmail sending is not set up on this server. You can still draft an email here and copy it.";
      if (dom.btnOutreachConnectGmail) dom.btnOutreachConnectGmail.classList.remove("hidden");
      if (dom.btnOutreachDisconnectGmail) dom.btnOutreachDisconnectGmail.classList.add("hidden");

      if (dom.outreachAuthIndicatorDot) dom.outreachAuthIndicatorDot.className = "w-2 h-2 rounded-full bg-on-surface-variant";
      if (dom.outreachHeaderAuthText) {
        dom.outreachHeaderAuthText.textContent = "GMAIL_OFFLINE";
        dom.outreachHeaderAuthText.className = "text-on-surface-variant";
      }
    }
  } catch (err) {
    console.error("Failed to check Gmail status:", err);
  }
}

async function sendOutreachApplication() {
  const recipient = (dom.outreachEmailRecipientConfirm.value || "").trim();
  const subject = (dom.outreachEmailSubject.value || "").trim();
  const body = (dom.outreachEmailBody.value || "").trim();

  if (!recipient || !recipient.includes("@")) {
    showToast("Please enter a valid recipient HR email address", "warning");
    dom.outreachEmailRecipientConfirm.focus();
    return;
  }
  if (!subject) {
    showToast("Email subject cannot be empty", "warning");
    dom.outreachEmailSubject.focus();
    return;
  }
  if (!body) {
    showToast("Email body cannot be empty", "warning");
    dom.outreachEmailBody.focus();
    return;
  }

  if (!state.gmailConnected) {
    showToast("Please click 'CONNECT GMAIL' to authorize your Gmail account before sending", "warning");
    return;
  }

  dom.btnSendOutreach.disabled = true;
  dom.btnSendOutreach.innerHTML = `<span class="spinner" style="width:18px;height:18px;border-width:2px;margin:0;"></span> <span>TRANSMITTING VIA GMAIL API...</span>`;

  try {
    const resp = await fetch("/api/outreach/send", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        to_email: recipient,
        subject: subject,
        body: body,
        company_name: (dom.outreachFieldCompany.value || "").trim() || undefined,
        role_title: state.outreachSelectedRole || undefined,
        attach_resume_id: dom.outreachAttachResumeCheckbox.checked ? (state.activeResumeId || null) : null,
        log_to_tracker: dom.outreachLogTrackerCheckbox.checked
      })
    });

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to send email via Gmail API");
    }

    const data = await resp.json();

    // Show success card
    dom.outreachSendResultCard.classList.remove("hidden");
    dom.outreachResultMsgId.textContent = data.message_id || `msg-${Date.now()}`;
    dom.outreachResultTimestamp.textContent = new Date(data.timestamp).toLocaleString();
    dom.outreachResultRecipient.textContent = data.recipient;

    setOutreachStep(4);
    showToast("Application email sent successfully via Gmail!", "success");

    if (data.job_application_id) {
      loadJobs();
    }
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    updateSendButton();
  }
}


async function handleResumeFileUpload(file) {
  showToast(`Parsing resume (${file.name})...`, "info");
  const formData = new FormData();
  formData.append("title", file.name.replace(/\.[^/.]+$/, ""));
  formData.append("file", file);

  try {
    const resp = await fetch("/matcher/upload-resume", {
      method: "POST",
      body: formData
    });

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to parse resume");
    }

    const data = await resp.json();
    dom.matcherResumeText.value = data.resume_text;
    dom.resumeTitleInput.value = data.title || file.name;
    if (dom.atsResumeText) dom.atsResumeText.value = data.resume_text;
    showToast(`Parsed ${data.char_count} characters from resume!`, "success");
    loadResumes();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    dom.resumeFileInput.value = "";
  }
}

async function loadResumes() {
  try {
    const resp = await fetch(`/matcher/resumes`);
    if (!resp.ok) return;

    const resumes = await resp.json();
    state.resumes = resumes;

    const optionsHtml = `<option value="new">+ Upload / Enter New Resume</option>` +
      resumes.map(r => `
        <option value="${r.id}" ${state.activeResumeId === r.id ? 'selected' : ''}>
          ${escapeHtml(r.title)} (${(r.resume_text || '').length} chars)
        </option>
      `).join("");

    dom.resumeSelectPicker.innerHTML = optionsHtml;
    if (dom.atsResumeSelectPicker) {
      dom.atsResumeSelectPicker.innerHTML = optionsHtml;
    }
    if (dom.outreachResumeSelectPicker) {
      dom.outreachResumeSelectPicker.innerHTML = `<option value="active">Active Selected Resume</option>` +
        resumes.map(r => `
          <option value="${r.id}" ${state.activeResumeId === r.id ? 'selected' : ''}>
            ${escapeHtml(r.title)} (${(r.resume_text || '').length} chars)
          </option>
        `).join("");
    }

    if (resumes.length > 0 && !state.activeResumeId) {
      state.activeResumeId = resumes[0].id;
      dom.resumeSelectPicker.value = resumes[0].id;
      dom.matcherResumeText.value = resumes[0].resume_text;
      dom.resumeTitleInput.value = resumes[0].title;
      if (dom.atsResumeText && !dom.atsResumeText.value) {
        dom.atsResumeText.value = resumes[0].resume_text;
      }
      dom.btnDeleteActiveResume.classList.remove("hidden");
    } else if (!resumes.length) {
      dom.btnDeleteActiveResume.classList.add("hidden");
    }
  } catch (err) {
    console.error("Failed to load resumes:", err);
  }
}


// ============================================================================
// Job Application Tracker
// ============================================================================
function setupJobHandlers() {
  dom.btnOpenJobModal.addEventListener("click", () => dom.jobModal.classList.remove("hidden"));
  dom.btnCloseModal.addEventListener("click", () => dom.jobModal.classList.add("hidden"));
  dom.btnCancelModal.addEventListener("click", () => dom.jobModal.classList.add("hidden"));

  dom.jobSearchInput.addEventListener("input", filterAndRenderJobs);
  dom.jobStatusFilter.addEventListener("change", (e) => {
    state.activeJobFilter = e.target.value;
    filterAndRenderJobs();
  });
  dom.jobSortSelect.addEventListener("change", (e) => {
    state.activeJobSort = e.target.value;
    filterAndRenderJobs();
  });

  dom.jobForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const company = document.getElementById("job-company").value.trim();
    const role = document.getElementById("job-role").value.trim();
    const url = document.getElementById("job-url").value.trim();
    const followup = parseInt(document.getElementById("job-followup").value, 10) || 7;
    const notes = document.getElementById("job-notes").value.trim();

    try {
      const resp = await fetch("/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          company: company,
          role_title: role,
          job_url: url || null,
          follow_up_days: followup,
          notes: notes || null
        })
      });

      if (!resp.ok) throw new Error("Failed to create job application");

      dom.jobModal.classList.add("hidden");
      dom.jobForm.reset();
      showToast(`Logged application for ${company}`, "success");
      loadJobs();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

async function loadJobs() {
  try {
    const [jobsResp, dueResp] = await Promise.all([
      fetch(`/jobs`),
      fetch(`/jobs/due-followups`)
    ]);

    const jobs = jobsResp.ok ? await jobsResp.json() : [];
    const dueJobs = dueResp.ok ? await dueResp.json() : [];

    state.jobs = jobs;
    state.dueJobs = dueJobs;

    dom.statTotalJobs.textContent = jobs.length;
    dom.statActiveJobs.textContent = jobs.filter(j => ["applied", "interview", "no_response"].includes(j.status)).length;
    dom.statOfferJobs.textContent = jobs.filter(j => j.status === "offer").length;
    if (dom.statRejectedJobs) dom.statRejectedJobs.textContent = jobs.filter(j => j.status === "rejected").length;
    dom.statDueJobs.textContent = dueJobs.length;

    if (dueJobs.length > 0) {
      dom.jobsDueBadge.textContent = dueJobs.length;
      dom.jobsDueBadge.classList.remove("hidden");
      dom.jobsAlertBanner.classList.remove("hidden");
      dom.jobsAlertText.innerHTML = `<strong>${dueJobs.length} application(s) due for follow-up:</strong> ` +
        dueJobs.map(j => `${escapeHtml(j.company)} (${escapeHtml(j.role_title)})`).join(", ");
    } else {
      dom.jobsDueBadge.classList.add("hidden");
      dom.jobsAlertBanner.classList.add("hidden");
    }

    filterAndRenderJobs();
  } catch (err) {
    console.error("Failed to load jobs:", err);
  }
}

function filterAndRenderJobs() {
  const query = (dom.jobSearchInput.value || "").toLowerCase().trim();
  const filter = state.activeJobFilter;
  const sort = state.activeJobSort;

  let list = [...state.jobs];

  // 1. Filter by Status
  if (filter === "due") {
    const dueIds = new Set(state.dueJobs.map(d => d.id));
    list = list.filter(j => dueIds.has(j.id));
  } else if (filter !== "all") {
    list = list.filter(j => j.status === filter);
  }

  // 2. Search query
  if (query) {
    list = list.filter(j =>
      (j.company || "").toLowerCase().includes(query) ||
      (j.role_title || "").toLowerCase().includes(query) ||
      (j.notes || "").toLowerCase().includes(query)
    );
  }

  // 3. Sorting
  if (sort === "newest") {
    list.sort((a, b) => new Date(b.applied_date || 0) - new Date(a.applied_date || 0));
  } else if (sort === "oldest") {
    list.sort((a, b) => new Date(a.applied_date || 0) - new Date(b.applied_date || 0));
  } else if (sort === "followup") {
    list.sort((a, b) => new Date(a.follow_up_date || 0) - new Date(b.follow_up_date || 0));
  } else if (sort === "score") {
    list.sort((a, b) => (b.match_score || 0) - (a.match_score || 0));
  } else if (sort === "company") {
    list.sort((a, b) => (a.company || "").localeCompare(b.company || ""));
  }

  if (!list.length) {
    dom.jobsList.innerHTML = `
      <div class="bg-surface-container border border-outline-variant p-8 tech-card flex flex-col items-center justify-center text-center gap-3">
        <span class="material-symbols-outlined text-[36px] text-primary">work_off</span>
        <h4 class="font-headline-lg text-[16px] text-on-surface">${state.jobs.length === 0 ? "NO_APPLICATIONS_LOGGED_YET" : "NO_MATCHING_APPLICATIONS"}</h4>
        <p class="font-label-mono text-[12px] text-on-surface-variant max-w-sm">${state.jobs.length === 0 ? "Click 'LOG_NEW_APPLICATION' above or use the Resume Matcher to track your first job." : "Try adjusting your search query or status filter."}</p>
      </div>
    `;
    return;
  }

  const statuses = [
    { key: "applied", label: "APPLIED" },
    { key: "interview", label: "INTERVIEWING" },
    { key: "offer", label: "OFFER" },
    { key: "rejected", label: "REJECTED" },
    { key: "no_response", label: "NO RESPONSE" }
  ];

  dom.jobsList.innerHTML = list.map((j, idx) => {
    let scoreBadge = '';
    if (j.match_score != null && j.match_score > 0) {
      const cls = j.match_score >= 80 ? 'job-score-strong' : j.match_score >= 65 ? 'job-score-good' : j.match_score >= 50 ? 'job-score-moderate' : 'job-score-low';
      scoreBadge = `<span class="job-score-pill ${cls}">🎯 ${Math.round(j.match_score)}% FIT</span>`;
    }

    let statusPill = '';
    if (j.status === 'offer') {
      statusPill = `<span class="status-pill-cyber status-badge-offer"><span class="dot"></span>OFFER_RECEIVED</span>`;
    } else if (j.status === 'interview') {
      statusPill = `<span class="status-pill-cyber status-badge-interview"><span class="dot"></span>INTERVIEW_ACTIVE</span>`;
    } else if (j.status === 'applied') {
      statusPill = `<span class="status-pill-cyber status-badge-applied"><span class="dot"></span>APPLIED</span>`;
    } else if (j.status === 'rejected') {
      statusPill = `<span class="status-pill-cyber status-badge-rejected"><span class="dot"></span>REJECTED</span>`;
    } else {
      statusPill = `<span class="status-pill-cyber status-badge-applied"><span class="dot"></span>AWAITING</span>`;
    }

    const entityCode = `01${(idx + 1).toString().padStart(3, '0')}`;

    return `
      <div class="job-card-structured tech-card job-card-${j.status}" id="job-card-${j.id}">
        <div class="job-header-row">
          <div class="job-title-group">
            <div class="job-company-badge-wrap">
              <span class="job-entity-tag">${entityCode}</span>
              <span class="job-company-name">${escapeHtml(j.company)}</span>
              ${statusPill}
              ${scoreBadge}
              ${j.job_url ? `<a href="${escapeHtml(j.job_url)}" target="_blank" class="font-label-mono text-[11px] text-secondary hover:underline inline-flex items-center gap-1"><span>🔗 Post</span></a>` : ''}
            </div>
            <span class="job-role-text">${escapeHtml(j.role_title)}</span>
          </div>
          <div class="flex items-center gap-2">
            <select class="status-select" onchange="updateJobStatus('${j.id}', this.value)">
              ${statuses.map(s => `<option value="${s.key}" ${j.status === s.key ? 'selected' : ''}>${s.label}</option>`).join("")}
            </select>
            <button class="btn-card-action danger" onclick="deleteJob('${j.id}')" title="Delete job">
              <span class="material-symbols-outlined text-[16px]">delete</span>
            </button>
          </div>
        </div>

        ${j.tailored_pitch ? `
          <div class="job-pitch-box">
            <div class="job-pitch-header">
              <span>✉️ TAILORED OUTREACH PITCH:</span>
              <button class="btn-card-action" onclick="copyJobPitch('${j.id}')">📋 Copy</button>
            </div>
            <div class="job-pitch-text" id="pitch-text-${j.id}">${escapeHtml(j.tailored_pitch)}</div>
          </div>
        ` : ''}

        ${j.notes ? `
          <div class="p-2.5 bg-surface-container-low border-l-2 border-primary font-label-mono text-[11.5px] text-on-surface">${escapeHtml(j.notes).replace(/\n/g, '<br>')}</div>
        ` : ''}

        <div class="job-meta-footer">
          <div class="flex items-center gap-4 font-label-mono text-[11px] text-on-surface-variant">
            <span>📅 ${(j.applied_date || '').substring(0, 10)}</span>
            <span>⏰ FOLLOW-UP: <strong class="text-secondary">${(j.follow_up_date || 'N/A').substring(0, 10)}</strong></span>
          </div>
          <span class="font-label-mono text-[10px] text-on-surface-variant">ID: ${j.id ? j.id.substring(0, 8) : '0000'}</span>
        </div>
      </div>
    `;
  }).join("");
}

window.copyJobPitch = function(jobId) {
  const el = document.getElementById(`pitch-text-${jobId}`);
  if (el) {
    navigator.clipboard.writeText(el.innerText);
    showToast("Pitch copied to clipboard!", "success");
  }
};

window.updateJobStatus = async function(jobId, newStatus) {
  const cardEl = document.getElementById(`job-card-${jobId}`);
  if (cardEl) {
    cardEl.classList.remove("animate-flash-red", "animate-flash-green", "animate-flash-magenta", "job-card-offer", "job-card-interview", "job-card-rejected", "job-card-applied");
    void cardEl.offsetWidth; // Trigger DOM reflow for restart

    if (newStatus === "rejected") {
      cardEl.classList.add("job-card-rejected");
      showToast("Status updated to Rejected", "error");
    } else if (newStatus === "offer") {
      cardEl.classList.add("job-card-offer");
      showToast("🎉 Status updated to Offer!", "success");
    } else if (newStatus === "interview") {
      cardEl.classList.add("job-card-interview");
      showToast("Status updated to Interviewing", "info");
    } else {
      cardEl.classList.add("job-card-applied");
      showToast(`Status updated to ${newStatus.replace('_', ' ')}`, "info");
    }
  }

  try {
    const resp = await fetch(`/jobs/${jobId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: newStatus })
    });

    if (!resp.ok) throw new Error("Failed to update status");
    setTimeout(loadJobs, 400);
  } catch (err) {
    showToast(err.message, "error");
  }
};

window.deleteJob = async function(jobId) {
  if (!confirm("Are you sure you want to delete this job application?")) return;
  try {
    const resp = await fetch(`/jobs/${jobId}`, { method: "DELETE" });
    if (!resp.ok) throw new Error("Failed to delete job application");
    showToast("Application deleted", "info");
    loadJobs();
  } catch (err) {
    showToast(err.message, "error");
  }
};

// ============================================================================
// Utilities & Health Check
// ============================================================================
async function checkHealth() {
  try {
    const resp = await fetch("/health");
    if (resp.ok) {
      dom.serverStatus.classList.add("online");
      dom.serverStatus.title = "FastAPI backend online";
    } else {
      dom.serverStatus.classList.remove("online");
      dom.serverStatus.title = "FastAPI backend error";
    }
  } catch {
    dom.serverStatus.classList.remove("online");
    dom.serverStatus.title = "Backend unreachable";
  }
}

function showToast(message, type = "info") {
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  const icon = type === "success" ? "✅" : type === "error" ? "❌" : type === "warning" ? "⚠️" : "💡";
  toast.innerHTML = `<span>${icon}</span> <span>${escapeHtml(message)}</span>`;
  
  dom.toastContainer.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    setTimeout(() => toast.remove(), 300);
  }, 4500);
}

function escapeHtml(text) {
  if (!text) return "";
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}
