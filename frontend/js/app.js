/* frontend/js/app.js */

/**
 * Global UI Elements & State Management
 * จัดการตัวแปรอ้างอิง DOM และสถานะเริ่มต้นของแอปพลิเคชัน
 */
const chatMessages = document.getElementById("chatMessages");
const chatInput = document.getElementById("chatInput");
const sendBtn = document.getElementById("sendBtn");
const uploadBtn = document.getElementById("uploadBtn");
const fileInput = document.getElementById("fileInput");
const toggleHistoryBtn = document.getElementById("toggleHistoryBtn");
const refreshHistoryBtn = document.getElementById("refreshHistoryBtn");
const closeHistoryBtn = document.getElementById("closeHistoryBtn"); 
const historyPanel = document.getElementById("historyPanel");
const historyBox = document.getElementById("historyBox");
const attachmentInfo = document.getElementById("attachmentInfo");

const modeSelect = document.getElementById("modeSelect");
const docSelect = document.getElementById("docSelect");
const modeSelectMobile = document.getElementById("modeSelectMobile");
const docSelectMobile = document.getElementById("docSelectMobile");

// Application State
let historyVisible = false;
let attachedFile = null;

// =============================================================================
// 🔐 SECURITY: DOMPurify Configuration
// =============================================================================
/**
 * ตั้งค่าการทำ Content Sanitization เพื่อป้องกันช่องโหว่ Cross-Site Scripting (XSS)
 * โดยอนุญาตเฉพาะ Tags และ Attributes ที่จำเป็นสำหรับการแสดงผล Markdown และ SVG เท่านั้น
 */
const sanitizeConfig = {
    ALLOWED_TAGS: [
        'b','i','em','strong','a','p','br','ul','ol','li',
        'table','thead','tbody','tr','th','td','caption',
        'div','span','details','summary',
        'svg','path','circle',
        'img'
    ],
    ALLOWED_ATTR: [
        'href','target','class','id','style',
        'fill','viewBox','d',
        'stroke','stroke-width','stroke-linecap','stroke-linejoin',
        'open',
        'src', 'alt'
    ],
    ALLOW_DATA_ATTR: false
};

// =============================================================================
// 🛠️ UI HELPER FUNCTIONS
// =============================================================================

/**
 * Synchronize และดึงค่าโหมดการทำงานปัจจุบัน (รองรับการแสดงผลแบบ Responsive)
 */
function getMode() {
    if (window.innerWidth < 768) {
        modeSelect.value = modeSelectMobile.value;
        return modeSelectMobile.value;
    }
    modeSelectMobile.value = modeSelect.value;
    return modeSelect.value;
}

/**
 * ดึงรหัสเอกสารที่ถูกเลือก (Selected Document ID) จาก Dropdown
 */
function getSelectedDocId() {
    if (window.innerWidth < 768) {
        docSelect.value = docSelectMobile.value;
        return docSelectMobile.value;
    }
    docSelectMobile.value = docSelect.value;
    return docSelect.value;
}

/**
 * ควบคุมการแสดงผลแผงประวัติการสนทนา (Side Panel)
 */
function showHistoryPanel() { 
    historyVisible = true; 
    historyPanel.classList.remove("translate-x-full"); 
    loadHistory(); 
}

function hideHistoryPanel() { 
    historyVisible = false; 
    historyPanel.classList.add("translate-x-full"); 
}

/**
 * เรนเดอร์ส่วนแสดงผลไฟล์แนบ (Attachment Badge) ก่อนทำการส่ง
 */
function renderAttachment() {
    if (!attachedFile) { attachmentInfo.innerHTML = ""; return; }
    attachmentInfo.innerHTML = `
        <div class="inline-flex items-center gap-2 px-3 py-1.5 bg-brand-50 text-brand-700 rounded-lg text-xs font-semibold border border-brand-100 shadow-sm animate-fadeIn">
            <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
            <span class="truncate max-w-[200px]">${attachedFile.name}</span>
            <button id="removeAttachmentBtn" class="ml-1 p-0.5 hover:bg-white hover:text-red-500 rounded-full transition">✕</button>
        </div>`;
    
    // Cleanup Listener: ล้างสถานะไฟล์แนบ
    document.getElementById("removeAttachmentBtn").onclick = () => { 
        attachedFile = null; 
        fileInput.value = ""; 
        renderAttachment(); 
    };
}

