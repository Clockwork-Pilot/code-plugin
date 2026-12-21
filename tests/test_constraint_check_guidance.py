from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "plugin" / "skills"
ACTION = "cwpilot play action <run_id> verify constraint_check"


def test_worknode_constraint_guidance_uses_verify_action():
    paths = [
        SKILLS / "features_and_constraints" / "SKILL.md",
        SKILLS / "check" / "SKILL.md",
        SKILLS / "create_work" / "SKILL.md",
        SKILLS / "cwpilot" / "SKILL.md",
        SKILLS / "implement_work_verify" / "SKILL.md",
    ]

    for path in paths:
        content = path.read_text(encoding="utf-8")
        assert "cwpilot work check" not in content, path
        assert "work-check" not in content, path

    assert ACTION in (SKILLS / "features_and_constraints" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert ACTION in (SKILLS / "check" / "SKILL.md").read_text(encoding="utf-8")
    assert ACTION in (SKILLS / "cwpilot" / "SKILL.md").read_text(encoding="utf-8")
    generated_verify = (SKILLS / "implement_work_verify" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "When the WorkNode has configured constraint checks" in generated_verify
    assert "If no `constraint_check` action is configured" in " ".join(
        generated_verify.split()
    )
    assert "standalone" in (SKILLS / "check" / "SKILL.md").read_text(
        encoding="utf-8"
    )
