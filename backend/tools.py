from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from youtube_transcript_api import YouTubeTranscriptApi
from backend.utils import extract_youtube_id
import json
import time
from google.genai.errors import APIError

class OCRResult(BaseModel):
    transcript: str = Field(description="The extracted text from the image or document.")
    confidence: float = Field(description="Confidence score of the extraction between 0.0 and 1.0.")

class AudioResult(BaseModel):
    transcript: str = Field(description="The full transcription of the audio.")
    duration: float = Field(description="The estimated duration of the audio in seconds.")

class SentimentResult(BaseModel):
    label: str = Field(description="The sentiment label: Positive, Negative, or Neutral.")
    confidence: float = Field(description="Confidence score of the sentiment analysis between 0.0 and 1.0.")
    justification: str = Field(description="A one-line justification for the sentiment label.")

class SummaryResult(BaseModel):
    one_line: str = Field(description="A concise one-line summary of the content.")
    bullets: list[str] = Field(description="Exactly three key bullet points summarizing details.")
    five_sentences: str = Field(description="A comprehensive five-sentence summary.")

class CodeExplanationResult(BaseModel):
    explanation: str = Field(description="Clear explanation of what the code does.")
    bugs: str = Field(description="Detection of any bugs, edge case issues, or security vulnerabilities.")
    time_complexity: str = Field(description="The time complexity of the code (e.g., O(N log N)).")
    space_complexity: str = Field(description="The space complexity of the code (e.g., O(1)).")

def get_model_name():
    return "gemini-2.5-flash"

def generate_content_with_retry(client: genai.Client, contents: list | str, response_schema=None, response_mime_type=None, temperature=None):
    models_to_try = [get_model_name(), "gemini-2.0-flash"]
    last_err = None
    
    for model in models_to_try:
        for attempt in range(2):
            try:
                config_args = {}
                if response_schema is not None:
                    config_args["response_schema"] = response_schema
                if response_mime_type is not None:
                    config_args["response_mime_type"] = response_mime_type
                if temperature is not None:
                    config_args["temperature"] = temperature
                
                cfg = types.GenerateContentConfig(**config_args) if config_args else None
                
                response = client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=cfg
                )
                return response
            except APIError as e:
                last_err = e
                if e.code in (503, 429) or (e.message and "demand" in e.message.lower()):
                    time.sleep(1.0)
                    continue
                else:
                    break
            except Exception as e:
                last_err = e
                time.sleep(1.0)
                continue
                
    raise last_err or Exception("Failed to generate content from Gemini API.")

def ocr_image(client: genai.Client, file_bytes: bytes, mime_type: str) -> dict:
    try:
        response = generate_content_with_retry(
            client=client,
            contents=[
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                "Perform OCR on this image. Extract all text accurately. If there is no text, return an empty string. Output JSON matching the schema."
            ],
            response_mime_type="application/json",
            response_schema=OCRResult,
            temperature=0.0
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Error in ocr_image: {e}")
        return {"transcript": f"OCR failed: {str(e)}", "confidence": 0.0}

def ocr_pdf(client: genai.Client, file_bytes: bytes) -> dict:
    try:
        response = generate_content_with_retry(
            client=client,
            contents=[
                types.Part.from_bytes(data=file_bytes, mime_type="application/pdf"),
                "Extract all text from this PDF file. If it contains multiple pages, transcribe all of them. Output JSON matching the schema."
            ],
            response_mime_type="application/json",
            response_schema=OCRResult,
            temperature=0.0
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Error in ocr_pdf: {e}")
        return {"transcript": f"PDF OCR failed: {str(e)}", "confidence": 0.0}

def transcribe_audio(client: genai.Client, file_bytes: bytes, mime_type: str) -> dict:
    try:
        response = generate_content_with_retry(
            client=client,
            contents=[
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                "Transcribe this audio file completely and accurately. Also estimate the duration of the audio in seconds. Output JSON matching the schema."
            ],
            response_mime_type="application/json",
            response_schema=AudioResult,
            temperature=0.0
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Error in transcribe_audio: {e}")
        return {"transcript": f"Audio transcription failed: {str(e)}", "duration": 0.0}

def fetch_youtube_transcript(url: str) -> str:
    video_id = extract_youtube_id(url)
    if not video_id:
        return "Error: Could not extract a valid YouTube video ID from the URL."
        
    try:
        api = YouTubeTranscriptApi()
        transcript_list = api.fetch(video_id).to_raw_data()
        full_transcript = " ".join([entry['text'] for entry in transcript_list])
        return full_transcript
    except Exception as e:
        return f"Error: Could not retrieve YouTube transcript. This video might not have subtitles, could be private, or the API blocked the request. Details: {str(e)}"

def summarize_text(client: genai.Client, text: str) -> dict:
    try:
        response = generate_content_with_retry(
            client=client,
            contents=[
                f"Summarize the following text. You must provide a 1-line summary, exactly three bullets, and a 5-sentence summary. Output JSON matching the schema.\n\nText:\n{text}"
            ],
            response_mime_type="application/json",
            response_schema=SummaryResult,
            temperature=0.2
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Error in summarize_text: {e}")
        return {
            "one_line": "Error during summarization.",
            "bullets": ["Could not summarize", "Check logs for errors", f"Error details: {str(e)}"],
            "five_sentences": f"Summarization failed. Outputting raw details. Error: {str(e)}"
        }

def analyze_sentiment(client: genai.Client, text: str) -> dict:
    try:
        response = generate_content_with_retry(
            client=client,
            contents=[
                f"Analyze the sentiment of the following text. Determine the sentiment label (Positive, Negative, or Neutral), your confidence score (0.0 to 1.0), and a one-line justification. Output JSON matching the schema.\n\nText:\n{text}"
            ],
            response_mime_type="application/json",
            response_schema=SentimentResult,
            temperature=0.0
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Error in analyze_sentiment: {e}")
        return {
            "label": "Neutral",
            "confidence": 0.0,
            "justification": f"Sentiment analysis failed due to error: {str(e)}"
        }

def explain_code(client: genai.Client, code: str) -> dict:
    try:
        response = generate_content_with_retry(
            client=client,
            contents=[
                f"Analyze the following code. Explain what it does, detect any potential bugs, edge cases, or security issues, and specify its time and space complexity. Output JSON matching the schema.\n\nCode:\n{code}"
            ],
            response_mime_type="application/json",
            response_schema=CodeExplanationResult,
            temperature=0.1
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Error in explain_code: {e}")
        return {
            "explanation": f"Code analysis failed due to error: {str(e)}",
            "bugs": "Failed to analyze code.",
            "time_complexity": "Unknown",
            "space_complexity": "Unknown"
        }

def cross_input_reasoning(client: genai.Client, query: str, context: str, history: list = None) -> str:
    try:
        history_str = ""
        if history:
            for turn in history:
                role = "User" if turn["role"] == "user" else "Assistant"
                history_str += f"{role}: {turn['content']}\n"
        
        contents = [
            f"You are a reasoning assistant. Answer the user's query by analyzing the provided combined context from multiple files. Take the conversation history into account. Ensure your response is detailed, accurate, and text-only.\n\nContext:\n{context}\n\nConversation History:\n{history_str}\n\nQuery:\n{query}"
        ]
        response = generate_content_with_retry(
            client=client,
            contents=contents
        )
        return response.text
    except Exception as e:
        return f"Reasoning failed due to error: {str(e)}"