// =============================================================================
// 🧠 CORE CHAT & DATA LOGIC
// =============================================================================

/**
 * ดึงรายชื่อเอกสารที่มีอยู่ในระบบจาก Backend มาแสดงในเมนูตัวเลือก (Filter)
 */
async function fetchDocuments() {
    try {
        const res = await fetch("/documents");
        if (!res.ok) return;
        const data = await res.json();
        const docs = data.documents || [];
        const currentVal = docSelect.value;

        // อัปเดตเมนูทั้งใน Desktop และ Mobile Version
        [docSelect, docSelectMobile].forEach(sel => {
            sel.innerHTML = '<option value="">📚 ค้นหาทุกเอกสาร (All)</option>';
            docs.forEach(doc => {
                const opt = document.createElement("option");
                opt.value = doc.id;  
                opt.text = `📄 ${doc.name}`;  
                sel.add(opt);
            });
            
            // รักษาค่าที่ผู้ใช้เลือกไว้เดิม (State Persistence)
            const optionExists = Array.from(sel.options).some(o => o.value === currentVal);
            if (optionExists && currentVal) sel.value = currentVal;
        });
    } catch (e) {
        console.error("Failed to load documents:", e);
    }
}

/**
 * แยกส่วนประกอบของตาราง (Tables) ออกจากข้อความดิบเพื่อใช้ในการเรนเดอร์แบบ UI Components
 */
function extractTablesFromHtml(html) {
    const temp = document.createElement("div");
    temp.innerHTML = html;
    
    const tables = Array.from(temp.querySelectorAll("table"));
    const result = tables.map((t, idx) => {
        let title = t.getAttribute("data-title") || "";
        if (!title) {
            const caption = t.querySelector("caption");
            if (caption) title = caption.textContent.trim();
        }
        if (!title) title = `ตารางที่ ${idx + 1}`;
        
        return {
            title: title,
            html: t.outerHTML
        };
    });
    
    // ลบตารางออกจากข้อความหลักเพื่อไม่ให้เกิดการแสดงซ้ำ
    tables.forEach(t => t.remove());
    
    return {
        text: temp.innerHTML.trim(),
        tables: result
    };
}

/**
 * เรนเดอร์ข้อความคำตอบพร้อมความปลอดภัย (XSS Prevention)
 */
function renderAnswerText(textContainer, text) {
    const cleanHtml = (typeof DOMPurify !== 'undefined') 
        ? DOMPurify.sanitize(text || "", sanitizeConfig)
        : (text || "");
    textContainer.innerHTML = cleanHtml;
}

/**
 * เรนเดอร์ชุดตารางข้อมูลในรูปแบบ Accordion (Collapse/Expand)
 */
