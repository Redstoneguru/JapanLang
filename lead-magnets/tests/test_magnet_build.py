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


def test_build_prints_the_pdf_and_the_cover(monkeypatch, tmp_path):
    from magnets import printer
    calls = []
    monkeypatch.setattr(build, "OUT", tmp_path / "pdf")
    monkeypatch.setattr(build, "COVERS", tmp_path / "covers")
    monkeypatch.setattr(printer, "print_pdf", lambda html, path, folder: calls.append(path) or 10)
    monkeypatch.setattr(printer, "print_cover", lambda html, path: calls.append(path))
    build.build(build.GUIDES[0], None)
    slug = build.GUIDES[0].slug
    assert calls == [tmp_path / "pdf" / f"{slug}.pdf", tmp_path / "covers" / f"{slug}.jpg"]


def test_covers_go_to_the_sites_static_folder():
    assert build.COVERS.parts[-3:] == ("static", "img", "guides")
