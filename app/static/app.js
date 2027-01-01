/**
 * malloc(): what each screen does. Motion and the memory map live in motion.js.
 */

// ============================================================================
// State Management
// ============================================================================
const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="/static/icons.svg#${name}"/></svg>`;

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
  btnNewChat: document.getElementById("btn-new-chat"),
  btnSwitchUser: document.getElementById("btn-switch-user"),
  serverStatus: document.getElementById("server-status"),
  navItems: document.querySelectorAll(".nav-item[data-tab]"),
  tabPanes: document.querySelectorAll(".tab-pane"),
  memoryCountBadge: document.getElementById("memory-count-badge"),
  jobsDueBadge: document.getElementById("jobs-due-badge"),
  
  // Chat
  chatMessages: document.getElementById("chat-messages"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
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
// Small servers turn voice and images off, so their buttons would only fail.
async function hideUnavailableTools() {
  const settings = await fetch("/api/settings").then((r) => r.json()).catch(() => ({}));
  if (settings.local_models === false) {
    dom.btnVoiceRecord.hidden = true;
    dom.btnAttachImage.hidden = true;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  hideUnavailableTools();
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
  resetChatView();
  switchTab("tab-chat");

  // A message typed on the landing page is sent here.
  const firstMessage = sessionStorage.getItem("malloc_ask");
  if (firstMessage) {
    sessionStorage.removeItem("malloc_ask");
    dom.chatInput.value = firstMessage;
    dom.chatForm.requestSubmit();
  }
  if (sessionStorage.getItem("malloc_sample")) {
    sessionStorage.removeItem("malloc_sample");
    trySampleJob();
  }

  // Poll health and due follow-ups periodically
  setInterval(checkHealth, 30000);
});


// ============================================================================
// Navigation & Tabs (Desktop Sidebar + Mobile Drawer & Bottom Bar)
// ============================================================================
function setupNavigation() {
  const sidebar = document.getElementById("main-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const btnToggle = document.getElementById("btn-toggle-sidebar");
  const btnClose = document.getElementById("btn-close-sidebar");
  const mobileNavBtns = document.querySelectorAll(".mobile-nav-btn");

  const behind = [document.querySelector("main"), document.getElementById("topbar"), document.getElementById("mobile-bottom-nav")];
  const showMenu = (open, moveFocus = true) => {
    if (open === sidebar.classList.contains("mobile-open")) return;
    sidebar.classList.toggle("mobile-open", open);
    backdrop.classList.toggle("active", open);
    btnToggle.setAttribute("aria-expanded", open);
    behind.forEach((element) => { element.inert = open; });  // Tab stays in the menu
    if (moveFocus) (open ? btnClose : btnToggle).focus();
  };
  const closeMobileSidebar = () => showMenu(false);

  btnToggle.addEventListener("click", () => showMenu(true));
  // Turning a tablet can switch to the wide layout, which has no menu to close.
  matchMedia("(min-width: 861px)").addEventListener("change", (e) => { if (e.matches) showMenu(false, false); });
  document.getElementById("btn-switch-user").addEventListener("click", closeMobileSidebar, { capture: true });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMobileSidebar(); });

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
      resetChatView();
      closeMobileSidebar();
      dom.chatInput.focus();
      switchTab("tab-chat");
    });
  }
}

function switchTab(tabId) {
  dom.navItems.forEach(nav => {
    const isActive = nav.getAttribute("data-tab") === tabId;
    nav.classList.toggle("active", isActive);
    if (isActive) nav.setAttribute("aria-current", "page"); else nav.removeAttribute("aria-current");
  });

  document.querySelectorAll(".mobile-nav-btn").forEach(btn => {
    const isActive = btn.getAttribute("data-tab") === tabId;
    btn.classList.toggle("active", isActive);
    if (isActive) btn.setAttribute("aria-current", "page"); else btn.removeAttribute("aria-current");
  });

  dom.tabPanes.forEach(pane => {
    pane.classList.toggle("active", pane.id === tabId);
  });

  window.ui.moveMarker();

  const apiDocs = document.getElementById("api-docs");
  if (tabId === "tab-docs" && !apiDocs.src) apiDocs.src = "/docs";  // loaded only when opened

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

    appendMessage("user", state.shownMessage || messageToSend);
    state.shownMessage = null;
    const typingId = showTypingIndicator();
    window.ui.setBusy(true);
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

      appendMessage("assistant", data.reply, data.steps);
      loadJobs();

      // Auto-refresh memories in background after chat turn
      setTimeout(loadMemories, 2500);

    } catch (err) {
      removeTypingIndicator(typingId);
      appendMessage("failed", `That didn't work: ${err.message}`);
    } finally {
      window.ui.setBusy(false);
      sendButton.disabled = false;
    }
  });
}