function renderAnswerTables(tablesContainer, tables) {
    tablesContainer.innerHTML = "";
    if (!tables || tables.length === 0) return;

    tables.forEach((tbl, idx) => {
        const details = document.createElement("details");
        details.className = "border border-slate-200 rounded-lg bg-white shadow-sm overflow-hidden mb-3 group";
        details.open = idx === 0; // เปิดตารางแรกโดยอัตโนมัติเพื่อ UX

        const summary = document.createElement("summary");
        summary.className = "cursor-pointer px-4 py-2.5 font-semibold text-sm text-slate-700 bg-slate-50 hover:bg-slate-100 transition flex items-center justify-between select-none list-none";

        const cleanTitle = (typeof DOMPurify !== 'undefined') 
            ? DOMPurify.sanitize(tbl.title || `ตารางที่ ${idx + 1}`, sanitizeConfig)
            : (tbl.title || `ตารางที่ ${idx + 1}`);

        summary.innerHTML = `
            <span class="flex items-center gap-2">
                <svg class="w-4 h-4 text-brand-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 10h18M3 14h18m-9-4v8m-7 0h14a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z"></path>
                </svg>
                ${cleanTitle}
            </span>
            <svg class="w-4 h-4 text-slate-400 transform transition-transform group-open:rotate-180 details-chevron" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
            </svg>
        `;

        const body = document.createElement("div");
        body.className = "px-2 py-3 overflow-x-auto bg-white";

        const cleanTableHtml = (typeof DOMPurify !== 'undefined') 
            ? DOMPurify.sanitize(tbl.html || "", sanitizeConfig)
            : (tbl.html || "");
        body.innerHTML = cleanTableHtml;

        details.appendChild(summary);
        details.appendChild(body);
        tablesContainer.appendChild(details);
    });
}

/**
 * จัดการเรื่องการเลื่อนหน้าจอไปยังข้อความล่าสุด (Smooth Scrolling)
 */
function scrollToBottom() {
    // ใช้ requestAnimationFrame เพื่อให้แน่ใจว่าเบราว์เซอร์ทำการเรนเดอร์โหนดใหม่เสร็จสิ้นแล้ว
    requestAnimationFrame(() => {
        requestAnimationFrame(() => {
            const dummy = document.getElementById("scrollDummy");
            if (dummy) {
                dummy.scrollIntoView({ behavior: "smooth", block: "nearest" });
            } else {
                chatMessages.scrollTop = chatMessages.scrollHeight;
            }
        });
    });
}

/**
 * สังเคราะห์และแสดงผลข้อความสนทนา (Message Component Synthesis)
 */
