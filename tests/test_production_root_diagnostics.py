"""Root stage errors must outrank unrelated API cooldowns in historical logs."""
import pytest
from batch import classify_failure

@pytest.mark.parametrize("error,expected", [
    ("theme_montage_no_grounded_queries: no filmable topic query survived", "topic_palette_empty"),
    ("coverage_word_limit: 61 words exceeds 58", "narration_duration_mismatch"),
    ("coverage_actual_voice_too_long: 25.0s", "narration_duration_mismatch"),
    ("theme_montage_insufficient_verified_seconds", "insufficient_verified_clips"),
    ("coverage_insufficient: less than 12 verified picture seconds", "insufficient_verified_clips"),
])
def test_explicit_worker_error_beats_incidental_rate_limit(error, expected):
    assert classify_failure(error, "provider health: rate limit; http_429") == expected
