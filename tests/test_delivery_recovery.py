from delivery_recovery import frame_plan
import pytest

def test_reuse_covers_duration():
    plan=frame_plan([3.5,4.0],900)
    assert sum(x[1] for x in plan)==900
    assert [x[2] for x in plan[:2]]==[False,False]
    assert all(x[2] for x in plan[2:])
    assert all(n<=int([3.5,4.0][i]*30) for i,n,r in plan)
    assert frame_plan([9],150)==[(0,150,False)]

def test_empty_pool_rejected():
    with pytest.raises(ValueError):
        frame_plan([],100)

def test_use_full_verified_take_before_repeating():
    assert frame_plan([14],360)==[(0,360,False)]
    assert frame_plan([14,3],600)==[(0,420,False),(1,90,False),(0,90,True)]

def test_recovery_has_no_still_image_path():
    import inspect
    import delivery_recovery
    source=inspect.getsource(delivery_recovery.render)
    assert 'real_video_required' in source
    assert 'find_photo' not in source
    assert 'photo_poster' not in source
    assert '"-loop"' not in source
    assert not hasattr(delivery_recovery,"find_photo")


def test_recovery_uses_normal_caption_renderer():
    import inspect, delivery_recovery
    source=inspect.getsource(delivery_recovery.render)
    assert "recovery_captions(speech.words,total,settings.language,work)" in source
    assert "overlay=x=0:y={caption_y}" in source
    assert "force_style" not in source
    assert '"-map","[v]","-map","1:a:0"' in source


def test_distinct_recovery_balances_without_replaying():
    plan=frame_plan([9,9,9,9],480,allow_reuse=False)
    assert plan==[(0,120,False),(1,120,False),(2,120,False),(3,120,False)]
    assert sum(n for _,n,_ in frame_plan([2,4,9],361,allow_reuse=False))==361
    with pytest.raises(RuntimeError,match="reuse disabled"):
        frame_plan([3,4],300,allow_reuse=False)
