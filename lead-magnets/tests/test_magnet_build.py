"""The build CLI, with printing replaced so no browser is needed."""

from pathlib import Path

import build


def test_parse_defaults():
    args = build.parse([])
    assert args.slugs == [] and args.previews is None


def test_parse_slugs_and_previews():
    args = build.parse(["manga-sound-effects", "--previews", "/tmp/x"])
    assert args.slugs == ["manga-sound-effects"] and args.previews == Path("/tmp/x")


def test_main_builds_every_guide_by_default(monkeypatch, tmp_path):
    built = []
    monkeypatch.setattr(build, "OUT", tmp_path)
    monkeypatch.setattr(build, "build", lambda g, p: built.append(g.slug))
    build.main([])
    assert built == [g.slug for g in build.GUIDES]


def test_main_builds_only_named_guides(monkeypatch, tmp_path):
    built = []
    monkeypatch.setattr(build, "OUT", tmp_path)
    monkeypatch.setattr(build, "build", lambda g, p: built.append(g.slug))
    build.main(["top-100-manga-words"])
    assert built == ["top-100-manga-words"]
