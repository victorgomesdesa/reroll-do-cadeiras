"""Regras de tier e catálogo de nomes."""
import unittest

from src.attributes import Requirement, parse_tooltip
from src.catalog import DUNGEON_NAMES, ITEM_NAMES, search, suggest


def rule(**row):
    return Requirement.from_row({"name": "Health", "tier": "6", **row})


class Tiers(unittest.TestCase):
    attributes = parse_tooltip("T5 Health +1\nT6 Health +1\nT7 Health +1\nHealth +1")

    def matches(self, **row):
        return [rule(**row).matches(a) for a in self.attributes]

    def test_tier_min(self):
        self.assertEqual([False, True, True, False], self.matches(tier_mode="min"))

    def test_tier_exact_is_legacy_default(self):
        for row in ({}, {"tier_mode": "exact"}):
            with self.subTest(row=row):
                self.assertEqual([False, True, False, False], self.matches(**row))


class Names(unittest.TestCase):
    def test_search(self):
        self.assertEqual(["Health", "Health Percent", "Health Recovery", "Health Regen",
                          "Health on Block", "Health on Hit", "Health on Kill",
                          "Quick Heal"],
                         search("hea", ITEM_NAMES))
        self.assertEqual(sorted(DUNGEON_NAMES), search("", DUNGEON_NAMES))

    def test_suggest(self):
        self.assertEqual("Health", suggest("Helth", ITEM_NAMES))
        self.assertIsNone(suggest("zzzz", ITEM_NAMES))
