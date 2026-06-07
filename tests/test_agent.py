import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.agent import AgentCore

client = TestClient(app)

def test_estimate_cost_empty():
    agent = AgentCore(api_key="test_key")
    cost_data = agent.estimate_cost(files_meta=[], query="Hello")
    assert "total_estimated_cost" in cost_data
    assert cost_data["total_estimated_cost"] > 0
    assert len(cost_data["breakdown"]) == 1
    assert cost_data["breakdown"][0]["item"] == "Gemini Planner & Intent Analyzer"

def test_estimate_cost_with_files_and_plan():
    agent = AgentCore(api_key="test_key")
    files_meta = [
        {"name": "test.jpg", "mime": "image/jpeg", "size": 100},
        {"name": "test.mp3", "mime": "audio/mp3", "size": 32000, "duration": 10.0}
    ]
    plan = [
        {"tool": "summarize", "args": {"text": "hello"}}
    ]
    cost_data = agent.estimate_cost(files_meta=files_meta, query="Hello", plan=plan)
    assert cost_data["total_estimated_cost"] > 0
    # Should have breakdown for image OCR, audio transcribe, planning, and summarize tool
    breakdown_items = [item["item"] for item in cost_data["breakdown"]]
    assert any("OCR for image" in item for item in breakdown_items)
    assert any("Transcription for audio" in item for item in breakdown_items)
    assert any("Gemini Planner" in item for item in breakdown_items)
    assert any("Tool execution" in item for item in breakdown_items)

def test_preprocess_files_empty():
    agent = AgentCore(api_key="test_key")
    extracted, logs = agent.preprocess_files([])
    assert extracted == {}
    assert logs == ""

def test_chat_endpoint_no_uploads_no_preprocessing_logs():
    # When sending a chat request without files, we shouldn't get "Pre-processing uploaded files..." in logs
    # We pass a fake API key in the header to allow validation to pass.
    # Note: we use a generator since it is a streaming response (SSE).
    with client.stream("POST", "/api/chat", data={"query": "Hello"}, headers={"X-Gemini-API-Key": "AIzaSyFakeKey"}) as response:
        assert response.status_code == 200
        # Read the stream lines
        events = []
        for line in response.iter_lines():
            if line.startswith("event:"):
                events.append(line)
            elif line.startswith("data:"):
                events.append(line)
        
        # Verify that we do not have "Pre-processing uploaded files..." in the logs
        events_str = "".join(events)
        assert "Pre-processing uploaded files" not in events_str

def test_agent_plan_with_history():
    agent = AgentCore(api_key="test_key")
    import backend.agent
    original_generate = backend.agent.generate_content_with_retry
    
    called_contents = None
    
    def mock_generate(client, contents, **kwargs):
        nonlocal called_contents
        called_contents = contents
        from unittest.mock import MagicMock
        mock_resp = MagicMock()
        mock_resp.text = '{"is_ambiguous": false, "follow_up_question": null, "plan": [], "reasoning": "mocked plan"}'
        return mock_resp

    backend.agent.generate_content_with_retry = mock_generate
    try:
        history = [{"role": "user", "content": "How are you?"}, {"role": "assistant", "content": "I am fine"}]
        agent.plan_agent_execution(query="What was my last question?", extracted_contents={}, history=history)
        
        user_prompt = called_contents[1]
        assert "Conversation History:" in user_prompt
        assert "User: How are you?" in user_prompt
        assert "Assistant: I am fine" in user_prompt
    finally:
        backend.agent.generate_content_with_retry = original_generate

def test_agent_execution_with_history():
    agent = AgentCore(api_key="test_key")
    import backend.agent
    original_generate = backend.agent.generate_content_with_retry
    
    called_contents = None
    
    def mock_generate(client, contents, **kwargs):
        nonlocal called_contents
        called_contents = contents
        from unittest.mock import MagicMock
        mock_resp = MagicMock()
        mock_resp.text = "Hello back"
        return mock_resp

    backend.agent.generate_content_with_retry = mock_generate
    try:
        from backend.agent import AgentPlan, PlanStep
        plan = AgentPlan(
            is_ambiguous=False,
            follow_up_question=None,
            plan=[PlanStep(tool="conversational_reply", args_json='{"query": "last question", "context": ""}')],
            reasoning="test"
        )
        
        history = [{"role": "user", "content": "hello"}]
        events = list(agent.execute_agent_plan(plan, {}, history=history))
        
        assert any(e["type"] == "response" and e["data"] == "Hello back" for e in events)
        assert "Conversation History:" in called_contents[0]
        assert "User: hello" in called_contents[0]
    finally:
        backend.agent.generate_content_with_retry = original_generate