// Scores a made-up resume and job with the real pipeline. Nothing is saved.
async function trySampleJob() {
  const sendButton = document.getElementById("btn-send");
  if (sendButton.disabled) return;
  sendButton.disabled = true;
  appendMessage("user", "Check the sample job");
  const typingId = showTypingIndicator();
  window.ui.setBusy(true);
  try {
    const resp = await fetch("/sample-job", { method: "POST" });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || "The sample could not be checked. Try again.");
    removeTypingIndicator(typingId);
    appendMessage("assistant", "This is a made-up resume and job, scored the same way yours will be.", [{ ok: true, action: "sample_job", result: data }]);
  } catch (err) {
    removeTypingIndicator(typingId);
    appendMessage("failed", err.message);
  } finally {
    window.ui.setBusy(false);
    sendButton.disabled = false;
  }
}

function useSuggestion(text) {
  dom.chatInput.value = text;
  dom.chatInput.focus();
}
window.useSuggestion = useSuggestion;


function appendMessage(role, content, steps = []) {
  dom.chatMessages.querySelector(".welcome")?.remove();
  const message = document.createElement("div");
  message.className = `msg ${role}`;
  if (role === "assistant") {
    message.innerHTML = formatChatReply(content);
    message.append(renderAgentSteps(steps));
  } else {
    const text = document.createElement("p");
    text.textContent = content;
    message.append(text);
  }
  dom.chatMessages.append(message);
  // A reply can be longer than the screen, so show where it starts, not where it ends.
  if (role === "assistant") message.scrollIntoView({ block: "start" });
  else dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;
}

function showTypingIndicator() {
  const id = `typing-${Date.now()}`;
  const started = Date.now();
  const el = document.createElement("div");
  el.id = id;
  el.className = "msg working";
  el.innerHTML = `<span class="shimmer">Working on it</span><time></time>`;
  const clock = setInterval(() => {
    if (!el.isConnected) return clearInterval(clock);
    const seconds = Math.round((Date.now() - started) / 1000);
    el.querySelector("time").textContent = seconds < 15 ? `${seconds}s` : `${seconds}s. Several job pages can take a minute or two.`;
  }, 1000);
  dom.chatMessages.append(el);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;
  return id;
}

function removeTypingIndicator(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function resetChatView() {
  dom.chatMessages.innerHTML = `
    <div class="welcome">
      <div class="welcome-head">
        <div><h2>Is this job worth applying to?</h2>
          <p>Paste a link. malloc() checks that the job is still open, compares it with your resume, and says apply, maybe or skip.</p></div>
        <div class="figure" data-figure="jobs"></div>
      </div>
      <div class="starts">
        <button type="button" onclick="switchTab('tab-matcher')"><strong>Add your resume</strong><span>Jobs are scored against it</span></button>
        <button type="button" onclick="trySampleJob()"><strong>Try a sample job</strong><span>See a result first</span></button>
        <button type="button" data-ask="/scan"><strong>Find openings</strong><span>Company career sites and Internshala</span></button>
        <button type="button" onclick="useSuggestion('I am a fresher looking for ')"><strong>Tell me your goals</strong><span>Experience, role, city and salary</span></button>
      </div>
    </div>`;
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

      showToast("Recording. Speak now.", "info");
    } catch (err) {
      showToast(`The microphone is not available: ${err.message}`, "error");
    }
  }
}

