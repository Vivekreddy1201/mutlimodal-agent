from backend.utils import extract_youtube_id

def test_extract_youtube_id():
    # Standard URLs
    assert extract_youtube_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_id("https://youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    
    # Short link
    assert extract_youtube_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    
    # Embed and shorts
    assert extract_youtube_id("https://www.youtube.com/embed/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_id("https://youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    
    # Text-embedded YouTube link
    assert extract_youtube_id("Check this video: https://youtu.be/dQw4w9WgXcQ inside a sentence.") == "dQw4w9WgXcQ"
    
    # Invalid URLs
    assert extract_youtube_id("https://example.com") is None
    assert extract_youtube_id("") is None
