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
        ("aceite~", "consulta ACEITE~", True),
        ("aceite~", "consulta ACEITE", False),
        ("~*aceite", "consulta *Aceite", True),
        ("aceite~?", "consulta Aceite?", True),
        ("~m", "consulta ~motor", True),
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
    assert result == {
        "one": [
            {
                "code": "NEW.N",
                "description": "ACEITE 10W-40",
                "matches": [
                    {"pattern": "*10*w*40*", "description": "ACEITE 10W-40", "source": "ERP"},
                    {"pattern": "aceite", "description": "ACEITE 10W-40", "source": "ERP"},
                ],
                "also_variants": ["two"],
            }
        ],
        "two": [
            {
                "code": "NEW.N",
                "description": "ACEITE 10W-40",
                "matches": [{"pattern": "10W-40", "description": "ACEITE 10W-40", "source": "ERP"}],
                "also_variants": ["one"],
            }
        ],
    }
    assert item == {
        "code": "NEW.N",
        "descriptions": [{"description": "ACEITE 10W-40", "source": "ERP"}],
    }
    assert normalize_patterns([" *10*w*40* ", "*10*W*40*"]) == ["*10*w*40*"]
    with pytest.raises(ValueError):
        normalize_patterns([""])


def test_pattern_limits_include_exactly_twenty_patterns_and_two_hundred_characters():
    patterns = [str(i) for i in range(20)]
    assert normalize_patterns(patterns) == patterns
    assert normalize_patterns(["x" * 200]) == ["x" * 200]
    with pytest.raises(ValueError, match="hasta 20 palabras"):
        normalize_patterns([*patterns, "extra"])
    with pytest.raises(ValueError, match="entre 1 y 200 caracteres"):
        normalize_patterns(["x" * 201])