async function processAudioTranscription(blob) {
  showToast("Turning your recording into text", "info");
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
      showToast("Recording added to your message", "success");
    }
  } catch (err) {
    showToast(`Could not read the recording: ${err.message}`, "error");
  }
}

function handleImageSelected(file) {
  state.selectedImageFile = file;
  dom.previewContent.innerHTML = `
    <span>Image: <strong>${escapeHtml(file.name)}</strong> (${(file.size / 1024).toFixed(1)} KB)</span>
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
  showToast("Reading the image", "info");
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
    window.ui.renderHeap(data, showMemory);
    if (dom.memoryCountBadge) dom.memoryCountBadge.textContent = data.length;

    const semantic = data.filter(m => m.memory_type === "semantic").length;
    const episodic = data.filter(m => m.memory_type === "episodic").length;

    if (dom.countAllMemories) dom.countAllMemories.textContent = data.length;
    if (dom.countSemanticMemories) dom.countSemanticMemories.textContent = semantic;
    if (dom.countEpisodicMemories) dom.countEpisodicMemories.textContent = episodic;

    filterAndRenderMemories();
  } catch (err) {
    console.error("Failed to load memories:", err);
  }
}

function filterAndRenderMemories() {
  const query = (dom.memorySearchInput ? dom.memorySearchInput.value : "").toLowerCase().trim();
  const filter = state.activeMemoryFilter;

  document.getElementById("tab-memory").classList.toggle("no-data", !state.memories.length);
  let list = state.memories;
  if (filter !== "all") {
    list = list.filter(m => m.memory_type === filter);
  }
  if (query) {
    list = list.filter(m => m.content.toLowerCase().includes(query));
  }

  if (!list.length) {
    dom.memoriesGrid.innerHTML = state.memories.length
      ? `<p class="empty">Nothing matches. Try another word, or choose All.</p>`
      : `<div class="empty"><div class="figure" data-figure="drawer"></div><p>Nothing saved yet. Tell the agent your experience, skills, target role and city.</p>
          <button type="button" class="button" onclick="switchTab('tab-chat')">Talk to the agent</button></div>`;
    return;
  }

  dom.memoriesGrid.innerHTML = list.map(m => `
    <article class="memory ${m.memory_type === "episodic" ? "episodic" : ""}" id="memory-${m.id}">
      <div>${escapeHtml(m.content)}
        <small>Saved ${formatDay(m.created_at)}</small></div>
      <div class="acts">
        <button type="button" class="icon-button" onclick="openEditMemoryModal('${m.id}')" aria-label="Edit memory">${icon("pencil")}</button>
        <button type="button" class="icon-button" onclick="deleteMemory('${m.id}')" aria-label="Delete memory">${icon("trash-2")}</button>
      </div>
    </article>`).join("");
  const open = document.getElementById(`memory-${state.openMemoryId}`);
  if (open) open.classList.add("on");
}

// Opens the Memory screen at the block that was clicked in the map.
function showMemory(id) {
  state.activeMemoryFilter = "all";
  dom.memorySearchInput.value = "";
  dom.memoryFilterPills.querySelectorAll(".pill").forEach((p) => p.classList.toggle("active", p.dataset.filter === "all"));
  switchTab("tab-memory");
  filterAndRenderMemories();
  const row = document.getElementById(`memory-${id}`);
  state.openMemoryId = id;
  if (row) { row.classList.add("on"); row.scrollIntoView({ block: "center" }); }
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
  if (!confirm("Delete this memory? The agent will forget it.")) return;
  try {
    const resp = await fetch(`/memories/${id}`, { method: "DELETE" });
    if (!resp.ok) throw new Error("Failed to delete memory");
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
    if (!confirm("Delete this resume?")) return;

    try {
      const resp = await fetch(`/matcher/resumes/${state.activeResumeId}`, { method: "DELETE" });
      if (!resp.ok) throw new Error("Failed to delete resume");
      loadResumes();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  dom.resumeDropzone.addEventListener("click", () => dom.resumeFileInput.click());

  dom.resumeDropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dom.resumeDropzone.classList.add("over");
  });

  dom.resumeDropzone.addEventListener("dragleave", () => {
    dom.resumeDropzone.classList.remove("over");
  });

  dom.resumeDropzone.addEventListener("drop", async (e) => {
    e.preventDefault();
    dom.resumeDropzone.classList.remove("over");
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
    const title = dom.resumeTitleInput.value.trim() || "My resume";

    if (!text) {
      showToast("Upload or paste your resume first", "error");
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
      showToast(`Saved "${title}"`, "success");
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
      dom.atsResumeDropzone.classList.add("over");
    });

    dom.atsResumeDropzone.addEventListener("dragleave", () => {
      dom.atsResumeDropzone.classList.remove("over");
    });

    dom.atsResumeDropzone.addEventListener("drop", async (e) => {
      e.preventDefault();
      dom.atsResumeDropzone.classList.remove("over");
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
      showToast("Choose or upload a resume first", "error");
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

    } catch (err) {
      showToast(`Could not check the resume: ${err.message}`, "error");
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
  showToast(`Reading ${file.name}`, "info");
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
    showToast("Resume read. Press Check resume.", "success");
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

  window.ui.countTo(dom.atsScoreVal, Math.round(res.overall_score), "%");
  dom.atsVerdictPill.textContent = res.label;
  dom.atsVerdictPill.classList.toggle("low", res.overall_score < 50);

  // Sub-scores
  dom.atsL1Val.textContent = `${res.layer1_score}%`;
  // The optional models only run where they are installed.
  const hasModels = res.layer2_score != null;
  dom.atsL2Val.textContent = `${res.layer2_score}%`;
  // Without them the format score is the whole score, so it is not shown twice.
  dom.atsL1Val.parentElement.classList.toggle("hidden", !hasModels);
  dom.atsL2Val.parentElement.classList.toggle("hidden", !hasModels);
  dom.atsMlChecksList.parentElement.classList.toggle("hidden", !hasModels);

  const RESULT = { pass: ["pass", "Pass"], warn: ["warn", "Improve"], fail: ["fail", "Fix"] };
  const checkRow = (c) => {
    const [cls, label] = RESULT[c.status] || ["", "Not run"];
    return `<div class="item"><div><h4>${escapeHtml(formatCheckTitle(c.name))}</h4><p>${escapeHtml(c.detail)}</p></div><span class="tag ${cls}">${label}</span></div>`;
  };
  dom.atsRuleChecksList.innerHTML = (res.rule_based_checks || []).map(checkRow).join("");
  dom.atsMlChecksList.innerHTML = (res.ml_checks || []).map(checkRow).join("");

  const advice = res.recommendations || [];
  dom.atsRecommendationsList.innerHTML = advice.map(r => `<li>${escapeHtml(r)}</li>`).join("");
  dom.atsRecommendationsList.parentElement.classList.toggle("hidden", !advice.length);
}

function formatCheckTitle(name) {
  const map = {
    "file_format": "File type",
    "filename_conventions": "File name",
    "standard_sections": "Section headings",
    "contact_info": "Contact details",
    "multi_column_tables": "Layout",
    "resume_length": "Length",
    "bullet_point_density": "Bullet points",
    "skills_extractable": "Skills found",
    "designation_extractable": "Job titles found",
    "role_coherence": "Clear target role"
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
      parseOutreachJD();
    });
  }

  // Fetch URL button
  if (dom.btnOutreachFetchUrl) {
    dom.btnOutreachFetchUrl.addEventListener("click", async () => {
      const url = (dom.outreachUrlInput.value || "").trim();
      if (!url) {
        showToast("Paste a job link first", "warning");
        return;
      }
      showToast("Reading the job page", "info");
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
        showToast(`Could not connect Gmail: ${err.message}`, "error");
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
          showToast("Gmail disconnected", "info");
          checkGmailStatus();
        }
      } catch (err) {
        showToast(`Could not disconnect: ${err.message}`, "error");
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
      showToast(`Gmail connected: ${event.data.email || ""}`, "success");
    }
  });
}

async function parseOutreachJD(urlParam = null) {
  const text = (dom.outreachJdText.value || "").trim();
  const url = (urlParam || dom.outreachUrlInput.value || "").trim();
  const resumeSelectVal = dom.outreachResumeSelectPicker ? dom.outreachResumeSelectPicker.value : "active";
  const resumeId = resumeSelectVal !== "active" ? resumeSelectVal : (state.activeResumeId || null);

  if (!text && !url) {
    showToast("Paste a job post or a link first", "warning");
    return;
  }

  dom.btnParseOutreach.disabled = true;
  dom.btnParseOutreach.innerHTML = "Reading job post";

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
          <label>
            <input type="radio" name="outreach_role_selection" value="${escapeHtml(pos)}" ${isSelected ? 'checked' : ''}/>
            <span>${escapeHtml(pos)}</span>
            ${isRecommended ? '<span class="tag">Closest to your resume</span>' : ''}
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

  } catch (err) {
    showToast(err.message, "error");
  } finally {
    dom.btnParseOutreach.disabled = false;
    dom.btnParseOutreach.innerHTML = "Read job post";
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

    const cliches = (data.cliches_detected || []).length;
    dom.outreachClicheStatusTag.textContent = cliches ? `Clichés found: ${cliches}` : "No clichés found";
    dom.outreachClicheStatusTag.className = `tag ${cliches ? "warn" : "pass"}`;

    const flags = data.flagged_fabrications || [];
    dom.outreachFabricationSummaryTag.textContent = flags.length
      ? "Check these before sending"
      : "Every tech skill and number here is also in your resume";
    dom.outreachFabricationSummaryTag.className = flags.length ? "bad" : "good";
    dom.outreachFabricationFlagsList.innerHTML = flags.map(f => `
      <p class="flag">${escapeHtml(f.reason)} <span class="muted">"${escapeHtml(f.snippet)}"</span></p>`).join("");

    const hasDetector = data.ai_detector_score != null;
    dom.outreachAiDetectorBox.classList.toggle("hidden", !hasDetector);
    if (hasDetector) dom.outreachDetectorScoreText.textContent = `Reads as AI-written: ${Math.round(data.ai_detector_score * 100)}%. This is a rough guess.`;

    // Reveal Step 3 & activate Step 4
    dom.outreachStep3Loading.classList.add("hidden");
    dom.outreachStep3Content.classList.remove("hidden");
    setOutreachStep(3);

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
  dom.btnSendOutreach.textContent = state.gmailConnected ? "Send email" : state.gmailConfigured ? "Connect Gmail to send" : "Sending is not set up";
}

async function checkGmailStatus() {
  try {
    const resp = await fetch(`/api/outreach/gmail/status`);
    if (!resp.ok) return;

    const data = await resp.json();
    state.gmailConnected = data.connected;
    state.gmailConfigured = data.configured;
    updateSendButton();

    dom.outreachAuthCardDot.classList.toggle("ok", data.connected);
    dom.outreachAuthIndicatorDot.classList.toggle("ok", data.connected);
    dom.outreachHeaderAuthText.textContent = data.connected ? "Gmail connected" : "Gmail not connected";
    dom.outreachAuthCardStatus.textContent = data.connected ? `Connected as ${data.email || "your account"}` : "Gmail not connected";
    dom.outreachAuthCardDesc.textContent = data.connected
      ? "malloc() can send email from this account. It can't read your inbox."
      : data.configured
        ? "Connect once to allow sending. malloc() can never read your inbox."
        : "Gmail sending is not set up on this server. You can still write an email here and copy it.";
    dom.btnOutreachConnectGmail.classList.toggle("hidden", data.connected || !data.configured);
    dom.btnOutreachDisconnectGmail.classList.toggle("hidden", !data.connected);
  } catch (err) {
    console.error("Failed to check Gmail status:", err);
  }
}

async function sendOutreachApplication() {
  const recipient = (dom.outreachEmailRecipientConfirm.value || "").trim();
  const subject = (dom.outreachEmailSubject.value || "").trim();
  const body = (dom.outreachEmailBody.value || "").trim();

  if (!recipient || !recipient.includes("@")) {
    showToast("Type the email address to send to", "warning");
    dom.outreachEmailRecipientConfirm.focus();
    return;
  }
  if (!subject) {
    showToast("Add a subject", "warning");
    dom.outreachEmailSubject.focus();
    return;
  }
  if (!body) {
    showToast("Write the email first", "warning");
    dom.outreachEmailBody.focus();
    return;
  }

  if (!state.gmailConnected) {
    showToast("Connect Gmail first", "warning");
    return;
  }

  dom.btnSendOutreach.disabled = true;
  dom.btnSendOutreach.textContent = "Sending";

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
    dom.outreachResultMsgId.textContent = data.message_id || "not returned";
    dom.outreachResultTimestamp.textContent = new Date(data.timestamp).toLocaleString();
    dom.outreachResultRecipient.textContent = data.recipient;

    setOutreachStep(4);
    showToast("Email sent", "success");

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
  showToast(`Reading ${file.name}`, "info");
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
    showToast("Resume saved. The agent can use it now.", "success");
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

    const optionsHtml = `<option value="new">New resume</option>` +
      resumes.map(r => `
        <option value="${r.id}" ${state.activeResumeId === r.id ? 'selected' : ''}>
          ${escapeHtml(r.title)}
        </option>
      `).join("");

    dom.resumeSelectPicker.innerHTML = optionsHtml;
    if (dom.atsResumeSelectPicker) {
      dom.atsResumeSelectPicker.innerHTML = optionsHtml;
    }
    if (dom.outreachResumeSelectPicker) {
      dom.outreachResumeSelectPicker.innerHTML = `<option value="active">Current resume</option>` +
        resumes.map(r => `
          <option value="${r.id}" ${state.activeResumeId === r.id ? 'selected' : ''}>
            ${escapeHtml(r.title)}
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

    window.ui.countTo(dom.statTotalJobs, jobs.length);
    window.ui.countTo(dom.statActiveJobs, jobs.filter(j => ["contacted", "applied", "interview", "no_response"].includes(j.status)).length);
    window.ui.countTo(dom.statOfferJobs, jobs.filter(j => j.status === "offer").length);
    window.ui.countTo(dom.statRejectedJobs, jobs.filter(j => j.status === "rejected").length);
    window.ui.countTo(dom.statDueJobs, dueJobs.length);

    if (dueJobs.length > 0) {
      dom.jobsDueBadge.textContent = dueJobs.length;
      dom.jobsDueBadge.classList.remove("hidden");
      dom.jobsAlertBanner.classList.remove("hidden");
      dom.jobsAlertText.innerHTML = "<strong>Follow up with:</strong> " +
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

  document.getElementById("tab-jobs").classList.toggle("no-data", !state.jobs.length);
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
    dom.jobsList.innerHTML = state.jobs.length
      ? `<p class="empty">Nothing matches. Try another word, or show all statuses.</p>`
      : `<div class="empty"><div class="figure" data-figure="basket"></div><p>No applications yet. Add one here, or press "I applied" under a job the agent checked.</p></div>`;
    return;
  }

  const statuses = { contacted: "Contacted", applied: "Applied", interview: "Interviewing", offer: "Offer", rejected: "Rejected", no_response: "No response" };

  dom.jobsList.innerHTML = list.map(j => `
    <article class="job ${j.status}" id="job-card-${j.id}">
      <div><h3>${escapeHtml(j.role_title)}</h3>
        <p>${escapeHtml(j.company)}${/^https?:/i.test(j.job_url || "") ? `, <a href="${escapeHtml(j.job_url).replace(/"/g, "&quot;")}" target="_blank" rel="noopener noreferrer">${j.status === "contacted" ? "website" : "job post"}</a>` : ""}</p>
        <small>${j.status === "contacted" ? "Wrote" : "Applied"} ${formatDay(j.applied_date)}${j.follow_up_date ? `, follow up ${formatDay(j.follow_up_date)}` : ""}${j.match_score > 0 ? `, ${Math.round(j.match_score)}% fit` : ""}</small></div>
      <div class="acts">
        ${j.status === "contacted" && j.follow_up_date ? `<button type="button" class="button small" data-follow-up="${j.id}">Write follow-up</button>` : ""}
        <select onchange="updateJobStatus('${j.id}', this.value)" aria-label="Status">
          ${Object.entries(statuses).map(([key, label]) => `<option value="${key}" ${j.status === key ? "selected" : ""}>${label}</option>`).join("")}
        </select>
        <button type="button" class="icon-button" onclick="deleteJob('${j.id}')" aria-label="Delete application">${icon("trash-2")}</button>
      </div>
      ${j.notes ? `<p class="full">${escapeHtml(j.notes).replace(/\n/g, "<br>")}</p>` : ""}
      ${j.tailored_pitch ? `<details class="full"><summary>Saved message</summary><p id="pitch-text-${j.id}">${escapeHtml(j.tailored_pitch)}</p>
        <button type="button" class="link" onclick="copyJobPitch('${j.id}')">Copy</button></details>` : ""}
    </article>`).join("");
}

window.copyJobPitch = function(jobId) {
  const el = document.getElementById(`pitch-text-${jobId}`);
  if (el) {
    navigator.clipboard.writeText(el.innerText);
    showToast("Copied", "success");
  }
};

window.updateJobStatus = async function(jobId, newStatus) {
  try {
    const resp = await fetch(`/jobs/${jobId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: newStatus })
    });

    if (!resp.ok) throw new Error("The status could not be changed. Try again.");
    loadJobs();
  } catch (err) {
    showToast(err.message, "error");
  }
};