function appendMessage(role, text, options = {}) {
    const isUser = role === "user";
    const wrapper = document.createElement("div");
    wrapper.className = `flex w-full mb-6 msg-animate ${isUser ? "justify-end" : "justify-start"}`;

    // สร้างส่วน Avatar (SVG Icons)
    const avatar = document.createElement("div");
    avatar.className = `flex-none w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold shadow-sm ${isUser ? "bg-brand-600 text-white order-2 ml-3" : "bg-white border border-slate-200 text-brand-600 order-1 mr-3"}`;
    avatar.innerHTML = isUser 
        ? '<svg class="w-4 h-4" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M10 9a3 3 0 100-6 3 3 0 000 6zm-7 9a7 7 0 1114 0H3z" clip-rule="evenodd" /></svg>' 
        : '<svg class="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>';

    // สร้างกรอบข้อความ (Message Bubble)
    const bubble = document.createElement("div");
    bubble.className = `relative max-w-[85%] md:max-w-[75%] px-5 py-3.5 text-sm leading-relaxed shadow-sm ${isUser ? "bg-brand-600 text-white rounded-2xl rounded-tr-sm order-1" : "bg-white border border-slate-100 text-slate-700 rounded-2xl rounded-tl-sm order-2"}`;

    const textContainer = document.createElement("div");
    textContainer.className = "whitespace-pre-wrap font-sans prose prose-sm max-w-none answer-text-content";
    
    const tablesContainer = document.createElement("div");
    tablesContainer.className = "mt-3 space-y-3 answer-tables-content";
    
    let answerText = text;
    let answerTables = options.tables || [];
    
    // ตรรกะตรวจจับตารางภายในข้อความ (Inline Table Recognition)
    if (!answerTables.length && (text.includes("<table") || text.includes("&lt;table"))) {
        const decodedText = text.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"');
        const extracted = extractTablesFromHtml(decodedText);
        answerText = extracted.text;
        answerTables = extracted.tables;
    }

    // แปลงรูปแบบ Shortcode [SHOW_IMAGE: path] ให้เป็นแท็กรูปภาพจริง
    answerText = answerText.replace(/\[SHOW_IMAGE:\s*([^\]]+)\]/g, (match, path) => {
        const cleanPath = path.trim();
        return `<div class="my-4"><img src="/${cleanPath}" alt="Result Image" class="max-w-full h-auto rounded-lg shadow-md border border-gray-200"></div>`;
    });
    
    renderAnswerText(textContainer, answerText);
    bubble.appendChild(textContainer);
    
    if (answerTables.length > 0) {
        renderAnswerTables(tablesContainer, answerTables);
        bubble.appendChild(tablesContainer);
    }

    // แสดงส่วนข้อมูลประกอบ (Metadata & Sources) เฉพาะคำตอบจาก AI
    if (!isUser && (options.intent || (options.sources && options.sources.length))) {
        const meta = document.createElement("div");
        meta.className = "mt-3 pt-3 border-t border-slate-100 flex flex-col gap-2";

        if (options.intent) {
            meta.innerHTML += `<span class="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-slate-100 text-slate-500 border border-slate-100 w-fit">Intent: ${options.intent}</span>`;
        }

        if (options.sources && options.sources.length) {
            const sourceId = 'source-' + Math.random().toString(36).substr(2, 9);
            const toggleBtn = document.createElement("button");
            toggleBtn.className = "text-[10px] font-bold text-slate-400 hover:text-brand-600 transition flex items-center gap-1 mt-1 bg-slate-50 px-2 py-1 rounded border border-slate-100 w-fit";
            toggleBtn.innerHTML = `<span>▶ แสดงแหล่งที่มา (Sources)</span>`;
            toggleBtn.onclick = () => {
                const el = document.getElementById(sourceId);
                const isHidden = el.classList.contains('hidden');
                el.classList.toggle('hidden');
                toggleBtn.innerHTML = isHidden ? `<span>▼ ซ่อนแหล่งที่มา</span>` : `<span>▶ แสดงแหล่งที่มา (Sources)</span>`;
                scrollToBottom();
            };
            meta.appendChild(toggleBtn);

            const sourceContainer = document.createElement("div");
            sourceContainer.id = sourceId;
            sourceContainer.className = "hidden mt-2 bg-slate-50 rounded-lg p-2.5 text-xs text-slate-500 border border-slate-100/80 transition-all";
            
            const ul = document.createElement("ul");
            ul.className = "space-y-1.5 pl-1";
            options.sources.forEach(s => {
                const li = document.createElement("li");
                li.className = "flex gap-2 items-start";
                li.innerHTML = `<span class="w-1.5 h-1.5 rounded-full bg-brand-400 mt-1.5 flex-none"></span>
                                <span class="opacity-90 break-all">
                                    <span class="font-semibold text-slate-700">Doc:</span> ${s.doc_id || "?"} 
                                    <span class="text-slate-300">|</span> 
                                    <span class="font-semibold text-slate-700">Page:</span> ${s.page || "?"} 
                                    <span class="text-slate-300">|</span> 
                                    <span class="italic text-slate-400">${s.source || "text"}</span>
                                </span>`;
                ul.appendChild(li);
            });
            sourceContainer.appendChild(ul);
            meta.appendChild(sourceContainer);
        }
        bubble.appendChild(meta);
    }

    wrapper.appendChild(avatar);
    wrapper.appendChild(bubble);
    chatMessages.appendChild(wrapper);

    // ปรับปรุง Scroll Dummy เพื่อรับประกันพฤติกรรมการเลื่อนที่ถูกต้อง
    const oldDummy = document.getElementById("scrollDummy");
    if (oldDummy) oldDummy.remove();

    const dummy = document.createElement("div");
    dummy.id = "scrollDummy";
    dummy.style.height = "150px"; 
    dummy.style.width = "100%";
    dummy.style.flexShrink = "0";
    chatMessages.appendChild(dummy);

    scrollToBottom();
}

/**
 * จัดการการอัปโหลดไฟล์ไปยัง API Server
 */
