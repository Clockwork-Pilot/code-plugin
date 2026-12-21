from pathlib import Path


SKILL = Path(__file__).parents[1] / "plugin" / "skills" / "create_work" / "SKILL.md"


def test_create_work_guidance_uses_one_bounded_discovery_pass_and_consistent_doc():
    text = " ".join(SKILL.read_text().split())

    assert text.count("## Before capture: one bounded discovery pass") == 1
    assert "pass that same `--doc <path>` to every discovery command" in text
    assert "Do not discover in one graph and create or update in another." in text
    assert "cwpilot work search [--doc <path>]" in text
    assert "cwpilot design search [--doc <path>]" in text
    assert "cwpilot mindmap search [--doc <path>]" in text
    assert "instead of creating a duplicate" in text
