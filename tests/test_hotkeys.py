from lowgear.hotkeys import DoubleEscapeDetector


def test_double_press_within_window_triggers_once():
    detector = DoubleEscapeDetector(window=0.8)
    assert detector.press(10.0) is False
    assert detector.press(10.3) is True
    assert detector.press(10.5) is False
    assert detector.press(10.9) is True


def test_slow_presses_and_reset_do_not_trigger():
    detector = DoubleEscapeDetector(window=0.8)
    assert detector.press(1.0) is False
    assert detector.press(2.0) is False
    assert detector.press(2.5) is True
    detector.press(5.0)
    detector.reset()
    assert detector.press(5.1) is False
    assert detector.press(5.2) is True


def test_out_of_order_timestamp_is_treated_as_a_fresh_press():
    detector = DoubleEscapeDetector(window=0.8)
    assert detector.press(3.0) is False
    assert detector.press(2.0) is False
    assert detector.press(2.4) is True
