from evaluation.fingerprint import hash_sources, quality_fingerprint


def test_fingerprint_is_stable() -> None:
    assert quality_fingerprint() == quality_fingerprint()


def test_only_changes_in_meaning_count(tmp_path) -> None:
    source = tmp_path / "prompts.py"
    source.write_text('PROMPT = "Be careful"\n')
    original = hash_sources([source])
    source.write_text('# A note\nPROMPT   =   "Be careful"\n')
    assert hash_sources([source]) == original
    source.write_text('PROMPT = "Be quick"\n')
    assert hash_sources([source]) != original


def test_json_formatting_does_not_count(tmp_path) -> None:
    data = tmp_path / "seeds.json"
    data.write_text('{"a": 1}')
    original = hash_sources([data])
    data.write_text('{\n  "a": 1\n}')
    assert hash_sources([data]) == original
    data.write_text('{"a": 2}')
    assert hash_sources([data]) != original
