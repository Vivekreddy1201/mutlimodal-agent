from backend.tools import fetch_youtube_transcript

def test_fetch_youtube_transcript_invalid_url():
    # Pass invalid URL, check that it returns error string
    result = fetch_youtube_transcript("https://example.com")
    assert "Error: Could not extract a valid YouTube video ID" in result

def test_fetch_youtube_transcript_missing_video():
    # Pass valid-looking but nonexistent video ID, check it handles error gracefully
    result = fetch_youtube_transcript("https://youtu.be/00000000000")
    assert "Error: Could not retrieve YouTube transcript" in result
