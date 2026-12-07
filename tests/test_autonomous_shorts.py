from autonomous_shorts import validate_blocks,writer_schema
import pytest

def test_citations_must_be_retrieved():
    passages={"p1":("source1","A real source sentence"),"p2":("source2","Another sentence")}
    raw={"title":"Test","blocks":[{"narration":"One sentence.","passages":["p1"]},{"narration":"Another sentence.","passages":["p2"]}]}
    assert validate_blocks(raw,passages)==raw["blocks"]
    raw["blocks"][0]["passages"]=["invented"]
    with pytest.raises(ValueError):
        validate_blocks(raw,passages)

def test_schema_limits_actual_ids():
    assert writer_schema(["p1"])["properties"]["blocks"]["items"]["properties"]["passages"]["items"]["enum"]==["p1"]
