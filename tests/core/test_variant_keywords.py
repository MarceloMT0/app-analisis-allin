import pytest
from allin_core.variant_keywords import compile_pattern, keyword_suggestions, normalize_patterns


@pytest.mark.parametrize(
    ("pattern", "text", "expected"),
    [
        ("*10*w*40*", "ACEITE 10W-40 MOTOR", True),
        ("*10*w*40*", "aceite 10 w 40", True),
        ("*10*w*40*", "Aceite 10W40", True),
        ("*10*w*40*", "ACEITE 15W40", False),
        ("*10*w*40*", "ACEITE 10W-30-50", False),
        ("aceite", "SUPER ACEITE MOTOR", True),
        ("10?w40", "10-W40", True),
        ("10?w40", "10W40", False),
        ("~*", "literal *", True),
        ("~*", "ACEITE 10W40", False),
        ("~?", "literal ?", True),
        ("~~", "literal ~", True),
        ("~m", "motor", False),
        ("[ab]", "literal [ab]", True),
        ("[ab]", "a", False),
        ("a.b", "axb", False),
        ("a.b", "a.b", True),
    ],
)
def test_excel_search_patterns(pattern, text, expected):
    assert bool(compile_pattern(pattern).fullmatch(text.casefold())) == expected


def test_suggestions_explain_overlaps_without_duplication_or_classifying_inputs():
    item = {"code": "NEW.N", "descriptions": [{"description": "ACEITE 10W-40", "source": "ERP"}]}
    result = keyword_suggestions([item], {"one": ["*10*w*40*", "aceite"], "two": ["10W-40"]})
    assert len(result["one"]) == len(result["two"]) == 1
    assert len(result["one"][0]["matches"]) == 2
    assert result["one"][0]["also_variants"] == ["two"]
    assert item == {
        "code": "NEW.N",
        "descriptions": [{"description": "ACEITE 10W-40", "source": "ERP"}],
    }
    assert normalize_patterns([" *10*w*40* ", "*10*W*40*"]) == ["*10*w*40*"]
    with pytest.raises(ValueError):
        normalize_patterns([""])
