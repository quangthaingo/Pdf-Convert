(function () {
  "use strict";

  const state = {
    mode: "pdf", // "pdf" | "images"
    pdfFile: null,
    imageFiles: [],
    currentJobId: null,
    pollTimer: null,
    extractedText: "",
    viewMode: "preview", // "preview" | "raw"
    hasApiKey: false,
  };

  // DOM refs
  const htmlEl = document.documentElement;
  const themeSwitchRoot = document.getElementById("themeSwitchRoot");
  const themeSwitchBtn = document.getElementById("themeSwitchBtn");
  const apiKeyForm = document.getElementById("apiKeyForm");
  const apiKeyInput = document.getElementById("apiKeyInput");

  const modeTabsRoot = document.getElementById("modeTabsRoot");
  const modeTabs = Array.from(modeTabsRoot.querySelectorAll(".u039-tab"));
  const modePill = modeTabsRoot.querySelector(".u039-pill");

  const dropzoneRoot = document.getElementById("dropzoneRoot");
  const dropzoneBtn = document.getElementById("dropzoneBtn");
  const fileInput = document.getElementById("fileInput");
  const fileList = document.getElementById("fileList");
  const thumbStrip = document.getElementById("thumbStrip");
  const dropTitle = document.getElementById("dropTitle");
  const dropSubtitle = document.getElementById("dropSubtitle");
  const pasteBtn = document.getElementById("pasteBtn");

  const promptMode = document.getElementById("promptMode");
  const modelSelect = document.getElementById("modelSelect");
  const chunkSizeField = document.getElementById("chunkSizeField");
  const chunkSizeInput = document.getElementById("chunkSize");
  const customInstruction = document.getElementById("customInstruction");
  const convertBtn = document.getElementById("convertBtn");

  const progressPanel = document.getElementById("progressPanel");
  const jobTitle = document.getElementById("jobTitle");
  const jobSub = document.getElementById("jobSub");
  const jobPill = document.getElementById("jobPill");
  const progressFill = document.getElementById("progressFill");
  const progressMsg = document.getElementById("progressMsg");
  const progressPct = document.getElementById("progressPct");
  const progressLog = document.getElementById("progressLog");

  const previewBody = document.getElementById("previewBody");
  const rawEditor = document.getElementById("rawEditor");
  const toggleViewBtn = document.getElementById("toggleViewBtn");
  const copyTextBtn = document.getElementById("copyTextBtn");
  const includeImagesWrap = document.getElementById("includeImagesWrap");
  const includeImagesCheck = document.getElementById("includeImagesCheck");
  const exportBtnRoot = document.getElementById("exportBtnRoot");
  const exportDocxBtn = document.getElementById("exportDocxBtn");
  const toastZone = document.getElementById("toastZone");

  // QRCode DOM refs
  const ocrSettingsCard = document.getElementById("ocrSettingsCard");
  const ocrPreviewCard = document.getElementById("ocrPreviewCard");
  const qrInputPanel = document.getElementById("qrInputPanel");
  const qrPreviewCard = document.getElementById("qrPreviewCard");
  const qrContentInput = document.getElementById("qrContentInput");
  const qrLogoMode = document.getElementById("qrLogoMode");
  const qrCustomLogoWrap = document.getElementById("qrCustomLogoWrap");
  const qrCustomLogoInput = document.getElementById("qrCustomLogoInput");
  const qrColor = document.getElementById("qrColor");
  const qrSize = document.getElementById("qrSize");
  const qrCaptionInput = document.getElementById("qrCaptionInput");
  const generateQrBtn = document.getElementById("generateQrBtn");
  const qrEmptyState = document.getElementById("qrEmptyState");
  const qrPreviewImg = document.getElementById("qrPreviewImg");
  const qrMetaUrl = document.getElementById("qrMetaUrl");
  const downloadQrBtn = document.getElementById("downloadQrBtn");
  const copyQrBtn = document.getElementById("copyQrBtn");
  let currentQrBlob = null;
  let currentQrObjectUrl = null;

  // =========================================================
  // #070 Stacking Toasts
  // =========================================================
  function showToast(kind, title, detail) {
    const colors = {
      ok: "var(--ux-mint)",
      err: "var(--ux-danger)",
      info: "var(--ux-accent)",
      warn: "var(--ux-warn)",
    };
    const icons = {
      ok: '<svg viewBox="0 0 18 18"><path d="M4 9.4l3.2 3.2L14 5.6"/></svg>',
      err: '<svg viewBox="0 0 18 18"><path d="M9 5v5M9 13h.01"/></svg>',
      info: '<svg viewBox="0 0 18 18"><path d="M3.5 4.5h11v7h-6l-3 2.5v-2.5h-2z"/></svg>',
      warn: '<svg viewBox="0 0 18 18"><path d="M9 5v5M9 13h.01"/></svg>',
    };
    const el = document.createElement("div");
    el.className = "u070-t enter";
    el.style.setProperty("--c", colors[kind] || colors.info);
    el.setAttribute("role", kind === "err" ? "alert" : "status");
    el.innerHTML =
      `<span class="u070-ic" aria-hidden="true">${icons[kind] || icons.info}</span>` +
      `<span class="u070-tx"><b></b><small></small></span>` +
      `<button class="u070-x" type="button" aria-label="Đóng"><svg viewBox="0 0 14 14"><path d="M3.5 3.5l7 7M10.5 3.5l-7 7"/></svg></button>`;
    el.querySelector("b").textContent = title;
    el.querySelector("small").textContent = detail || "";
    toastZone.appendChild(el);
    void el.offsetWidth;
    el.classList.remove("enter");

    const close = () => {
      el.classList.add("leave");
      setTimeout(() => el.remove(), 350);
    };
    el.querySelector(".u070-x").addEventListener("click", close);
    setTimeout(close, 4200);
  }

  // =========================================================
  // #021 Theme Switch
  // =========================================================
  function applyTheme(isDark) {
    htmlEl.setAttribute("data-theme", isDark ? "dark" : "light");
    themeSwitchRoot.classList.toggle("is-night", isDark);
    themeSwitchBtn.setAttribute("aria-checked", String(isDark));
    localStorage.setItem("pdf2word_theme", isDark ? "dark" : "light");
  }

  const savedTheme = localStorage.getItem("pdf2word_theme");
  applyTheme(savedTheme === "dark");

  themeSwitchBtn.addEventListener("click", () => {
    const nextDark = htmlEl.getAttribute("data-theme") !== "dark";
    applyTheme(nextDark);
  });

  // =========================================================
  // #039 Sliding Pill Tabs
  // =========================================================
  function movePill(tabEl, animate) {
    if (!animate) modePill.style.transition = "none";
    modePill.style.setProperty("--x", tabEl.offsetLeft + "px");
    modePill.style.setProperty("--w", tabEl.offsetWidth + "px");
    if (!animate) {
      void modePill.offsetWidth;
      modePill.style.transition = "";
    }
  }

  function switchMode(newMode) {
    state.mode = newMode;
    modeTabs.forEach((t) => {
      const selected = t.dataset.tab === newMode;
      t.setAttribute("aria-selected", String(selected));
      t.tabIndex = selected ? 0 : -1;
      if (selected) movePill(t, true);
    });

    const isQr = newMode === "qrcode";
    dropzoneRoot.hidden = isQr;
    ocrSettingsCard.hidden = isQr;
    progressPanel.hidden = isQr;
    ocrPreviewCard.hidden = isQr;
    qrInputPanel.hidden = !isQr;
    qrPreviewCard.hidden = !isQr;

    if (isQr) {
      setTimeout(() => qrContentInput.focus(), 50);
      return;
    }

    if (newMode === "pdf") {
      fileInput.accept = ".pdf";
      fileInput.multiple = false;
      dropTitle.innerHTML = "Kéo thả file PDF hoặc <em>chọn từ máy</em>";
      dropSubtitle.textContent = "Hỗ trợ PDF nhiều trang · Tự động bỏ watermark eOffice";
      chunkSizeField.hidden = false;
      includeImagesWrap.hidden = true;
    } else {
      fileInput.accept = "image/png,image/jpeg,image/webp,image/bmp";
      fileInput.multiple = true;
      dropTitle.innerHTML = "Kéo thả ảnh, <em>chọn nhiều ảnh</em> hoặc Ctrl+V";
      dropSubtitle.textContent = "Hỗ trợ PNG, JPG, WEBP · Có thể dán ảnh trực tiếp từ Clipboard";
      chunkSizeField.hidden = true;
      includeImagesWrap.hidden = false;
    }
    renderFileList();
    updateConvertButtonState();
  }

  modeTabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => switchMode(tab.dataset.tab));
    tab.addEventListener("keydown", (e) => {
      const dir = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (dir) {
        e.preventDefault();
        const nextIdx = (idx + dir + modeTabs.length) % modeTabs.length;
        modeTabs[nextIdx].focus();
        switchMode(modeTabs[nextIdx].dataset.tab);
      }
    });
  });
  window.addEventListener("resize", () => {
    const active = modeTabs.find((t) => t.getAttribute("aria-selected") === "true") || modeTabs[0];
    movePill(active, false);
  });
  movePill(modeTabs[0], false);

  // =========================================================
  // API Key Management
  // =========================================================
  async function loadConfig() {
    try {
      const res = await fetch("/api/config");
      const data = await res.json();
      state.hasApiKey = data.has_api_key;
      if (data.has_api_key) {
        apiKeyInput.placeholder = `Key: ${data.masked_key}`;
      }
      updateConvertButtonState();
    } catch (err) {
      showToast("err", "Không thể kết nối máy chủ", String(err));
    }
  }

  apiKeyForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const key = apiKeyInput.value.trim();
    if (!key) {
      showToast("warn", "Thiếu API Key", "Vui lòng nhập Gemini API Key.");
      return;
    }
    try {
      const res = await fetch("/api/config/key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ api_key: key, persist: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Lưu Key thất bại");
      state.hasApiKey = true;
      apiKeyInput.value = "";
      apiKeyInput.placeholder = `Key: ${data.masked_key}`;
      updateConvertButtonState();
      showToast("ok", "Đã lưu API Key", `Key ${data.masked_key} đã sẵn sàng.`);
    } catch (err) {
      showToast("err", "Lỗi lưu API Key", err.message);
    }
  });

  // =========================================================
  // #032 Dropzone & Clipboard Paste
  // =========================================================
  function formatSize(bytes) {
    return bytes > 1048576
      ? (bytes / 1048576).toFixed(1) + " MB"
      : Math.max(1, Math.round(bytes / 1024)) + " KB";
  }

  function handleIncomingFiles(files) {
    const arr = Array.from(files || []);
    if (!arr.length) return;

    if (state.mode === "pdf") {
      const pdf = arr.find((f) => f.name.toLowerCase().endsWith(".pdf"));
      if (!pdf) {
        showToast("warn", "Sai định dạng", "Tab này chỉ nhận file .pdf.");
        return;
      }
      state.pdfFile = pdf;
    } else {
      const imgs = arr.filter((f) => f.type.startsWith("image/") || /\.(png|jpe?g|webp|bmp)$/i.test(f.name));
      if (!imgs.length) {
        showToast("warn", "Sai định dạng", "Vui lòng chọn file hình ảnh.");
        return;
      }
      state.imageFiles = state.imageFiles.concat(imgs);
    }
    renderFileList();
    updateConvertButtonState();
  }

  function renderFileList() {
    fileList.innerHTML = "";
    thumbStrip.innerHTML = "";
    thumbStrip.hidden = true;

    if (state.mode === "pdf" && state.pdfFile) {
      const f = state.pdfFile;
      const li = document.createElement("li");
      li.className = "u032-row";
      li.innerHTML =
        `<span class="u032-ic" style="--c:#E5484D">PDF</span>` +
        `<span class="u032-meta"><b></b><small></small></span>` +
        `<span class="u032-st"><svg viewBox="0 0 16 16"><path d="M3.5 8.4l3 3 6-6.4"/></svg></span>`;
      li.querySelector("b").textContent = f.name;
      li.querySelector("small").textContent = `${formatSize(f.size)} · Sẵn sàng`;
      fileList.appendChild(li);
    } else if (state.mode === "images" && state.imageFiles.length > 0) {
      const li = document.createElement("li");
      li.className = "u032-row";
      const totalBytes = state.imageFiles.reduce((s, f) => s + f.size, 0);
      li.innerHTML =
        `<span class="u032-ic" style="--c:#3D8BFF">IMG</span>` +
        `<span class="u032-meta"><b></b><small></small></span>` +
        `<button type="button" class="btn-ghost" id="clearImgsBtn">Xóa hết</button>`;
      li.querySelector("b").textContent = `${state.imageFiles.length} hình ảnh đã chọn`;
      li.querySelector("small").textContent = `Tổng dung lượng: ${formatSize(totalBytes)}`;
      li.querySelector("#clearImgsBtn").addEventListener("click", () => {
        state.imageFiles = [];
        renderFileList();
        updateConvertButtonState();
      });
      fileList.appendChild(li);

      thumbStrip.hidden = false;
      state.imageFiles.forEach((imgFile, idx) => {
        const wrap = document.createElement("div");
        wrap.className = "thumb-item";
        const img = document.createElement("img");
        img.src = URL.createObjectURL(imgFile);
        img.alt = imgFile.name;
        const rmBtn = document.createElement("button");
        rmBtn.type = "button";
        rmBtn.textContent = "×";
        rmBtn.title = "Xóa ảnh này";
        rmBtn.addEventListener("click", () => {
          state.imageFiles.splice(idx, 1);
          renderFileList();
          updateConvertButtonState();
        });
        wrap.appendChild(img);
        wrap.appendChild(rmBtn);
        thumbStrip.appendChild(wrap);
      });
    }
  }

  dropzoneBtn.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => {
    handleIncomingFiles(fileInput.files);
    fileInput.value = "";
  });

  let dragDepth = 0;
  dropzoneBtn.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragDepth++;
    dropzoneRoot.classList.add("is-over");
  });
  dropzoneBtn.addEventListener("dragover", (e) => e.preventDefault());
  dropzoneBtn.addEventListener("dragleave", () => {
    if (--dragDepth <= 0) {
      dragDepth = 0;
      dropzoneRoot.classList.remove("is-over");
    }
  });
  dropzoneBtn.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    dropzoneRoot.classList.remove("is-over");
    handleIncomingFiles(e.dataTransfer.files);
  });

  // Clipboard paste (Ctrl+V or Paste button)
  document.addEventListener("paste", (e) => {
    const items = e.clipboardData && e.clipboardData.items;
    if (!items) return;
    const pastedImages = [];
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        const blob = item.getAsFile();
        if (blob) {
          pastedImages.push(new File([blob], `clipboard_${Date.now()}.png`, { type: blob.type }));
        }
      }
    }
    if (pastedImages.length > 0) {
      if (state.mode !== "images") switchMode("images");
      handleIncomingFiles(pastedImages);
      showToast("info", "Đã dán ảnh từ Clipboard", `Thêm ${pastedImages.length} ảnh vào danh sách.`);
    }
  });

  pasteBtn.addEventListener("click", async () => {
    try {
      const items = await navigator.clipboard.read();
      const pasted = [];
      for (const item of items) {
        const imgType = item.types.find((t) => t.startsWith("image/"));
        if (imgType) {
          const blob = await item.getType(imgType);
          pasted.push(new File([blob], `clipboard_${Date.now()}.png`, { type: imgType }));
        }
      }
      if (pasted.length) {
        if (state.mode !== "images") switchMode("images");
        handleIncomingFiles(pasted);
        showToast("info", "Đã dán ảnh", `Thêm ${pasted.length} ảnh từ Clipboard.`);
      } else {
        showToast("warn", "Không có ảnh", "Clipboard hiện không chứa hình ảnh.");
      }
    } catch {
      showToast("info", "Mẹo nhanh", "Hãy nhấn Ctrl + V trực tiếp trên trang để dán ảnh.");
    }
  });

  function updateConvertButtonState() {
    const hasFile = state.mode === "pdf" ? Boolean(state.pdfFile) : state.imageFiles.length > 0;
    convertBtn.disabled = !hasFile;
  }

  // =========================================================
  // #083 Real-time Progress Polling
  // =========================================================
  function setProgressUI(job) {
    progressPanel.classList.remove("is-queued", "is-det", "is-running", "is-done", "is-err");
    const pct = Math.max(0, Math.min(100, job.progress || 0));
    progressFill.style.setProperty("--p", (pct / 100).toFixed(3));
    progressPct.textContent = `${pct}%`;
    progressMsg.textContent = job.message || "";
    jobTitle.textContent = job.filename || "Đang xử lý";

    if (job.status === "queued") {
      progressPanel.classList.add("is-queued", "is-running");
      jobPill.textContent = "Đang chờ";
      jobPill.style.setProperty("--c", "var(--ux-warn)");
    } else if (job.status === "running") {
      progressPanel.classList.add("is-det", "is-running");
      jobPill.textContent = "Đang chạy";
      jobPill.style.setProperty("--c", "var(--ux-accent)");
    } else if (job.status === "done") {
      progressPanel.classList.add("is-det", "is-done");
      jobPill.textContent = "Hoàn tất";
      jobPill.style.setProperty("--c", "var(--ux-mint)");
    } else if (job.status === "error") {
      progressPanel.classList.add("is-det", "is-err");
      jobPill.textContent = "Lỗi";
      jobPill.style.setProperty("--c", "var(--ux-danger)");
    }

    progressLog.innerHTML = "";
    (job.logs || []).slice(-6).forEach((entry) => {
      const li = document.createElement("li");
      li.innerHTML = `<time></time><span></span>`;
      li.querySelector("time").textContent = entry.time;
      li.querySelector("span").textContent = entry.text;
      progressLog.appendChild(li);
    });
  }

  convertBtn.addEventListener("click", async () => {
    if (!state.hasApiKey && !apiKeyInput.value.trim()) {
      showToast("warn", "Chưa có API Key", "Vui lòng nhập và lưu Gemini API Key ở góc trên bên phải.");
      apiKeyInput.focus();
      return;
    }

    convertBtn.disabled = true;
    exportDocxBtn.disabled = true;
    if (state.pollTimer) clearInterval(state.pollTimer);

    const formData = new FormData();
    formData.append("mode", promptMode.value);
    formData.append("model", modelSelect.value);
    formData.append("custom_instruction", customInstruction.value.trim());
    if (apiKeyInput.value.trim()) {
      formData.append("api_key", apiKeyInput.value.trim());
    }

    let endpoint = "/api/convert/pdf";
    if (state.mode === "pdf") {
      formData.append("file", state.pdfFile);
      formData.append("chunk_size", chunkSizeInput.value || "3");
    } else {
      endpoint = "/api/convert/images";
      state.imageFiles.forEach((f) => formData.append("files", f));
    }

    try {
      const res = await fetch(endpoint, { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Không thể khởi tạo tác vụ");

      state.currentJobId = data.job_id;
      jobSub.textContent = `Mã tác vụ: ${data.job_id}`;
      setProgressUI({ status: "queued", progress: 2, message: "Đang xếp hàng...", filename: state.mode === "pdf" ? state.pdfFile.name : `${state.imageFiles.length} ảnh`, logs: [] });

      state.pollTimer = setInterval(async () => {
        try {
          const jr = await fetch(`/api/jobs/${state.currentJobId}`);
          const job = await jr.json();
          setProgressUI(job);

          if (job.status === "done") {
            clearInterval(state.pollTimer);
            state.pollTimer = null;
            state.extractedText = job.text || "";
            rawEditor.value = state.extractedText;
            renderPreview(state.extractedText);
            exportDocxBtn.disabled = !state.extractedText.trim();
            convertBtn.disabled = false;
            showToast("ok", "Chuyển đổi thành công!", "Bạn có thể kiểm tra trước khi tải file .docx.");
          } else if (job.status === "error") {
            clearInterval(state.pollTimer);
            state.pollTimer = null;
            convertBtn.disabled = false;
            showToast("err", "Lỗi chuyển đổi", job.error || "Không xác định");
          }
        } catch (pollErr) {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
          convertBtn.disabled = false;
        }
      }, 900);
    } catch (err) {
      convertBtn.disabled = false;
      showToast("err", "Lỗi gửi yêu cầu", err.message);
    }
  });

  // =========================================================
  // Preview & Raw Editor
  // =========================================================
  function renderPreview(mdText) {
    if (!mdText.trim()) {
      previewBody.innerHTML = '<p style="color:var(--ux-ink-3);">Chưa có nội dung.</p>';
      return;
    }
    if (window.marked) {
      previewBody.innerHTML = window.marked.parse(mdText, { breaks: true, gfm: true });
    } else {
      previewBody.textContent = mdText;
    }
    if (window.renderMathInElement) {
      try {
        window.renderMathInElement(previewBody, {
          delimiters: [
            { left: "$$", right: "$$", display: true },
            { left: "$", right: "$", display: false },
          ],
          throwOnError: false,
        });
      } catch {
        // Ignore math render errors in preview
      }
    }
  }

  rawEditor.addEventListener("input", () => {
    state.extractedText = rawEditor.value;
    exportDocxBtn.disabled = !state.extractedText.trim();
  });

  toggleViewBtn.addEventListener("click", () => {
    if (state.viewMode === "preview") {
      state.viewMode = "raw";
      rawEditor.value = state.extractedText;
      previewBody.hidden = true;
      rawEditor.hidden = false;
      toggleViewBtn.textContent = "Chế độ: Chỉnh sửa thô";
    } else {
      state.viewMode = "preview";
      state.extractedText = rawEditor.value;
      renderPreview(state.extractedText);
      rawEditor.hidden = true;
      previewBody.hidden = false;
      toggleViewBtn.textContent = "Chế độ: Xem trước";
    }
  });

  copyTextBtn.addEventListener("click", async () => {
    if (!state.extractedText.trim()) {
      showToast("warn", "Chưa có nội dung", "Hãy chuyển đổi tài liệu trước.");
      return;
    }
    await navigator.clipboard.writeText(state.extractedText);
    showToast("ok", "Đã sao chép", "Nội dung Markdown/HTML đã nằm trong Clipboard.");
  });

  // =========================================================
  // #004 Export .docx Download Button
  // =========================================================
  exportDocxBtn.addEventListener("click", async () => {
    const textToExport = state.viewMode === "raw" ? rawEditor.value : state.extractedText;
    if (!textToExport.trim()) return;

    exportBtnRoot.dataset.state = "run";
    exportDocxBtn.disabled = true;

    const baseName =
      state.mode === "pdf" && state.pdfFile
        ? state.pdfFile.name.replace(/\.pdf$/i, ".docx")
        : "converted_images.docx";

    try {
      const res = await fetch("/api/export/docx", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: textToExport,
          filename: baseName,
          job_id: state.currentJobId,
          include_original_images: state.mode === "images" && includeImagesCheck.checked,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Xuất file thất bại");
      }

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = baseName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);

      exportBtnRoot.dataset.state = "done";
      showToast("ok", "Xuất Word thành công", `Đã tải xuống ${baseName}`);
      setTimeout(() => {
        exportBtnRoot.dataset.state = "idle";
        exportDocxBtn.disabled = false;
      }, 2200);
    } catch (err) {
      exportBtnRoot.dataset.state = "idle";
      exportDocxBtn.disabled = false;
      showToast("err", "Lỗi xuất .docx", err.message);
    }
  });

  // =========================================================
  // QRCode Generator (Logo VNPT)
  // =========================================================
  qrLogoMode.addEventListener("change", () => {
    qrCustomLogoWrap.hidden = qrLogoMode.value !== "custom";
  });

  async function handleGenerateQr() {
    const content = qrContentInput.value.trim();
    if (!content) {
      showToast("warn", "Chưa có đường link", "Vui lòng nhập hoặc dán link cần tạo mã QRCode.");
      qrContentInput.focus();
      return;
    }
    if (qrLogoMode.value === "custom" && (!qrCustomLogoInput.files || !qrCustomLogoInput.files[0])) {
      showToast("warn", "Chưa chọn ảnh logo", "Vui lòng chọn tệp logo hoặc chuyển về Logo VNPT mặc định.");
      return;
    }

    generateQrBtn.disabled = true;
    const origText = generateQrBtn.textContent;
    generateQrBtn.textContent = "Đang tạo mã QRCode...";

    try {
      const form = new FormData();
      form.append("content", content);
      form.append("size", qrSize.value);
      form.append("fg_color", qrColor.value);
      form.append("logo_mode", qrLogoMode.value);
      form.append("caption", qrCaptionInput.value.trim());
      if (qrLogoMode.value === "custom" && qrCustomLogoInput.files[0]) {
        form.append("custom_logo", qrCustomLogoInput.files[0]);
      }

      const res = await fetch("/api/qrcode/generate", {
        method: "POST",
        body: form,
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Không thể tạo mã QRCode");
      }

      const blob = await res.blob();
      if (currentQrObjectUrl) URL.revokeObjectURL(currentQrObjectUrl);
      currentQrBlob = blob;
      currentQrObjectUrl = URL.createObjectURL(blob);

      qrPreviewImg.src = currentQrObjectUrl;
      qrPreviewImg.hidden = false;
      qrEmptyState.hidden = true;
      qrMetaUrl.textContent = content;
      qrMetaUrl.hidden = false;
      downloadQrBtn.disabled = false;
      copyQrBtn.disabled = false;

      showToast("ok", "Tạo QRCode thành công", "Đã chèn logo vào giữa mã QR, sẵn sàng quét & tải về.");
    } catch (err) {
      showToast("err", "Lỗi tạo QRCode", err.message);
    } finally {
      generateQrBtn.disabled = false;
      generateQrBtn.textContent = origText;
    }
  }

  generateQrBtn.addEventListener("click", handleGenerateQr);
  qrContentInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleGenerateQr();
    }
  });

  downloadQrBtn.addEventListener("click", () => {
    if (!currentQrBlob) return;
    const url = URL.createObjectURL(currentQrBlob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "vnpt_qrcode.png";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast("ok", "Đã tải ảnh QRCode", "Lưu thành công tệp vnpt_qrcode.png");
  });

  copyQrBtn.addEventListener("click", async () => {
    if (!currentQrBlob) return;
    try {
      if (navigator.clipboard && window.ClipboardItem) {
        await navigator.clipboard.write([new ClipboardItem({ "image/png": currentQrBlob })]);
        showToast("ok", "Đã sao chép ảnh QR", "Bạn có thể dán (Ctrl+V) trực tiếp vào Word, Zalo hoặc Email.");
      } else {
        throw new Error("Trình duyệt không hỗ trợ sao chép ảnh trực tiếp.");
      }
    } catch (err) {
      showToast("warn", "Không sao chép được ảnh", "Hãy dùng nút Tải ảnh QR (.png) bên dưới.");
    }
  });

  loadConfig();
})();
