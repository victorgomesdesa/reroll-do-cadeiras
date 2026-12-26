"""Modelo comum para leituras de itens e modificadores de dungeon."""
import re
import unicodedata
from dataclasses import dataclass, replace
from decimal import Decimal

from src.config import DUNGEON_NAME_ONLY, LEGACY_ITEM_CORRECTIONS, OCR_CORRECTIONS, SPECIAL_ATTRIBUTES


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split()).replace("−", "-")


def name_key(name):
    return re.sub(r"\s*%$", " percent", normalize(name)).strip()


@dataclass(frozen=True)
class Attribute:
    name: str
    value: Decimal | None = None
    tier: int | None = None
    percent: bool = False

    @property
    def key(self):
        # Estes presets distinguem bônus fixos e relativos com o mesmo nome.
        if self.percent and self.name in {"health", "mana", "energy shield", "life"}:
            return self.name + " percent"
        return self.name

    def is_complete_dungeon_mod(self):
        if self.tier is None and self.value is None:
            return self.name in DUNGEON_NAME_ONLY and not self.percent
        return self.tier is not None and self.value is not None

    def __str__(self):
        prefix = f"T{self.tier} " if self.tier is not None else ""
        suffix = "" if self.value is None else f" {self.value:+f}" + ("%" if self.percent else "")
        return f"{prefix}{self.key}{suffix}"


NUMBER = r"[+-]?\s*\d+(?:[.,]\d+)?"
NAME = r"[^\W\d_][^\W\d_]*(?:[ '&’/-]+[^\W\d_]+)*"
BAD_TIER = re.compile(r"^\W*t[^\w\s](?=\s)", re.I)  # T? ou T&: há um tier, mas ilegível
TIER = re.compile(r"(?<!\w)[\[(]?\s*t(?:ier)?\s*[:#]?\s*(\d{1,2})(?!\d)\s*[\])]?", re.I)
END_VALUE = re.compile(rf"(?P<name>{NAME})(?:\s*[:=]\s*|\s+|(?=[+-]))(?P<num>{NUMBER})\s*(?P<pct>%?)")
START_VALUE = re.compile(rf"(?P<num>{NUMBER})\s*(?P<pct>%?)\s*(?P<name>{NAME})")


def parse_line(line, *, dungeon=False):
    line = normalize(line).strip(" •·|★◆♦*")
    line = re.sub(r"^[il|!\[\]]\s*(?=t[\ds?]+\s)", "", line)  # borda lateral da moldura
    line = re.sub(r"^ts(?=\s)", "t5", line)
    line = re.sub(r"^t(?:\?7|7\?)(?=\s)", "t7", line)
    # O jogo não usa #: antes do valor final, é o + lido errado.
    line = re.sub(r"\s\+?#\s*(?=\d+(?:[.,]\d+)?\s*%?$)", " +", line)
    if BAD_TIER.match(line):
        return None
    tags = list(TIER.finditer(line))
    if len(tags) > 1:
        return None
    tier = None
    if tags:
        tag = tags[0]
        tier = int(tag[1])
        line = (line[:tag.start()] + " " + line[tag.end():]).strip(" |:•")
    match = END_VALUE.fullmatch(line) or START_VALUE.fullmatch(line)
    if match:
        name = normalize(match["name"])
        value = Decimal(match["num"].replace(" ", "").replace(",", "."))
        return Attribute(name, value, tier, bool(match["pct"]) or name.endswith(" percent"))
    name = OCR_CORRECTIONS.get(line, line)
    if not dungeon:
        name = LEGACY_ITEM_CORRECTIONS.get(name, name)
    if name in SPECIAL_ATTRIBUTES:
        return Attribute(name, tier=tier)
    return None


def parse_tooltip(text):
    return tuple(attr for line in text.splitlines() if (attr := parse_line(line)) is not None)


