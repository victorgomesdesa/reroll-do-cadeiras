"""Nomes conhecidos de atributos, para a lista da interface e a conferência antes de iniciar."""
from difflib import get_close_matches

from src.attributes import name_key, normalize

ITEM_NAMES = (
    "Added Physical Damage", "All Attributes", "All Spells", "Armor", "Attack Speed",
    "Basic Damage", "Brute Damage", "Critical Chance", "Critical Damage", "Dodge",
    "Duality Damage", "Duality Penetration", "Duality Protection", "Elemental Protection",
    "Energy Shield on Kill", "Energy Shield Percent", "Energy Shield Regen", "Experience",
    "Gold", "Haste on use", "Health", "Health Percent", "Health Recovery", "Health Regen",
    "Mana", "Mana Percent", "Mana Regen", "Movement Speed", "Physical Damage",
    "Physical Penetration", "Physical Protection", "Poison Chance", "Spell Damage",
    "Strength", "Vitality",
)

DUNGEON_NAMES = (
    "Abyss Realm", "Boss Clone", "Boss Damage", "Boss Life", "Dodge Chance",
    "Duality Protection", "Elemental Protection", "Golden Realm", "Iced Realm",
    "Monster Damage", "Monster Life", "More Monsters", "Movement Speed",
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


def new_names(read, names):
    """Nomes lidos no jogo que faltam na lista. Quase iguais aos conhecidos são erro de leitura."""
    found = []
    for name in read:
        known = [normalize(n) for n in (*names, *found)]
        if normalize(name) not in UNIQUE_MODS and not get_close_matches(normalize(name), known, n=1, cutoff=0.83):
            found.append(name.title())
    return found
