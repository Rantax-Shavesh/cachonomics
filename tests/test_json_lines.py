"""Tests for the shared JSON line parser."""

from __future__ import annotations

import unittest

from cachonomics.sources.json_lines import load_dict


class LoadDictTest(unittest.TestCase):
    def test_deep_nesting_returns_none(self) -> None:
        self.assertIsNone(load_dict("[" * 5000))

    def test_huge_integer_is_clamped(self) -> None:
        obj = load_dict('{"n": ' + "9" * 100 + "}")
        assert obj is not None
        self.assertEqual(obj["n"], 10**12)

    def test_non_dict_or_invalid_returns_none(self) -> None:
        self.assertIsNone(load_dict("not json"))
        self.assertIsNone(load_dict("[1, 2, 3]"))
        self.assertIsNone(load_dict("42"))


if __name__ == "__main__":
    unittest.main()
