"""Nomes conhecidos de atributos, para a lista da interface e a conferência antes de iniciar."""
from difflib import SequenceMatcher, get_close_matches

from src.attributes import name_key, normalize

ITEM_NAMES = (
    "Added Duality Damage", "Added Elemental Damage", "Added Physical Damage", "All Attributes",
    "All Spells", "Armor", "Attack Speed", "Basic Damage", "Basic Spells", "Bleed Chance",
    "Brute Damage", "Chill Chance", "Cooldown Reduction", "Cost Reduction", "Counterattack",
    "Critical Chance", "Critical Damage", "Dexterity", "Dodge", "DoT Damage", "Duality Damage",
    "Duality Penetration", "Duality Protection", "Duality Spells", "Elemental Damage",
    "Elemental Penetration", "Elemental Protection", "Elemental Spells", "Energy Shield",
    "Energy Shield on Block", "Energy Shield on Hit", "Energy Shield on Kill",
    "Energy Shield Percent", "Energy Shield Recovery", "Energy Shield Regen", "Experience", "Gold",
    "Harvest Chance", "Haste on use", "Health", "Health on Block", "Health on Hit",
    "Health on Kill", "Health Percent", "Health Recovery", "Health Regen", "Ignite Chance",
    "Intelligence", "Mana", "Mana on Kill", "Mana Percent", "Mana Recovery", "Mana Regen",
    "Mana Transfusion", "Mastery", "Movement Speed", "Physical Damage", "Physical Penetration",
    "Physical Protection", "Physical Spells", "Poison Chance", "Quick Heal",
    "Recovery Effectiveness", "Shock Chance", "Spell Avoid", "Spell Damage", "Strength",
    "Suppression Chance", "Vitality",
)

DUNGEON_NAMES = (
    "Abyss Realm", "Boss Clone", "Boss Damage", "Boss Life", "Dodge Chance",
    "Duality Protection", "Elemental Protection", "Golden Realm", "Iced Realm",
    "Monster Damage", "Monster Life", "More Elite Monsters", "More Monsters", "Movement Speed",
    "Physical Protection", "Spell Avoid", "Strike Chance", "Tar Realm", "Thunder Realm",
)

# Mods fixos de itens únicos. O jogo não permite rolar esses itens.
UNIQUE_MODS = frozenset({"bloody pact"})


def search(text, names):
    wanted = normalize(text)
    return sorted(name for name in names if wanted in normalize(name))


def suggest(name, names):
    known = {normalize(n): n for n in names}
    match = get_close_matches(normalize(name), known, n=1)
    return known[match[0]] if match else None


def unknown_names(rows, names, confirmed):
    """Nomes fora da lista e ainda não confirmados, com a sugestão mais próxima."""
    known = {name_key(n) for n in names}
    typed = [row["name"] if isinstance(row, dict) else row for row in rows]
    return [(name, suggest(name, names)) for name in typed
            if name_key(name) not in known and name_key(name) not in confirmed]


def same_words(a, b):
    """Compara palavra por palavra: "on hit" e "on kill" diferem; "healtn" e "health" não."""
    a, b = normalize(a).split(), normalize(b).split()
    return len(a) == len(b) and all(SequenceMatcher(None, x, y).ratio() >= 0.8 for x, y in zip(a, b))


def new_names(read, names):
    """Nomes lidos no jogo que faltam na lista. Quase iguais aos conhecidos são erro de leitura."""
    found = []
    for name in read:
        if normalize(name) not in UNIQUE_MODS and not any(same_words(name, n) for n in (*names, *found)):
            found.append(name.title())
    return found
