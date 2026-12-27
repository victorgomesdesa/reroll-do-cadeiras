"""Nomes conhecidos de atributos, para a lista da interface e a conferência antes de iniciar."""
from difflib import SequenceMatcher, get_close_matches

from src.attributes import name_key, normalize

# Modificadores de item por tipo: ataque, defesa, suporte, atributos e só de itens únicos
ITEM_KINDS = {
    "attack": (
        "Added Duality Damage", "Added Elemental Damage", "Added Physical Damage", "All Spells",
        "Attack Speed", "Basic Damage", "Basic Spells", "Bleed Chance", "Chill Chance",
        "Counterattack", "Critical Chance", "Critical Damage", "DoT Damage", "Duality Damage",
        "Duality Penetration", "Duality Spells", "Elemental Damage", "Elemental Penetration",
        "Elemental Spells", "Harvest Chance", "Ignite Chance", "Physical Damage",
        "Physical Penetration", "Physical Spells", "Poison Chance", "Shock Chance", "Spell Damage",
        "Suppression Chance",
    ),
    "defense": (
        "Armor", "Dodge", "Duality Protection", "Elemental Protection",
        "Energy Shield", "Energy Shield Percent", "Health", "Health Percent", "Mana", "Mana Percent",
        "Physical Protection", "Spell Avoid",
    ),
    "support": (
        "Cooldown Reduction", "Cost Reduction", "Energy Shield Recovery", "Energy Shield Regen",
        "Energy Shield on Block", "Energy Shield on Hit", "Energy Shield on Kill", "Experience",
        "Gold", "Haste on use", "Health Recovery", "Health Regen", "Health on Block",
        "Health on Hit", "Health on Kill", "Mana Recovery", "Mana Regen", "Mana Transfusion",
        "Mana on Kill", "Movement Speed", "Quick Heal", "Recovery Effectiveness",
    ),
    "attributes": (
        "All Attributes", "Dexterity", "Intelligence", "Mastery", "Strength", "Vitality",
    ),
    "unique": (  # fora da lista Affixes da Enciclopédia do jogo
        "Added Adaptive Damage", "Ailments Chance", "Brute Damage", "Damage", "Damage Reduction",
        "Earth Damage", "Lightning Spells", "Penetration",
    ),
}
# Implicits têm nomes que não saem em Modifiers. Vieram de capturas; os que faltarem são aprendidos nos rolls.
IMPLICIT_KINDS = {
    "attack": (
        "Added Adaptive Damage", "Ailments Chance", "All Spells", "Attack Speed", "Basic Damage", "Boss Damage",
        "Counterattack", "Critical Chance", "Damage", "Death Damage", "DoT Damage", "Duality Damage",
        "Earth Damage", "Elemental Damage", "Fire Damage", "Holy Damage", "Ice Damage", "Lightning Damage",
        "Magic Damage", "Melee Damage", "Physical Damage", "Ranged Damage", "Shield Damage",
    ),
    "defense": (
        "Armor", "Block Chance", "Damage Reduction", "Dodge", "Energy Shield", "Energy Shield Percent",
        "Health", "Health Percent", "Mana", "Spell Avoid",
    ),
    "support": (
        "Energy Shield on Hit", "Experience", "Health Regen", "Health on Hit", "Movement Speed",
        "Recovery Effectiveness",
    ),
    "attributes": ("Dexterity", "Strength", "Vitality"),
}
IMPLICIT_NAMES = tuple(sorted(name for names in IMPLICIT_KINDS.values() for name in names))
ITEM_NAMES = tuple(sorted(name for names in ITEM_KINDS.values() for name in names))

DUNGEON_NAMES = (
    "Abyss Realm", "Boss Clone", "Boss Damage", "Boss Life", "Dodge Chance",
    "Duality Protection", "Elemental Protection", "Golden Realm", "Iced Realm",
    "Monster Damage", "Monster Life", "More Elite Monsters", "More Monsters", "Movement Speed",
    "Physical Protection", "Spell Avoid", "Strike Chance", "Tar Realm", "Thunder Realm",
)

KIND_BY_NAME = {name_key(name): kind for kind, names in ITEM_KINDS.items() for name in names}


def item_kind(name):
    """Tipo de um modificador de item, ou None se o nome não for conhecido."""
    return KIND_BY_NAME.get(name_key(name))


IMPLICIT_BY_NAME = {name_key(name): kind for kind, names in IMPLICIT_KINDS.items() for name in names}


def implicit_kind(name):
    """Tipo de um implícito. Os que não estão na lista seguem o do modificador de mesmo nome."""
    key = name_key(name)
    return IMPLICIT_BY_NAME.get(key) or item_kind(name) or ("attack" if key.endswith(" damage") else None)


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
        if not any(same_words(name, n) for n in (*names, *found)):
            found.append(name.title())
    return found
