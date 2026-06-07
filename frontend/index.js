document.addEventListener("DOMContentLoaded", () => {
    const chatFeed = document.getElementById("chat-feed");
    const chatForm = document.getElementById("chat-form");
    const queryInput = document.getElementById("query-input");
    const fileUpload = document.getElementById("file-upload");
    const filePreviewStrip = document.getElementById("file-preview-strip");
    const sendBtn = document.getElementById("send-btn");
    
    const totalCostText = document.getElementById("total-cost");
    const costDetailsList = document.getElementById("cost-details-list");
    const planTimeline = document.getElementById("plan-timeline");
    const planReasoning = document.getElementById("plan-reasoning");
    const extractedPreviewContainer = document.getElementById("extracted-preview-container");
    
    const clearBtn = document.getElementById("clear-btn");
    const settingsBtn = document.getElementById("settings-btn");
    const settingsModal = document.getElementById("settings-modal");
    const closeSettings = document.getElementById("close-settings");
    const saveSettings = document.getElementById("save-settings");
    const apiKeyInput = document.getElementById("api-key-input");
    const themeToggle = document.getElementById("theme-toggle");
    
    let selectedFiles = [];
    let isProcessing = false;
    
    const welcomeHtml = chatFeed.innerHTML;
    let sessionId = sessionStorage.getItem("AETHER_SESSION_ID");
    if (!sessionId) {
        sessionId = crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).substring(2) + Date.now().toString(36);
        sessionStorage.setItem("AETHER_SESSION_ID", sessionId);
    }
    
    const savedKey = localStorage.getItem("GEMINI_API_KEY") || "";
    apiKeyInput.value = savedKey;
    
    themeToggle.addEventListener("click", () => {
        document.body.classList.toggle("light-theme");
        const isLight = document.body.classList.contains("light-theme");
        themeToggle.innerHTML = isLight ? '<i class="fa-solid fa-sun"></i>' : '<i class="fa-solid fa-moon"></i>';
    });

    settingsBtn.addEventListener("click", () => settingsModal.classList.remove("hidden"));
    closeSettings.addEventListener("click", () => settingsModal.classList.add("hidden"));
    saveSettings.addEventListener("click", () => {
        localStorage.setItem("GEMINI_API_KEY", apiKeyInput.value.trim());
        settingsModal.classList.add("hidden");
        appendSystemMessage("API key configuration updated.");
    });
    
    if (clearBtn) {
        clearBtn.addEventListener("click", () => {
            sessionId = crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).substring(2) + Date.now().toString(36);
            sessionStorage.setItem("AETHER_SESSION_ID", sessionId);
            
            chatFeed.innerHTML = welcomeHtml;
            selectedFiles = [];
            updateFilePreviewStrip();
            queryInput.value = "";
            queryInput.style.height = "auto";
            
            totalCostText.innerText = "$0.000000";
            costDetailsList.innerHTML = '<li class="empty-state">No costs calculated yet. Run a query.</li>';
            planReasoning.innerText = "";
            planReasoning.classList.add("hidden");
            planTimeline.innerHTML = '<div class="empty-state">Waiting for query to trace agent execution steps...</div>';
            extractedPreviewContainer.innerHTML = '<div class="empty-state">No content extracted yet. Upload files.</div>';
            
            appendSystemMessage("Session reset. Conversation history and uploaded files cleared.");
        });
    }
    
    fileUpload.addEventListener("change", (e) => {
        const files = Array.from(e.target.files);
        files.forEach(file => {
            if (!selectedFiles.some(f => f.name === file.name && f.size === file.size)) {
                selectedFiles.push(file);
            }
        });
        updateFilePreviewStrip();
        fileUpload.value = "";
    });
    
    function updateFilePreviewStrip() {
        if (selectedFiles.length === 0) {
            filePreviewStrip.classList.add("hidden");
            filePreviewStrip.innerHTML = "";
            return;
        }
        
        filePreviewStrip.classList.remove("hidden");
        filePreviewStrip.innerHTML = selectedFiles.map((file, idx) => {
            let icon = "fa-file-lines";
            if (file.type.includes("image")) icon = "fa-file-image";
            else if (file.type.includes("pdf")) icon = "fa-file-pdf";
            else if (file.type.includes("audio")) icon = "fa-file-audio";
            
            return `
                <div class="file-preview-card" data-index="${idx}">
                    <i class="fa-solid ${icon}"></i>
                    <span>${truncateString(file.name, 15)}</span>
                    <i class="fa-solid fa-xmark remove-preview" onclick="removeFile(${idx})"></i>
                </div>
            `;
        }).join("");
    }
    
    window.removeFile = (idx) => {
        selectedFiles.splice(idx, 1);
        updateFilePreviewStrip();
    };
    
    queryInput.addEventListener("input", function() {
        this.style.height = "auto";
        this.style.height = (this.scrollHeight) + "px";
    });

    function appendUserMessage(text, files) {
        const msgDiv = document.createElement("div");
        msgDiv.className = "message user-msg";
        
        let filesMarkup = "";
        if (files && files.length > 0) {
            filesMarkup = `<div class="msg-files-attached">` + 
                files.map(f => `<span class="badge"><i class="fa-solid fa-paperclip"></i> ${f.name}</span>`).join(" ") +
                `</div>`;
        }
        
        msgDiv.innerHTML = `
            <div class="msg-avatar"><i class="fa-solid fa-user"></i></div>
            <div class="msg-content">
                <p>${escapeHTML(text) || "<em>[Sent attached file(s) only]</em>"}</p>
                ${filesMarkup}
            </div>
        `;
        chatFeed.appendChild(msgDiv);
        scrollToBottom();
    }
    
    function appendAgentMessage(htmlContent) {
        const msgDiv = document.createElement("div");
        msgDiv.className = "message agent-msg";
        msgDiv.innerHTML = `
            <div class="msg-avatar"><i class="fa-solid fa-robot"></i></div>
            <div class="msg-content">
                ${htmlContent}
            </div>
        `;
        chatFeed.appendChild(msgDiv);
        scrollToBottom();
        return msgDiv;
    }
    
    function appendSystemMessage(text) {
        const msgDiv = document.createElement("div");
        msgDiv.className = "message system-msg";
        msgDiv.innerHTML = `<p>${escapeHTML(text)}</p>`;
        chatFeed.appendChild(msgDiv);
        scrollToBottom();
    }

    function appendFollowUpCard(question) {
        const cardDiv = document.createElement("div");
        cardDiv.className = "follow-up-card";
        cardDiv.innerHTML = `
            <h4><i class="fa-solid fa-circle-question"></i> Follow-Up Clarification Needed</h4>
            <p>${escapeHTML(question)}</p>
        `;
        
        const msgDiv = document.createElement("div");
        msgDiv.className = "message agent-msg";
        msgDiv.innerHTML = `<div class="msg-avatar"><i class="fa-solid fa-robot"></i></div>`;
        
        const contentDiv = document.createElement("div");
        contentDiv.className = "msg-content";
        contentDiv.appendChild(cardDiv);
        msgDiv.appendChild(contentDiv);
        
        chatFeed.appendChild(msgDiv);
        scrollToBottom();
    }

    chatForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        
        const query = queryInput.value.trim();
        if (query === "" && selectedFiles.length === 0) return;
        if (isProcessing) return;
        
        isProcessing = true;
        sendBtn.disabled = true;
        sendBtn.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i>';
        
        appendUserMessage(query, selectedFiles);
        
        const formData = new FormData();
        formData.append("query", query);
        formData.append("session_id", sessionId);
        selectedFiles.forEach(file => {
            formData.append("files", file);
        });
        
        queryInput.value = "";
        queryInput.style.height = "auto";
        selectedFiles = [];
        updateFilePreviewStrip();
        
        const agentMsgDiv = appendAgentMessage('<div class="log-stream"></div><div class="final-response-text text-muted">Thinking...</div>');
        const logStream = agentMsgDiv.querySelector(".log-stream");
        const responseTextEl = agentMsgDiv.querySelector(".final-response-text");
        
        const headers = {};
        const key = localStorage.getItem("GEMINI_API_KEY");
        if (key) {
            headers["X-Gemini-API-Key"] = key;
        }
        
        try {
            const response = await fetch("/api/chat", {
                method: "POST",
                body: formData,
                headers: headers
            });
            
            if (!response.ok) {
                const errData = await response.json().catch(() => ({}));
                throw new Error(errData.detail || "Server error occurred during execution.");
            }
            
            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            
            let buffer = "";
            
            while (true) {
                const { value, done } = await reader.read();
                if (done) break;
                
                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split("\n\n");
                buffer = lines.pop();
                
                for (const line of lines) {
                    if (line.trim().startsWith("event: ")) {
                        const eventMatch = line.match(/^event:\s*(.*)$/m);
                        const dataMatch = line.match(/^data:\s*(.*)$/m);
                        
                        if (eventMatch && dataMatch) {
                            const eventType = eventMatch[1].trim();
                            const data = JSON.parse(dataMatch[1].trim());
                            
                            handleAgentEvent(eventType, data, logStream, responseTextEl);
                        }
                    }
                }
            }
            
        } catch (error) {
            console.error(error);
            responseTextEl.innerHTML = `<span class="text-danger"><i class="fa-solid fa-circle-exclamation"></i> Error: ${error.message}</span>`;
        } finally {
            isProcessing = false;
            sendBtn.disabled = false;
            sendBtn.innerHTML = '<i class="fa-solid fa-arrow-up"></i>';
        }
    });
    
    function handleAgentEvent(event, data, logStream, responseTextEl) {
        switch (event) {
            case "log":
                const logItem = document.createElement("div");
                logItem.className = "log-message";
                logItem.innerHTML = `<i class="fa-solid fa-angle-right"></i> ${escapeHTML(data.message)}`;
                logStream.appendChild(logItem);
                scrollToBottom();
                break;
                
            case "cost":
                renderCostEstimation(data);
                break;
                
            case "plan_trace":
                renderPlanTimeline(data);
                break;
                
            case "extracted_text":
                renderExtractedContent(data);
                break;
                
            case "follow_up":
                responseTextEl.classList.add("hidden");
                logStream.classList.add("hidden");
                appendFollowUpCard(data.question);
                break;
                
            case "response":
                responseTextEl.innerHTML = formatMarkdown(data);
                responseTextEl.classList.remove("text-muted");
                scrollToBottom();
                break;
                
            case "error":
                responseTextEl.innerHTML = `<span class="text-danger"><i class="fa-solid fa-circle-exclamation"></i> Action failed: ${escapeHTML(data.detail)}</span>`;
                break;
        }
    }
    
    function renderCostEstimation(data) {
        totalCostText.innerText = `$${data.total_estimated_cost.toFixed(6)}`;
        costDetailsList.innerHTML = data.breakdown.map(b => `
            <li>
                <span>${escapeHTML(b.item)}</span>
                <span class="item-cost">$${b.cost.toFixed(6)}</span>
            </li>
        `).join("");
    }
    
    function renderPlanTimeline(data) {
        if (data.reasoning) {
            planReasoning.innerText = data.reasoning;
            planReasoning.classList.remove("hidden");
        }
        
        if (!data.steps || data.steps.length === 0) {
            planTimeline.innerHTML = '<div class="empty-state">No tools required for this query.</div>';
            return;
        }
        
        planTimeline.innerHTML = data.steps.map((step, idx) => {
            let statusClass = step.status || "pending";
            let argsStr = JSON.stringify(step.args);
            
            return `
                <div class="timeline-step ${statusClass}">
                    <div class="step-node"></div>
                    <div class="step-info">
                        <div class="step-title">Step ${idx+1}: ${step.tool}</div>
                        <div class="step-args" title='${escapeHTML(argsStr)}'>Args: ${escapeHTML(argsStr)}</div>
                    </div>
                </div>
            `;
        }).join("");
    }
    
    function renderExtractedContent(data) {
        const files = Object.keys(data);
        if (files.length === 0) {
            extractedPreviewContainer.innerHTML = '<div class="empty-state">No content extracted yet. Upload files.</div>';
            return;
        }
        
        extractedPreviewContainer.innerHTML = files.map(filename => {
            const fileData = data[filename];
            let icon = "fa-file-lines";
            if (fileData.type.includes("image")) icon = "fa-file-image";
            else if (fileData.type.includes("pdf")) icon = "fa-file-pdf";
            else if (fileData.type.includes("audio")) icon = "fa-file-audio";
            
            return `
                <div class="preview-file-card">
                    <div class="preview-file-header" onclick="togglePreviewCard(this)">
                        <div>
                            <i class="fa-solid ${icon}"></i>
                            <span>${escapeHTML(filename)}</span>
                        </div>
                        <i class="fa-solid fa-chevron-right preview-toggle-icon"></i>
                    </div>
                    <div class="preview-file-body">${escapeHTML(fileData.text || "[Empty/No text found]")}</div>
                </div>
            `;
        }).join("");
    }
    
    window.togglePreviewCard = (headerEl) => {
        const card = headerEl.closest(".preview-file-card");
        card.classList.toggle("open");
    };
    
    function truncateString(str, num) {
        if (str.length <= num) return str;
        return str.slice(0, num) + "...";
    }
    
    function escapeHTML(str) {
        if (!str) return "";
        return str.replace(/[&<>'"]/g, 
            tag => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[tag] || tag)
        );
    }
    
    function scrollToBottom() {
        chatFeed.scrollTop = chatFeed.scrollHeight;
    }
    
    function formatMarkdown(text) {
        if (!text) return "";
        let html = text
            .replace(/^### (.*$)/gim, '<h3>$1</h3>')
            .replace(/^## (.*$)/gim, '<h2>$1</h2>')
            .replace(/^# (.*$)/gim, '<h1>$1</h1>')
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/`(.*?)`/g, '<code>$1</code>')
            .replace(/^\s*-\s+(.*$)/gim, '<li>$1</li>');
            
        return `<div class="response-block">${html}</div>`;
    }
});
