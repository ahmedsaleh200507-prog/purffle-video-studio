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