async function uploadFileToBackend(file, docId) {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("doc_id", docId);
    formData.append("doc_type", "");
    const res = await fetch("/upload", { method: "POST", body: formData });
    if (!res.ok) throw new Error(await res.text());
    return await res.json();
}

/**
 * Main Controller: จัดการกระบวนการส่งข้อความ/ไฟล์ และประมวลผลคำตอบ
 */
async function sendMessage() {
    const text = chatInput.value.trim();
    if (!text && !attachedFile) return;
    
    const mode = getMode();
    const selectedDocId = getSelectedDocId(); 
    
    const fileToUpload = attachedFile;
    attachedFile = null;
    renderAttachment();

    // แสดงข้อความของผู้ใช้บน UI
    if (text) appendMessage("user", text);
    else if (fileToUpload) appendMessage("user", `🔎 แนบไฟล์: ${fileToUpload.name}`);
    
    chatInput.value = "";
    chatInput.style.height = "auto";

    // จัดการลำดับความสำคัญ: อัปโหลดไฟล์ก่อน (ถ้ามี)
    if (fileToUpload) {
        try {
            const defaultDocId = fileToUpload.name.replace(/\.[^.]+$/, "");
            const docId = prompt("ตั้งชื่อ Doc ID:", defaultDocId) || defaultDocId;
            
            appendMessage("assistant", `⏳ กำลังอัปโหลดและประมวลผล... (ID: ${docId})`, { label: "System" });
            const res = await uploadFileToBackend(fileToUpload, docId);
            
            appendMessage("assistant", `✅ อัปโหลดสำเร็จ! ระบบประมวลผลเสร็จสิ้น: ${res.page_count} หน้า`, { label: "System" });
            
            // รีเฟรชรายการเอกสารใหม่เข้าสู่เมนูตัวเลือก
            await fetchDocuments();
        } catch (err) {
            console.error(err);
            appendMessage("assistant", "❌ Error: " + err.message, { label: "Error" });
            attachedFile = fileToUpload;
            renderAttachment();
            if (!text) return;
        }
    }

    // จัดการการส่งคำถามไปยัง AI (Inference Stage)
    if (text) {
        const loadingId = "loading-" + Date.now();
        const loadingWrapper = document.createElement("div");
        loadingWrapper.id = loadingId;
        loadingWrapper.className = "flex w-full mb-6 justify-start msg-animate";
        loadingWrapper.innerHTML = `
            <div class="flex-none w-8 h-8 rounded-full bg-white border border-slate-200 text-brand-600 flex items-center justify-center mr-3 shadow-sm">
                <svg class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg>
            </div>
            <div class="bg-white border border-slate-100 text-slate-500 rounded-2xl rounded-tl-sm px-5 py-3.5 shadow-sm text-sm">กำลังสืบค้นข้อมูลและสรุปคำตอบ...</div>`;
        
        const dummy = document.getElementById("scrollDummy");
        if (dummy) chatMessages.insertBefore(loadingWrapper, dummy);
        else chatMessages.appendChild(loadingWrapper);
        
        scrollToBottom();

        try {
            const payload = { 
                query: text, 
                doc_ids: selectedDocId ? [selectedDocId] : null, 
                top_k: 20, 
                mode: mode 
            };
            
            const res = await fetch("/ask", { 
                method: "POST", 
                headers: { "Content-Type": "application/json" }, 
                body: JSON.stringify(payload) 
            });
            
            if (!res.ok) throw new Error("API Error: " + res.status);
            const data = await res.json();
            
            const loadingEl = document.getElementById(loadingId);
            if(loadingEl) loadingEl.remove();
            
            // แสดงผลลัพธ์พร้อมข้อมูลอ้างอิงและตาราง
            appendMessage("assistant", data.answer || "(ไม่พบข้อมูลที่ต้องการ)", { 
                intent: data.intent, 
                sources: data.sources || [],
                tables: data.tables || []
            });
            
        } catch (err) {
            const loadingEl = document.getElementById(loadingId);
            if(loadingEl) loadingEl.remove();
            appendMessage("assistant", "❌ Error: " + err.message, { label: "Error" });
        }
    }
}

