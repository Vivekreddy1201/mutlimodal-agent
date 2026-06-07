from fastapi import FastAPI, File, UploadFile, Form, Header, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import os
import json
import asyncio
from typing import Optional

from backend.config import config
from backend.agent import AgentCore, AgentPlan

app = FastAPI(title="Multi-Input Agentic Application", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
os.makedirs(FRONTEND_DIR, exist_ok=True)
import uuid

sessions = {}

def format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"

@app.post("/api/chat")
async def chat_endpoint(
    query: str = Form(""),
    session_id: str = Form(""),
    files: Optional[list[UploadFile]] = File(None),
    x_gemini_api_key: Optional[str] = Header(None)
):
    api_key = x_gemini_api_key or config.GEMINI_API_KEY
    if not api_key:
        raise HTTPException(
            status_code=400, 
            detail="Gemini API Key is missing. Please set it in the backend environment or provide it in the settings panel."
        )

    if not session_id:
        session_id = str(uuid.uuid4())
    if session_id not in sessions:
        sessions[session_id] = {
            "extracted_contents": {},
            "history": []
        }
    session_state = sessions[session_id]

    processed_files = []
    files_meta = []
    
    if files:
        for f in files:
            if not f.filename:
                continue
            f_bytes = await f.read()
            mime = f.content_type or "application/octet-stream"
            
            processed_files.append({
                "name": f.filename,
                "bytes": f_bytes,
                "mime": mime
            })
            files_meta.append({
                "name": f.filename,
                "mime": mime,
                "size": len(f_bytes),
                "duration": 0.0
            })

    async def sse_generator():
        loop = asyncio.get_event_loop()

        try:
            agent = AgentCore(api_key=api_key)
        except Exception as init_err:
            yield format_sse("error", {"detail": f"Failed to initialize Gemini Client: {str(init_err)}"})
            return

        extracted_contents = {}
        if processed_files:
            yield format_sse("log", {"message": "Pre-processing uploaded files..."})
            try:
                extracted_contents, preprocess_logs = await loop.run_in_executor(
                    None, agent.preprocess_files, processed_files
                )
                for log_line in preprocess_logs.split("\n"):
                    if log_line.strip():
                        yield format_sse("log", {"message": log_line})
                session_state["extracted_contents"].update(extracted_contents)
            except Exception as preprocess_err:
                yield format_sse("error", {"detail": f"File pre-processing failed: {str(preprocess_err)}"})
                return

        all_extracted_contents = session_state["extracted_contents"]

        for f in files_meta:
            name = f["name"]
            if name in all_extracted_contents and "duration" in all_extracted_contents[name]:
                f["duration"] = all_extracted_contents[name]["duration"]

        yield format_sse("log", {"message": "Analyzing intent and planning tool chain..."})
        
        cost_est = agent.estimate_cost(files_meta, query)
        yield format_sse("cost", cost_est)

        try:
            agent_plan = await loop.run_in_executor(
                None, agent.plan_agent_execution, query, all_extracted_contents, session_state["history"]
            )
        except Exception as plan_err:
            yield format_sse("error", {"detail": f"Agent planning failed: {str(plan_err)}"})
            return

        if agent_plan.is_ambiguous:
            yield format_sse("follow_up", {
                "question": agent_plan.follow_up_question,
                "reasoning": agent_plan.reasoning
            })
            return

        cost_est = agent.estimate_cost(files_meta, query, [step.model_dump() for step in agent_plan.plan])
        yield format_sse("cost", cost_est)

        try:
            def run_execution():
                return list(agent.execute_agent_plan(agent_plan, all_extracted_contents, session_state["history"]))
            
            execution_events = await loop.run_in_executor(None, run_execution)
            final_response = ""
            for event in execution_events:
                if event["type"] == "response":
                    final_response = event["data"]
                yield format_sse(event["type"], event["data"])
                
            if final_response:
                session_state["history"].append({"role": "user", "content": query})
                session_state["history"].append({"role": "assistant", "content": final_response})
        except Exception as exec_err:
            yield format_sse("error", {"detail": f"Execution loop encountered an error: {str(exec_err)}"})

    return StreamingResponse(sse_generator(), media_type="text/event-stream")

@app.get("/")
async def get_index():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Welcome."}

if os.path.exists(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="static")
