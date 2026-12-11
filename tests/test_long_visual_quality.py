from PIL import Image,ImageDraw
from long_visual_quality import (metadata_rejection,border_bands,ocr_tokens,text_contaminated,
    semantic_result,signature,near_duplicate,order_group,composition_distance)

def test_broadcast_metadata_rejects_not_natural_footage():
    assert metadata_rejection("Volcano scientist interview")
    assert metadata_rejection("Live press conference")
    assert not metadata_rejection("Volcano lava at night, USGS")

def test_actual_frame_paired_black_borders():
    clean=Image.new("RGB",(960,540),(120,80,40))
    letterbox=clean.copy()
    d=ImageDraw.Draw(letterbox)
    d.rectangle((0,0,959,32),fill="black")
    d.rectangle((0,507,959,539),fill="black")
    assert border_bands(letterbox)
    assert not border_bands(clean)
    assert not border_bands(Image.new("RGB",(960,540),"black"))

def test_visible_text_evidence():
    tsv="level\tconf\ttext\n5\t92\tUSGS\n5\t12\tfake\n5\t89\t42\n"
    assert ocr_tokens(tsv)==["usgs"]
    assert text_contaminated([["usgs"],[],["usgs"]])
    assert text_contaminated([["this","is","news"],[]])
    assert not text_contaminated([["random"],[],[]])

def test_presenter_negative_requires_repeat():
    good=[.30,.28,.10,.11,.08,.08,.25,.24,.14]
    bad=[.20,.19,.32,.28,.11,.15,.25,.24,.14]
    assert not semantic_result([bad,good,good])["contaminated"]
    assert semantic_result([bad,bad,good])["contaminated"]

def test_visual_similarity_and_opening_order():
    red=signature([Image.new("RGB",(100,100),"red")]*3)
    blue=signature([Image.new("RGB",(100,100),"blue")]*3)
    assert near_duplicate(red,[red])
    assert not near_duplicate(red,[blue])
    assert composition_distance(red,blue)>.035
    a=("a",9,{"clean_broll":{"signature":red,"opening_score":.1}})
    b=("b",9,{"clean_broll":{"signature":blue,"opening_score":.5}})
    assert order_group([a,b],opening=True)[0]==b
