from google import genai
from google.genai import types
from pydantic import BaseModel, Field
import json
import re
from typing import Generator, Any

from backend.config import config
from backend.utils import extract_text_from_pdf
from backend.tools import (
    ocr_image,
    ocr_pdf,
    transcribe_audio,
    fetch_youtube_transcript,
    summarize_text,
    analyze_sentiment,
    explain_code,
    cross_input_reasoning,
    get_model_name,
    generate_content_with_retry
)

class PlanStep(BaseModel):
    tool: str = Field(description="The name of the tool to execute. Options: 'fetch_youtube_transcript', 'summarize', 'analyze_sentiment', 'explain_code', 'cross_input_reasoning', 'conversational_reply'.")
    args_json: str = Field(description="JSON-encoded string of arguments to pass to the tool. E.g., for 'fetch_youtube_transcript' use '{\"url\": \"...\"}', for 'summarize' use '{\"text\": \"...\"}', for 'analyze_sentiment' use '{\"text\": \"...\"}', for 'explain_code' use '{\"code\": \"...\"}', for 'cross_input_reasoning' use '{\"query\": \"...\", \"context\": \"...\"}', for 'conversational_reply' use '{\"query\": \"...\", \"context\": \"...\"}'. You can refer to outputs of previous steps using '$$result_N$$' (e.g. '$$result_0$$' is the output of the first step).")

class AgentPlan(BaseModel):
    is_ambiguous: bool = Field(description="True if the user's intent/query is not clear, or if multiple tasks are equally plausible and you cannot proceed without asking a clarifying question.")
    follow_up_question: str | None = Field(description="A short, clear follow-up question if is_ambiguous is True. Otherwise, None.")
    plan: list[PlanStep] = Field(description="A sequence of steps to run if is_ambiguous is False. This should be the minimal viable tool sequence to accomplish the user's goal.")
    reasoning: str = Field(description="A brief explanation of why you made this plan or why you need to ask a follow-up question.")

