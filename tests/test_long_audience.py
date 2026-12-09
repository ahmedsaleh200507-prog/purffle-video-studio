from long_audience import validate_outline,validate_chapter,allocate_picture_seconds

def test_adaptive_visual_normalization():
    rows=[dict(title=f"Distinct chapter {i}",visual_subject="Deep–sea fish",visual_search_query="deep–sea fish, swimming") for i in range(8)]
    out=validate_outline({"sections":rows})
    assert out[0]["visual_subject"]=="deep-sea fish"
    assert out[0]["visual_search_query"]=="deep-sea fish swimming"

def test_adaptive_length_accepts_natural_longer_chapter():
    text=" ".join(["Ocean animals reveal surprising patterns in their environment."]*18)
    assert validate_chapter({"chapters":[{"title":"Test","narration":text}]})==text

def test_picture_coverage_never_freezes_or_repeats_to_fill():
    caps=[3.,9.,12.,8.]
    out=allocate_picture_seconds(caps,29.)
    assert abs(sum(out)-29.)<1e-8
    assert all(0<x<=c for x,c in zip(out,caps))
    assert allocate_picture_seconds(caps,33.) is None
