from mentor.util import strip_markdown_fences


def test_strip_markdown_fences_json():
    raw = "```json\n{\"a\": 1}\n```"
    assert strip_markdown_fences(raw) == "{\"a\": 1}"


def test_strip_markdown_fences_bare():
    raw = "```\n[1, 2, 3]\n```"
    assert strip_markdown_fences(raw) == "[1, 2, 3]"


def test_strip_markdown_fences_passthrough():
    assert strip_markdown_fences("{\"a\": 1}") == "{\"a\": 1}"


def test_strip_markdown_fences_strips_whitespace():
    assert strip_markdown_fences("  {\"a\": 1}  \n") == "{\"a\": 1}"
