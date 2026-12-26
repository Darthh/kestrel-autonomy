"""Atlas preparation for a source build and the installed simulator."""

import pytest

from kestrel_tools import atlas, cli, runner


@pytest.mark.parametrize("site", ["", ".", "..", "../other", "a/b", "a\\b", "/absolute", "C:/other"])
def test_rejects_paths_before_decoding(site):
    with pytest.raises(ValueError, match="site"):
        atlas.decode(site)


def test_can_prepare_a_read_only_atlas_for_packaging(tmp_path, monkeypatch):
    from PIL import Image

    source = tmp_path / "input" / "example"
    source.mkdir(parents=True)
    Image.new("RGB", (2, 2), (30, 30, 30)).save(source / "aerial.webp", lossless=True)
    Image.new("RGBA", (1, 1), (0, 0, 0, 63)).save(source / "water.png")
    monkeypatch.setattr(atlas, "ATLAS", source.parent)
    output = tmp_path / "wheel"
    folder = atlas.decode("example", output=output)
    assert folder == output / "example"
    assert not list(source.glob("*.gray"))
    assert (folder / "aerial.gray").read_bytes() == bytes([30] * 4)
    assert (folder / "water.gray").read_bytes() == bytes([255] * 4)


def test_sim_cli_prepares_selected_atlas_before_launch(monkeypatch):
    calls = []
    monkeypatch.setattr(atlas, "decode", lambda site: calls.append(site))
    monkeypatch.setattr(runner, "find_sim", lambda binary: binary)
    monkeypatch.setattr(cli.subprocess, "call", lambda cmd: calls.append(cmd[0]) or 0)
    assert cli.main(["sim", "map_nav_mission_bay"]) == 0
    assert cli.main(["sim", "nominal", "--set", "map_source=atlas:example"]) == 0
    assert calls == ["mission-bay", "kestrel_sim", "example", "kestrel_sim"]
