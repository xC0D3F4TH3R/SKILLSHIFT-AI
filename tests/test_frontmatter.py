import pytest

from skillshift.frontmatter import (
    FrontmatterError,
    dump_yaml,
    parse_yaml,
    split_frontmatter,
)


def test_no_frontmatter():
    assert split_frontmatter("# hi\n") == ({}, "# hi\n")


def test_unclosed_frontmatter_is_body():
    fm, body = split_frontmatter("---\nname: x\n")
    assert fm == {} and body.startswith("---")


def test_basic_and_crlf():
    fm, body = split_frontmatter("---\r\nname: x\r\ndescription: hello\r\n---\r\nbody\r\n")
    assert fm == {"name": "x", "description": "hello"}
    assert body.strip() == "body"


def test_folded_and_literal_blocks():
    fm = parse_yaml("a: >\n  one\n  two\n\n  three\nb: |\n  x\n   y\nc: >-\n  z\n")
    assert fm["a"] == "one two\nthree\n"
    assert fm["b"] == "x\n y\n"
    assert fm["c"] == "z"


def test_multiline_plain_scalar():
    assert parse_yaml("d: first\n  second\n  third\nnext: 1\n") == {
        "d": "first second third",
        "next": "1",
    }


def test_quotes_and_escapes():
    fm = parse_yaml('a: "say \\"hi\\""\nb: \'it\'\'s\'\nc: "x: y"\n')
    assert fm == {"a": 'say "hi"', "b": "it's", "c": "x: y"}


def test_lists_and_nested():
    fm = parse_yaml(
        'tools: [Read, "Bash(git:*)"]\nmeta:\n  author: me\n  tags:\n    - a\n    - b\n'
        "items:\n  - name: x\n    v: 1\n  - plain\n"
    )
    assert fm["tools"] == ["Read", "Bash(git:*)"]
    assert fm["meta"] == {"author": "me", "tags": ["a", "b"]}
    assert fm["items"] == [{"name": "x", "v": "1"}, "plain"]


def test_numbers_stay_strings_and_bools():
    fm = parse_yaml("version: 1.10\nflag: true\nother: False\n")
    assert fm == {"version": "1.10", "flag": True, "other": False}


def test_comments_ignored():
    assert parse_yaml("# c\na: b # trailing\n# x\nc: d\n") == {"a": "b", "c": "d"}


def test_bad_indentation():
    with pytest.raises(FrontmatterError):
        parse_yaml("  a: 1\nb: 2\n")


def test_round_trip():
    data = {
        "name": "x",
        "description": 'Use when: the user says "hi", or #tags',
        "version": "1.0",
        "tools": ["Read", "a,b"],
        "metadata": {"hermes": {"tags": ["y", "n"]}, "empty": ""},
        "flag": True,
    }
    text = "---\n" + dump_yaml(data) + "---\nbody"
    fm, body = split_frontmatter(text)
    assert fm == data and body == "body"