window.deleteJob = async function(jobId) {
  if (!confirm("Delete this application?")) return;
  try {
    const resp = await fetch(`/jobs/${jobId}`, { method: "DELETE" });
    if (!resp.ok) throw new Error("Failed to delete job application");
    loadJobs();
  } catch (err) {
    showToast(err.message, "error");
  }
};

// ============================================================================
// Utilities & Health Check
// ============================================================================
async function checkHealth() {
  const ok = await fetch("/health").then((resp) => resp.ok, () => false);
  dom.serverStatus.classList.toggle("hidden", ok);
}

function showToast(message, type = "info") {
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  const symbol = { success: "check", error: "circle-x", warning: "triangle-alert" }[type] || "info";
  toast.innerHTML = `${icon(symbol)}<span>${escapeHtml(message)}</span>`;
  
  dom.toastContainer.replaceChildren(toast);  // only the newest matters
  setTimeout(() => {
    toast.style.opacity = "0";
    setTimeout(() => toast.remove(), 300);
  }, 4500);
}

// "2027-01-08..." becomes "8 Jan", with the year only when it is not this year.
function formatDay(date) {
  const [year, month, day] = (date || "").slice(0, 10).split("-").map(Number);
  if (!day) return "";
  const options = { day: "numeric", month: "short", ...(year !== new Date().getFullYear() && { year: "numeric" }) };
  return new Date(year, month - 1, day).toLocaleDateString("en-IN", options);
}

function escapeHtml(text) {
  if (!text) return "";
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}
