# AetherAgent - Multimodal Agentic Application

AetherAgent is an autonomous decision-making application built with a FastAPI backend and a clean, responsive vanilla JS frontend. It accepts multiple input formats simultaneously (Text, Images, PDFs, Audio), extracts content, identifies the user's intent, and executes a planned sequence of tools to perform the desired task.

## Live Public Deployment
The application is live and accessible via Serveo at:
👉 **[https://e5534b45a07796b5-223-228-127-99.serveousercontent.com](https://e5534b45a07796b5-223-228-127-99.serveousercontent.com)**

*(Note: The server runs as a background process and utilizes a secure HTTPS tunnel to serve requests publicly.)*

---

## Architecture Diagram

```mermaid
graph TD
    %% Inputs
    subgraph Inputs [User Input Pipeline]
        TextQuery[Text Query]
        UploadImage[Image files - JPG/PNG]
        UploadPDF[PDF files - Scanned/Text]
        UploadAudio[Audio files - MP3/WAV/M4A]
    end

    %% Backend Engine
    subgraph Engine [AetherAgent Core Engine]
        direction TB
        MainAPI[FastAPI Router - main.py]
        Preprocessor[File Preprocessor - agent.py]
        Planner[Gemini Planner & Intent Analyzer]
        Executor[ReAct Plan Executor]
        CostCalc[Cost Estimator]
    end

    %% Tool Registry
    subgraph Tools [Tool Registry - tools.py]
        ImageOCR[OCR Image Tool]
        PDFOCR[OCR PDF Scanned Tool]
        AudioSTT[Audio Speech-to-Text Tool]
        YTFetch[YouTube Transcript Fetcher]
        Summarizer[Summarization Tool]
        Sentiment[Sentiment Analyzer]
        CodeExplain[Code Explanation Tool]
        Reasoning[Cross-Input Reasoner]
    end

    %% Outputs
    subgraph Outputs [Visual Frontend UI]
        ChatFeed[Chat Conversation Panel]
        TraceGraph[Timeline / Step Node Graph]
        ExtractedText[Extracted Content Preview]
        CostDisplay[Live Transaction Cost Details]
    end

    %% Connections
    TextQuery --> MainAPI
    UploadImage --> Preprocessor
    UploadPDF --> Preprocessor
    UploadAudio --> Preprocessor
    
    Preprocessor -->|OCR / Text Extraction| ExtractedText
    Preprocessor -->|Extracted Text + Query| Planner
    
    Planner -->|Ambiguous Intent| MainAPI
    Planner -->|Intent Clear -> Plan Steps| Executor
    
    Executor -->|Step 1| Tools
    Executor -->|Step 2| Tools
    Executor -->|Step N| Tools
    
    Tools -->|Step Results| Executor
    Executor -->|Final Response| ChatFeed
    Executor -->|Plan Progress Trace| TraceGraph
    CostCalc -->|Real-time Token Estimates| CostDisplay
```

---

## Core Features & System Behavior

1. **Multimodal Input Support**: Accepts text query along with one or more files (Images, PDFs, Audio) in a single request.
2. **Intent Parsing & Planning**: Automatically determines if the prompt is clear. If multiple tasks are possible or the request is ambiguous, it triggers the **Mandatory Follow-Up Question Rule** and requests clarification.
3. **Multi-Tool Chain Execution**:
   - Parses text in PDFs (falls back to Gemini PDF OCR for scanned documents).
   - Performs OCR on images.
   - Transcribes audio and computes duration.
   - Resolves cross-input references (e.g., extracting a YouTube URL found inside an uploaded PDF, fetching its transcript, and summarizing it).
4. **Interactive Dashboard UI**:
   - Beautiful dark/light glassmorphic layout.
   - **Cost Estimator**: Computes token usage and estimated API cost ($ USD) for transactions.
   - **Agent Execution Path**: Draws a vertical node graph timeline of tool calls.
   - **Extracted Content Preview**: Shows the raw text parsed from PDFs, images, and audio before synthesis.
   - **Response Streaming**: Streams plan progress logs, extracted text, and final synthesized answers via Server-Sent Events (SSE).

---

## Technical Stack & Design Choices

- **Backend**: FastAPI (Python 3.11/3.13) for high-performance async streaming responses.
- **Frontend**: Vanilla HTML5, CSS3, and JavaScript (ES6) for maximum responsiveness. Beautiful Google Fonts (Outfit, Inter, Fira Code), FontAwesome icons, glassmorphism backdrop-filters, custom HSL color palette.
- **AI Engine**: **Google GenAI SDK (`google-genai`)** for Gemini 2.5 Flash / 1.5 Flash models. It utilizes structured schema outputs (`response_schema` utilizing Pydantic models) to guarantee clean, structured tool outputs.
- **Document/Audio Processing**: `pypdf` for fast text extraction from documents, and `youtube-transcript-api` for subtitle fetching.

---

## Setup & Running Locally

### 1. Prerequisites
- Python 3.10 or higher installed.
- Valid Google Gemini API Key.

### 2. Installation
Clone/copy the workspace and install requirements:
```bash
pip install -r requirements.txt
```

### 3. Set Environment Variables
Create a `.env` file in the root directory:
```env
GEMINI_API_KEY=your_gemini_api_key_here
PORT=8000
HOST=0.0.0.0
```

### 4. Start the Application
Run the FastAPI application server:
```bash
python -m uvicorn backend.main:app --reload
```
Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser.

---

## Containerization & Docker Deployment

A Dockerfile is provided to containerize the application for easy deployments (Render, AWS, Hugging Face, etc.).

### Build the Image
```bash
docker build -t aetheragent .
```

### Run the Container
```bash
docker run -d -p 8000:8000 -e GEMINI_API_KEY="your_api_key" aetheragent
```

---

## Manual Cloud Deployment (e.g., Render)

To deploy this repository to Render:
1. Push this code to your GitHub account.
2. Go to **[dashboard.render.com](https://dashboard.render.com)**.
3. Click **New +** -> **Blueprints**.
4. Link your GitHub repository and authorize Render.
5. Render will automatically read the `render.yaml` configuration file and deploy the service using the `Dockerfile`.
6. Add your `GEMINI_API_KEY` under the Environment Variables section in the Render Web Service settings if needed.