class AgentCore:
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or config.GEMINI_API_KEY
        self.client = genai.Client(api_key=self.api_key) if self.api_key else None
        
    def estimate_cost(self, files_meta: list[dict], query: str, plan: list[dict] = None) -> dict:
        cost_breakdown = []
        total_cost = 0.0
        
        for f in files_meta:
            filename = f.get("name", "")
            mime = f.get("mime", "")
            size = f.get("size", 0)
            
            if "image" in mime:
                cost = 0.00002
                total_cost += cost
                cost_breakdown.append({"item": f"OCR for image: {filename}", "cost": cost})
            elif "audio" in mime:
                duration = f.get("duration", 0)
                if not duration:
                    duration = size / (32 * 1024)
                cost = duration * 0.000033
                total_cost += cost
                cost_breakdown.append({"item": f"Transcription for audio: {filename} ({int(duration)}s)", "cost": round(cost, 6)})
            elif "pdf" in mime:
                cost_breakdown.append({"item": f"PDF local text extraction: {filename}", "cost": 0.0})
                
        planning_input_cost = (len(query) / 4 + 1000) * 0.000000075
        planning_output_cost = 250 * 0.0000003
        planning_cost = planning_input_cost + planning_output_cost
        total_cost += planning_cost
        cost_breakdown.append({"item": "Gemini Planner & Intent Analyzer", "cost": round(planning_cost, 6)})
        
        if plan:
            for i, step in enumerate(plan):
                tool = step.get("tool", "")
                tool_cost = 0.0001
                if tool == "summarize":
                    tool_cost = 0.00015
                elif tool == "explain_code":
                    tool_cost = 0.0002
                elif tool == "cross_input_reasoning":
                    tool_cost = 0.00025
                elif tool == "analyze_sentiment":
                    tool_cost = 0.00008
                elif tool == "conversational_reply":
                    tool_cost = 0.0001
                
                total_cost += tool_cost
                cost_breakdown.append({"item": f"Tool execution [{i}]: {tool}", "cost": round(tool_cost, 6)})
                
        return {
            "total_estimated_cost": round(total_cost, 6),
            "breakdown": cost_breakdown
        }

    def preprocess_files(self, files: list[dict]) -> tuple[dict[str, dict[str, Any]], str]:
        extracted_data = {}
        logs = []
        
        for file_info in files:
            name = file_info["name"]
            content_bytes = file_info["bytes"]
            mime = file_info["mime"]
            
            logs.append(f"Processing uploaded file: '{name}' ({mime})")
            
            if "image" in mime:
                logs.append(f"Running Gemini OCR on image: '{name}'...")
                ocr_data = ocr_image(self.client, content_bytes, mime)
                extracted_data[name] = {
                    "type": "image",
                    "text": ocr_data.get("transcript", ""),
                    "confidence": ocr_data.get("confidence", 1.0)
                }
                logs.append(f"OCR completed for '{name}'. Confidence: {ocr_data.get('confidence', 1.0)*100:.1f}%. Extracted {len(ocr_data.get('transcript', ''))} characters.")
                
            elif "audio" in mime:
                logs.append(f"Running Gemini transcription on audio: '{name}'...")
                audio_data = transcribe_audio(self.client, content_bytes, mime)
                extracted_data[name] = {
                    "type": "audio",
                    "text": audio_data.get("transcript", ""),
                    "duration": audio_data.get("duration", 0.0)
                }
                logs.append(f"Audio transcription completed for '{name}'. Duration: {audio_data.get('duration', 0.0):.1f}s. Extracted {len(audio_data.get('transcript', ''))} characters.")
                
            elif "pdf" in mime or mime == "application/pdf":
                logs.append(f"Parsing PDF text for: '{name}'...")
                pdf_text = extract_text_from_pdf(content_bytes)
                
                if not pdf_text:
                    logs.append(f"No text extracted via PyPDF. Falling back to Gemini OCR for PDF: '{name}'...")
                    ocr_data = ocr_pdf(self.client, content_bytes)
                    extracted_data[name] = {
                        "type": "pdf (scanned)",
                        "text": ocr_data.get("transcript", ""),
                        "confidence": ocr_data.get("confidence", 1.0)
                    }
                    logs.append(f"PDF OCR completed. Confidence: {ocr_data.get('confidence', 1.0)*100:.1f}%. Extracted {len(ocr_data.get('transcript', ''))} characters.")
                else:
                    extracted_data[name] = {
                        "type": "pdf (text)",
                        "text": pdf_text
                    }
                    logs.append(f"PDF parsed successfully. Extracted {len(pdf_text)} characters.")
            else:
                try:
                    text = content_bytes.decode("utf-8")
                    extracted_data[name] = {
                        "type": "text",
                        "text": text
                    }
                    logs.append(f"Extracted plain text from '{name}'. Characters: {len(text)}")
                except Exception as e:
                    logs.append(f"Warning: Could not extract text from file '{name}' ({mime}). Error: {str(e)}")
                    extracted_data[name] = {
                        "type": "unknown",
                        "text": ""
                    }
                    
        return extracted_data, "\n".join(logs)

    def plan_agent_execution(self, query: str, extracted_contents: dict, history: list[dict] = None) -> AgentPlan:
        contents_str = ""
        for filename, data in extracted_contents.items():
            contents_str += f"=== File: {filename} (Type: {data.get('type')}) ===\n"
            contents_str += f"{data.get('text')}\n"
            if "duration" in data:
                contents_str += f"Duration: {data['duration']} seconds\n"
            contents_str += "=========================================\n\n"
            
        history_str = ""
        if history:
            for turn in history:
                role = "User" if turn["role"] == "user" else "Assistant"
                history_str += f"{role}: {turn['content']}\n"

        system_prompt = (
            "You are the Core Agent Planner. Your job is to analyze the user's text query and the contents of any uploaded files, "
            "then decide the best course of action.\n\n"
            "Here are the rules you MUST follow:\n"
            "1. **Determine Intent Ambiguity**: If the user's query is vague, incomplete, or if multiple tasks are equally plausible "
            "and you cannot proceed without asking a clarifying question. If the user refers to past interactions or uploaded files, use the Conversation History to understand their context.\n"
            "2. **Minimal Viable Tool Sequence**: If the intent is clear, construct a sequence of tool calls to achieve the goal. "
            "Available tools are:\n"
            "  - `fetch_youtube_transcript(url)`: Use this if the user wants to get/summarize/analyze a YouTube video, "
            "and a YouTube link is provided (either in the query or extracted from a PDF/image/text file).\n"
            "  - `summarize(text)`: Use this when the user explicitly requests a summary, or when transcribing audio "
            "where a summary is expected. Output must follow the 1-line + 3 bullets + 5-sentence format.\n"
            "  - `analyze_sentiment(text)`: Use this if the user wants to understand sentiment or feelings.\n"
            "  - `explain_code(code)`: Use this if the user uploads code (or an image containing code) and asks to explain it, debug it, or analyze it.\n"
            "  - `cross_input_reasoning(query, context)`: Use this to answer specific natural language questions using the combined text content from one or multiple files. DO NOT use this if no files are uploaded (i.e. context is empty).\n"
            "  - `conversational_reply(query, context)`: Use this for general conversational queries (e.g., 'hello', 'who are you', 'how does this work'). If no files are uploaded (context is empty) and no other specific tools are requested, always use this tool for conversational or general informational queries.\n\n"
            "3. **Cross-Input References**: If the query requires a link inside a PDF to be fetched and summarized, the plan should run `fetch_youtube_transcript` followed by `summarize`. "
            "Refer to the output of previous steps using the syntax `$$result_N$$` where N is the index of the step (e.g. `$$result_0$$`).\n"
            "4. **Format Validation**: Ensure the final step produces the exact type of output requested. All final outputs should resolve to plain text.\n"
            "5. **Empty Context Handling**: If no files are uploaded (i.e., Extracted File Contents is empty) and the user asks a general question, do NOT use 'cross_input_reasoning'. Use 'conversational_reply' instead."
        )
        
        user_prompt = (
            f"Conversation History:\n{history_str}\n\n"
            f"User Query: {query}\n\n"
            f"Extracted File Contents:\n{contents_str}\n"
            "Construct your agent plan. Output JSON matching the AgentPlan schema."
        )
        
        try:
            response = generate_content_with_retry(
                client=self.client,
                contents=[system_prompt, user_prompt],
                response_mime_type="application/json",
                response_schema=AgentPlan,
                temperature=0.0
            )
            return AgentPlan.model_validate_json(response.text)
        except Exception as err:
            print(f"Failed planning execution: {err}")
            fallback_tool = "conversational_reply" if not extracted_contents else "cross_input_reasoning"
            return AgentPlan(
                is_ambiguous=False,
                follow_up_question=None,
                plan=[
                    PlanStep(
                        tool=fallback_tool,
                        args_json=json.dumps({"query": query, "context": contents_str})
                    )
                ],
                reasoning=f"Fallback plan due to API planning error: {str(err)}"
            )

    def execute_agent_plan(self, agent_plan: AgentPlan, extracted_contents: dict, history: list[dict] = None) -> Generator[dict, None, None]:
        def get_step_args(s):
            try:
                return json.loads(s.args_json) if hasattr(s, 'args_json') and s.args_json else getattr(s, 'args', {})
            except Exception as e:
                print(f"Error parsing step args: {e}")
                return {}

        yield {
            "type": "plan_trace",
            "data": {
                "reasoning": agent_plan.reasoning,
                "steps": [{"tool": step.tool, "args": get_step_args(step), "status": "pending"} for step in agent_plan.plan]
            }
        }
        
        yield {
            "type": "extracted_text",
            "data": extracted_contents
        }
        
        results = []
        failed_steps = set()
        
        for i, step in enumerate(agent_plan.plan):
            tool = step.tool
            args = get_step_args(step).copy()
            
            resolved_args = {}
            for k, v in args.items():
                if isinstance(v, str):
                    matches = re.findall(r'\$\$result_(\d+)\$\$', v)
                    if matches:
                        for idx_str in matches:
                            idx = int(idx_str)
                            if idx < len(results):
                                res = results[idx]
                                res_str = json.dumps(res) if isinstance(res, (dict, list)) else str(res)
                                v = v.replace(f"$$result_{idx_str}$$", res_str)
                    resolved_args[k] = v
                else:
                    resolved_args[k] = v
            
            yield {
                "type": "log",
                "data": f"Step {i+1}: Executing tool '{tool}' with arguments: {resolved_args}..."
            }
            
            steps_status = []
            for j, s in enumerate(agent_plan.plan):
                status = "pending"
                if j < i:
                    status = "failed" if j in failed_steps else "success"
                elif j == i:
                    status = "running"
                steps_status.append({"tool": s.tool, "args": get_step_args(s), "status": status})
            yield {
                "type": "plan_trace",
                "data": {
                    "reasoning": agent_plan.reasoning,
                    "steps": steps_status
                }
            }
            
            try:
                tool_output = None
                if tool == "fetch_youtube_transcript":
                    url = resolved_args.get("url", "")
                    tool_output = fetch_youtube_transcript(url)
                    
                elif tool == "summarize":
                    text = resolved_args.get("text", "")
                    if text.startswith("{") or text.startswith("["):
                        try:
                            parsed_val = json.loads(text)
                            if isinstance(parsed_val, dict) and "transcript" in parsed_val:
                                text = parsed_val["transcript"]
                        except:
                            pass
                    tool_output = summarize_text(self.client, text)
                    
                elif tool == "analyze_sentiment":
                    text = resolved_args.get("text", "")
                    if text.startswith("{") or text.startswith("["):
                        try:
                            parsed_val = json.loads(text)
                            if isinstance(parsed_val, dict) and "transcript" in parsed_val:
                                text = parsed_val["transcript"]
                        except:
                            pass
                    tool_output = analyze_sentiment(self.client, text)
                    
                elif tool == "explain_code":
                    code = resolved_args.get("code", "")
                    if code.startswith("{") or code.startswith("["):
                        try:
                            parsed_val = json.loads(code)
                            if isinstance(parsed_val, dict) and "transcript" in parsed_val:
                                code = parsed_val["transcript"]
                        except:
                            pass
                    tool_output = explain_code(self.client, code)
                    
                elif tool == "cross_input_reasoning":
                    q = resolved_args.get("query", "")
                    ctx = resolved_args.get("context", "")
                    tool_output = cross_input_reasoning(self.client, q, ctx, history)
                    
                elif tool == "conversational_reply":
                    q = resolved_args.get("query", "")
                    ctx = resolved_args.get("context", "")
                    history_str = ""
                    if history:
                        for turn in history:
                            role = "User" if turn["role"] == "user" else "Assistant"
                            history_str += f"{role}: {turn['content']}\n"
                    prompt = (
                        "Answer this general query in a friendly and helpful way. Use the context if relevant. "
                        "Take the conversation history into account.\n\n"
                        f"Context:\n{ctx}\n\n"
                        f"Conversation History:\n{history_str}\n\n"
                        f"Query:\n{q}"
                    )
                    resp = generate_content_with_retry(
                        client=self.client,
                        contents=[prompt]
                    )
                    tool_output = resp.text
                    
                else:
                    raise ValueError(f"Unknown tool: {tool}")
                
                results.append(tool_output)
                
                yield {
                    "type": "log",
                    "data": f"Step {i+1}: Tool '{tool}' completed successfully."
                }
                
            except Exception as tool_err:
                print(f"Error executing tool {tool}: {tool_err}")
                err_msg = f"Error in tool '{tool}': {str(tool_err)}"
                results.append(err_msg)
                failed_steps.add(i)
                yield {
                    "type": "log",
                    "data": f"Step {i+1}: Tool '{tool}' failed. Details: {str(tool_err)}"
                }
                steps_status = []
                for j, s in enumerate(agent_plan.plan):
                    status = "pending"
                    if j < i:
                        status = "failed" if j in failed_steps else "success"
                    elif j == i:
                        status = "failed"
                    steps_status.append({"tool": s.tool, "args": get_step_args(s), "status": status})
                yield {
                    "type": "plan_trace",
                    "data": {
                        "reasoning": agent_plan.reasoning,
                        "steps": steps_status
                    }
                }
                continue
                
        steps_status = [{"tool": s.tool, "args": get_step_args(s), "status": "failed" if j in failed_steps else "success"} for j, s in enumerate(agent_plan.plan)]
        yield {
            "type": "plan_trace",
            "data": {
                "reasoning": agent_plan.reasoning,
                "steps": steps_status
            }
        }
        
        yield {
            "type": "log",
            "data": "Synthesizing final response..."
        }
        
        final_result = results[-1] if results else "No tools were executed."
        
        if isinstance(final_result, dict):
            if "one_line" in final_result and "bullets" in final_result:
                formatted_text = (
                    f"### Summary\n\n"
                    f"**One-Line Summary:**\n{final_result['one_line']}\n\n"
                    f"**Key Bullet Points:**\n" + "\n".join([f"- {b}" for b in final_result['bullets']]) + "\n\n"
                    f"**Five-Sentence Summary:**\n{final_result['five_sentences']}"
                )
            elif "label" in final_result and "confidence" in final_result:
                formatted_text = (
                    f"### Sentiment Analysis\n\n"
                    f"**Label:** {final_result['label']}\n"
                    f"**Confidence:** {final_result['confidence']*100:.1f}%\n"
                    f"**Justification:** {final_result['justification']}"
                )
            elif "explanation" in final_result and "bugs" in final_result:
                formatted_text = (
                    f"### Code Analysis\n\n"
                    f"**Explanation:**\n{final_result['explanation']}\n\n"
                    f"**Bugs & Issues:**\n{final_result['bugs']}\n\n"
                    f"**Time Complexity:** `{final_result['time_complexity']}`\n"
                    f"**Space Complexity:** `{final_result['space_complexity']}`"
                )
            else:
                formatted_text = json.dumps(final_result, indent=2)
        else:
            formatted_text = str(final_result)
            
        audio_durations = [data["duration"] for data in extracted_contents.values() if data.get("type") == "audio"]
        if audio_durations:
            avg_duration = sum(audio_durations)
            formatted_text += f"\n\n*(Audio Duration: {avg_duration:.1f} seconds)*"
            
        yield {
            "type": "response",
            "data": formatted_text
        }