@dataclass(frozen=True)
class Requirement:
    name: str
    minimum: Decimal | None = None
    tier: int | None = None
    required: bool = False
    percent: bool = False
    tier_min: bool = False

    @classmethod
    def from_row(cls, row, needs_value=False):
        name = name_key(row["name"])
        value = str(row.get("value", "")).strip()
        tier = str(row.get("tier", "")).strip().lower()
        if not name or (needs_value and not value):
            raise ValueError("Preencha o nome e o valor mínimo de cada alvo.")
        if tier and not re.fullmatch(r"t?\d{1,2}", tier):
            raise ValueError(f"Tier inválido para {name}. Use um número ou T7, por exemplo.")
        if value and not re.fullmatch(NUMBER + r"\s*%?", value):
            raise ValueError(f"Valor inválido para {name}.")
        minimum = Decimal(value.rstrip("% ").replace(",", ".").replace(" ", "")) if value else None
        return cls(name, minimum, int(tier.lstrip("t")) if tier else None,
                   row.get("required", False), value.endswith("%") or name.endswith(" percent"),
                   row.get("tier_mode") == "min")

    def matches(self, attr):
        if self.name:
            names = {attr.key}
            if attr.percent:
                names.add(attr.name.removesuffix(" percent") + " percent")
            if self.name not in names and not (self.percent and self.name == attr.name.removesuffix(" percent")):
                return False
        if self.minimum is not None and self.name == "health regen" and self.percent != attr.percent:
            return False
        if self.percent and not attr.percent:
            return False
        if self.tier is not None:
            if attr.tier is None or attr.tier < self.tier:
                return False
            if not self.tier_min and attr.tier != self.tier:
                return False
        return self.minimum is None or (attr.value is not None and attr.value >= self.minimum)


@dataclass(frozen=True)
class Criteria:
    rules: tuple[Requirement, ...]
    count: int

    @classmethod
    def from_tab(cls, mode, tab):
        data = tab.get_entries_data()
        if mode == "t7":
            if data["mode"] == "ANY":
                return cls((Requirement("", tier=7),), 1)
            rules = tuple(Requirement.from_row({"name": name, "tier": 7})
                          for name in data["specific_attributes"])
            count = 1
        else:
            rules = tuple(Requirement.from_row(row, mode == "values") for row in data)
            count = len(rules)
            if mode != "values" and tab.get_mode() == "MIN":
                text = tab.get_min_count()
                count = int(text) if text.isdigit() else 0
        kind = "modificador" if mode == "dungeon" else "atributo"
        if not rules:
            raise ValueError(f"Adicione pelo menos um {kind} à lista.")
        if count < 1:
            raise ValueError("Em Pelo menos, use um número inteiro a partir de 1.")
        if count > len(rules):
            plural = "modificadores" if mode == "dungeon" else "atributos"
            raise ValueError(f"Você pediu {count} {plural}, mas a lista só tem {len(rules)}. "
                             f"Mude para {len(rules)} ou menos.")
        if mode == "dungeon":
            if len({rule.name for rule in rules}) != len(rules):
                raise ValueError("Remova os nomes de mods repetidos.")
            if max(count, sum(rule.required for rule in rules)) > 6:
                raise ValueError("A dungeon tem apenas seis slots. Ajuste o mínimo ou os obrigatórios.")
        return cls(rules, count)

    def _match(self, attributes):
        """Associa cada linha a um atributo distinto, priorizando os obrigatórios."""
        assigned = {}

        def assign(rule_index, seen):
            for index, attr in enumerate(attributes):
                if index in seen or not self.rules[rule_index].matches(attr):
                    continue
                seen.add(index)
                if index not in assigned or assign(assigned[index], seen):
                    assigned[index] = rule_index
                    return True
            return False

        for index in sorted(range(len(self.rules)), key=lambda i: not self.rules[i].required):
            assign(index, set())
        return assigned

    def check(self, attributes):
        assigned = self._match(attributes)
        for index, rule in enumerate(self.rules):
            if rule.required and index not in assigned.values():
                return False, f"Falta o requisito obrigatório de {rule.name}"
        hits = ", ".join(str(attributes[i]) for i in assigned)
        return len(assigned) >= self.count, f"{len(assigned)}/{len(self.rules)} (mínimo {self.count})  {hits}"

    def compare(self, attributes):
        """Para cada linha: (regra, posição do atributo ou None, atende). Só para mostrar na tela."""
        found = {rule: index for index, rule in self._match(attributes).items()}
        used = set(found.values())
        result = []
        for index, rule in enumerate(self.rules):
            near = found.get(index)
            if near is None and rule.name:
                by_name = replace(rule, minimum=None, tier=None)
                near = next((i for i, attr in enumerate(attributes)
                             if i not in used and by_name.matches(attr)), None)
                used.add(near)
            result.append((rule, near, index in found))
        return result
