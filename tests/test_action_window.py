import unittest
from unittest.mock import patch
from action_window import select_window

class ActionWindowTests(unittest.TestCase):
    def test_later_window_uses_real_offset(self):
        def inspect(path,need,focus,contract,**kwargs):
            return {"verified":kwargs["frames"][0]>=3,"best_action_margin":.05}
        with patch("visual_director._frame_at", side_effect=lambda path,t,focus:t):
            result=select_window("clip",20.,5.,{"event_required":True},scorer=None,
                deadline=10**12,inspector=inspect)
        self.assertEqual(result["offset"],3.)
        self.assertEqual(result["state"],"later_interval_proposed")
    def test_no_event_keeps_start(self):
        self.assertEqual(select_window("clip",20.,5.,{},scorer=None,deadline=0)["offset"],0)
    def test_failed_event_keeps_start(self):
        with patch("visual_director._frame_at",return_value=None):
            result=select_window("clip",20.,5.,{"event_required":True},scorer=None,
                deadline=10**12,inspector=lambda *a,**k:{"verified":False})
        self.assertEqual(result["offset"],0)
        self.assertEqual(len(result["attempts"]),3)


def test_theme_window_skips_weak_intro_without_a_new_model():
    from action_window import select_theme_window
    result=select_theme_window("clip",30.,8.,deadline=10**12,
        reader=lambda path,seconds:list(seconds),
        inspector=lambda frames:{"verified":frames[0]>3})
    assert result["offset"]==3.
    assert result["state"]=="later_interval_proposed"
    assert len(result["attempts"])==2


def test_theme_window_keeps_first_good_interval():
    from action_window import select_theme_window
    result=select_theme_window("clip",30.,8.,deadline=10**12,
        reader=lambda path,seconds:list(seconds),
        inspector=lambda frames:{"verified":True})
    assert result["offset"]==0.
    assert len(result["attempts"])==1
