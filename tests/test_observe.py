from PIL import Image

from lowgear.backends.base import Geometry
from lowgear.observe import build_observation, prepare_image
from tests.fakes import FakeBackend


def test_prepare_image_resizes_and_encodes_jpeg():
    source = Image.new("RGB", (2560, 1600), (255, 255, 255))
    image, jpeg = prepare_image(source, max_width=1280)
    assert image.size == (1280, 800)
    assert jpeg.startswith(b"\xff\xd8")
    assert jpeg.endswith(b"\xff\xd9")


def test_prepare_image_draws_grid_on_pixels():
    source = Image.new("RGB", (400, 300), (255, 255, 255))
    image, _ = prepare_image(source, max_width=1280)
    assert image.size == (400, 300)
    on_grid = image.getpixel((100, 250))
    off_grid = image.getpixel((150, 250))
    assert sum(on_grid) < sum(off_grid)


def test_build_observation_limits_history_and_keeps_metadata():
    backend = FakeBackend()
    obs = build_observation(backend, "do it", 3, 9, ["a", "b", "c", "d", "e"], max_width=640)
    assert obs.image_size == (640, 400)
    assert obs.screen_size == (1280, 800)
    assert obs.cursor == (12, 34)
    assert obs.history == ("b", "c", "d", "e")
    assert obs.step == 3 and obs.max_steps == 9


def test_geometry_maps_observation_pixels_to_screen_pixels():
    geometry = Geometry(screen_size=(1920, 1080), image_size=(1280, 720))
    assert geometry.to_screen(0, 0) == (0, 0)
    assert geometry.to_screen(1280, 720) == (1919, 1079)
    assert geometry.to_screen(640, 360) == (960, 540)
    assert geometry.to_screen(-50, 9999) == (0, 1079)


def test_geometry_with_uniform_scale_preserves_positions():
    geometry = Geometry(screen_size=(1280, 800), image_size=(640, 400))
    assert geometry.to_screen(116, 106) == (232, 212)
    assert geometry.to_screen(537, 344) == (1074, 688)