/**
 * โหลดประวัติการสนทนาจาก Database (History Synchronization)
 */
async function loadHistory() {
    historyBox.innerHTML = '<div class="flex justify-center py-10"><div class="w-6 h-6 border-2 border-brand-500 border-t-transparent rounded-full animate-spin"></div></div>';
    try {
        const res = await fetch(`/history?limit=50`);
        if (!res.ok) throw new Error("Load failed");
        
        let data = await res.json();
        
        // 🔄 จัดลำดับใหม่: ใหม่สุดอยู่บน (Descending order by timestamp)
        data = data.reverse(); 

        if (!data.length) { 
            historyBox.innerHTML = '<p class="text-center text-slate-400 mt-10">... ยังไม่มีประวัติการใช้งาน ...</p>'; 
            return; 
        }

        historyBox.innerHTML = data.map((item) => `
            <div class="mb-4 pb-4 border-b border-slate-100 last:border-0 hover:bg-slate-50 p-2 rounded transition cursor-default">
              <div class="flex justify-between items-center mb-1">
                <span class="text-[10px] font-bold text-slate-400 uppercase bg-slate-100 px-1.5 py-0.5 rounded">${item.mode || "Auto"}</span>
                <span class="text-[10px] text-slate-400">${item.ts ? item.ts.substring(0, 10) : ""}</span>
              </div>
              <div class="font-medium text-slate-800 text-sm mb-1 line-clamp-2">Q: ${(item.query || "").replace(/\n/g, " ")}</div>
              <div class="text-slate-500 text-xs pl-2 border-l-2 border-brand-200 line-clamp-3">A: ${(item.answer || "").replace(/\n/g, " ")}</div>
            </div>`).join("");
    } catch (err) { 
        historyBox.innerHTML = `<p class="text-center text-red-400 mt-10">Load Error: ${err.message}</p>`; 
    }
}

// =============================================================================
// 🖱️ INTERFACE EVENT LISTENERS
// =============================================================================

sendBtn.onclick = () => sendMessage();

// รองรับการส่งด้วยปุ่ม Enter (และอนุญาตให้ขึ้นบรรทัดใหม่ด้วย Shift+Enter)
chatInput.addEventListener("keydown", (e) => { 
    if (e.key === "Enter" && !e.shiftKey) { 
        e.preventDefault(); 
        sendMessage(); 
    } 
});

// ระบบปรับความสูงของ Input อัตโนมัติ (Auto-resize Textarea)
chatInput.addEventListener("input", () => { 
    chatInput.style.height = "auto"; 
    chatInput.style.height = Math.min(chatInput.scrollHeight, 160) + "px"; 
});

uploadBtn.onclick = () => fileInput.click();

fileInput.onchange = (e) => { 
    if (e.target.files[0]) { 
        attachedFile = e.target.files[0]; 
        renderAttachment(); 
    } 
    fileInput.value = ""; 
};

toggleHistoryBtn.onclick = () => { 
    if (historyVisible) hideHistoryPanel(); else showHistoryPanel(); 
};

refreshHistoryBtn.onclick = () => loadHistory();

// แก้ไข Event Listener สำหรับการปิดแผงประวัติ
if (closeHistoryBtn) {
    closeHistoryBtn.addEventListener("click", (e) => {
        e.preventDefault();
        hideHistoryPanel();
    });
}

// =============================================================================
// 🚀 INITIALIZATION
// =============================================================================
fetchDocuments();
setTimeout(() => { 
    appendMessage("assistant", "สวัสดีครับ/ค่ะ! 👋 ผมพร้อมช่วยสืบค้นข้อมูลจากเอกสารของคุณแล้วครับ\n\n**Tip:** หากต้องการเจาะจงค้นหาเฉพาะเอกสารใดเอกสารหนึ่ง สามารถเลือกได้จากเมนูด้านบนนะครับ", { label: "System" }); 
}, 500);