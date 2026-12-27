"""Fontes de leitura. Cada chamada entrega uma única observação, sem mesclar rerolls."""
import json
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Protocol

from src.attributes import Attribute, normalize


@dataclass(frozen=True)
class Reading:
    modifiers: tuple[Attribute, ...]
    implicits: tuple[Attribute, ...] = ()
    text: str = ""
    problem: str = ""
    button: tuple[int, int] | None = None
    missing: bool = False  # a caixa não está na tela
    confirmed: bool = False  # a fonte dispensa a segunda leitura
    effects: int = 0  # linhas laranja de item único, que não têm valor
    implicit: bool = False  # os rolls são dos Implicits, e não dos Modifiers

    @property
    def rows(self):
        """Linhas que os rolls mudam. As do outro quadro ficam paradas, porque o material é outro."""
        return self.implicits if self.implicit else self.modifiers

    def validate(self, dungeon, needs_tiers):
        if self.problem:
            raise ValueError(self.problem)
        if not self.rows:
            raise ValueError("Nenhum implícito identificado." if self.implicit else "Nenhum modificador identificado.")
        if dungeon and (len(self.modifiers) != 6 or not all(
                mod.is_complete_dungeon_mod() for mod in self.modifiers)):
            raise ValueError("É preciso ler os seis mods completos da dungeon.")
        if needs_tiers and not any(a.tier is not None for a in self.rows):
            raise ValueError("Este item não mostra tier. Busque pelo valor mínimo, com o Tier em branco.")


class Reader(Protocol):
    def read(self) -> Reading: ...


def decode_attribute(row):
    if not isinstance(row, dict) or not isinstance(row.get("name"), str):
        raise ValueError("Modificador inválido.")
    name = normalize(row["name"])
    value = row.get("value")
    tier = row.get("tier")
    percent = row.get("percent", name.endswith(" percent"))
    if not name or type(percent) is not bool:
        raise ValueError("Nome ou indicador percentual inválido.")
    if tier is not None and (type(tier) is not int or not 0 <= tier <= 99):
        raise ValueError("Tier inválido.")
    if value is not None:
        if type(value) not in (int, Decimal) or not Decimal(value).is_finite():
            raise ValueError("Valor inválido.")
        value = Decimal(value)
    return Attribute(name, value, tier, percent)


class JsonReader:
    """Contrato opcional para um exportador autorizado. Não acessa o cliente."""

    def __init__(self, path, dungeon=False, implicit=False):
        self.path = Path(path)
        self.implicit = implicit
        self.kind = "dungeon" if dungeon else "item"
        self.last_revision = None

    def read(self):
        with self.path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError("Exportação maior que 64 KiB.")
        doc = json.loads(raw, parse_float=Decimal)
        if not isinstance(doc, dict) or doc.get("kind") != self.kind:
            raise ValueError(f"Esperava uma leitura de {self.kind}.")
        revision = doc.get("revision")
        if type(revision) is int and revision == self.last_revision:
            return Reading((), problem="Falta uma nova revisão após o reroll.", missing=True)
        stamp = doc.get("timestamp_ms")
        if type(stamp) is not int or not 0 <= time.time_ns() // 1_000_000 - stamp <= 3000:
            raise ValueError("Exportação sem data válida ou desatualizada.")
        if type(revision) is not int or (self.last_revision is not None and revision <= self.last_revision):
            raise ValueError("Falta uma nova revisão após o reroll.")
        if not isinstance(doc.get("modifiers"), list) or not isinstance(doc.get("implicits", []), list):
            raise ValueError("Listas de atributos inválidas.")
        result = Reading(tuple(map(decode_attribute, doc["modifiers"])),
                         tuple(map(decode_attribute, doc.get("implicits", []))), confirmed=True,
                         implicit=self.implicit)
        self.last_revision = revision
        return result
