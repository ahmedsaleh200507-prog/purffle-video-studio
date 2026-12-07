from long_topic_guard import metadata_allowed,scoped_themes,visual_guard
import pytest
from PIL import Image

def test_vehicle_conflict():
    assert metadata_allowed("cars","engine","automotive car engine under hood")
    for x in ("engine locomotive train", "car engine aircraft turbine", "car motor NASA rocket","car fire truck","boat engine"):
        assert not metadata_allowed("cars","engine",x)

def test_orbit_conflict():
    assert metadata_allowed("space","astronaut","astronaut ISS crew exercising")
    assert metadata_allowed("space","earth","Earth from ISS orbit")
    for x in ("Earth waterfall", "world map Earth orbit", "Earth NASA rocket launch"):
        assert not metadata_allowed("space","earth",x)
    assert not metadata_allowed("space","astronaut","astronaut green screen")
    assert all(s!="rocket" for s,q in scoped_themes({"narration":"Launch and return to Earth from orbit"},"space"))

def test_green_screen():
    frames=[Image.new("RGB",(64,36),(0,255,0))]*3
    with pytest.raises(ValueError,match="green-screen"):
        visual_guard(frames,"lion","lion",None)
