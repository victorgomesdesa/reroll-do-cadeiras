# Leitura automática Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Tasks 1 a 5 implementadas neste PR. A Task 6 foi feita no segundo monitor; o monitor principal não foi testado. Nada entra na main antes da verificação.**

**Goal:** achar a caixa do item ou da dungeon sozinho, só decidir após o roll mudar, aceitar tier mínimo e escolher atributos em lista.

**Architecture:** um módulo novo localiza e fotografa a janela do jogo; o leitor atual passa a receber essa imagem e localizar a caixa pelas bordas. O ciclo de reroll ganha uma etapa que espera a mudança. Regras, nomes e telas são ampliados sem trocar o Tesseract.

**Tech Stack:** Python 3.12, Pillow, pytesseract, customtkinter, pywin32, unittest.

**Spec:** `docs/superpowers/specs/2026-12-22-leitura-automatica-design.md`

## Global Constraints

- Nenhum clique quando a leitura é inválida, a caixa não é única ou o roll não mudou.
- Limite de espera pela mudança: 3 segundos. Leitura ilegível encerra o ciclo, sem nova tentativa.
- Presets e configurações antigos continuam abrindo; sem opção de tier salva, valem como "exato".
- Não ler memória do jogo. Não alterar o Skill Spam nem `game_automation.py`.
- Nenhuma dependência nova. Textos da interface em português.
- Testes: `python -m unittest discover -s tests -v`, sem mouse nem tela reais.

## Review Focus

- Monitor à esquerda do principal: coordenadas negativas continuam certas (Task 2).
- Janela do jogo minimizada ou fechada: avisa, não clica (Task 2).
- Fonte JSON, que só aceita revisões novas: a espera não falha nem exige segunda leitura (Task 4).
- F6 durante a espera: sai sem outro clique (Task 4).
- Preset antigo salvo de novo sem edição: continua "exato" (Task 1 e Task 5).

---

### Task 1: Tier mínimo e catálogo de nomes

**Files:** Create `src/catalog.py`; Modify `src/attributes.py`; Test `tests/test_rules.py`

**Interfaces — Produces:**
- `Requirement.tier_min: bool = False`; a linha usa a chave `"tier_mode"`, com `"min"` ou `"exact"`. Ausente equivale a `"exact"`.
- `ITEM_NAMES: tuple[str, ...]`, `DUNGEON_NAMES: tuple[str, ...]`, `UNIQUE_MODS = frozenset({"bloody pact"})`
- `search(text: str, names) -> list[str]`; `suggest(name: str, names) -> str | None`

- [ ] **Step 1: Testes que falham**

```python
def rule(**row): return Requirement.from_row({"name": "Health", "tier": "6", **row})
t5, t6, t7, no_tier = parse_tooltip("T5 Health +1\nT6 Health +1\nT7 Health +1\nHealth +1")

def test_tier_min(self):
    self.assertEqual([False, True, True, False], [rule(tier_mode="min").matches(a) for a in (t5, t6, t7, no_tier)])

def test_tier_exact_is_legacy_default(self):
    for row in ({}, {"tier_mode": "exact"}):
        self.assertEqual([False, True, False, False], [rule(**row).matches(a) for a in (t5, t6, t7, no_tier)])

def test_names(self):
    self.assertEqual(["Health", "Health Percent", "Health Recovery", "Health Regen"], search("hea", ITEM_NAMES))
    self.assertEqual("Health", suggest("Helth", ITEM_NAMES))
    self.assertIsNone(suggest("zzzz", ITEM_NAMES))
```

- [ ] **Step 2:** rodar `python -m unittest tests.test_rules -v`; esperado: FAIL por `src.catalog` ausente.
- [ ] **Step 3:** implementar. `suggest` usa `difflib.get_close_matches`; `search` compara com `normalize` e devolve em ordem alfabética.
  - `ITEM_NAMES`: Added Physical Damage, All Attributes, All Spells, Armor, Attack Speed, Basic Damage, Brute Damage, Critical Chance, Critical Damage, Dodge, Duality Damage, Duality Penetration, Duality Protection, Elemental Protection, Energy Shield on Kill, Energy Shield Percent, Energy Shield Regen, Experience, Gold, Haste on use, Health, Health Percent, Health Recovery, Health Regen, Mana, Mana Percent, Mana Regen, Movement Speed, Physical Damage, Physical Penetration, Physical Protection, Poison Chance, Spell Damage, Strength, Vitality.
  - `DUNGEON_NAMES`: Abyss Realm, Boss Clone, Boss Damage, Boss Life, Dodge Chance, Duality Protection, Elemental Protection, Golden Realm, Iced Realm, Monster Damage, Monster Life, More Monsters, Movement Speed, Physical Protection, Spell Avoid, Strike Chance, Tar Realm, Thunder Realm.
- [ ] **Step 4:** rodar a suíte inteira; esperado: OK.
- [ ] **Step 5:** commit `Aceita tier mínimo e cria catálogo de atributos`.

### Task 2: Janela do jogo em qualquer monitor

**Files:** Create `src/window.py`; Modify `src/automation.py` (`check_window` passa a usar `is_game_title`); Test `tests/test_window.py`

**Interfaces — Produces:**
- `is_game_title(title: str) -> bool`: começa com "visionot", sem diferenciar maiúsculas
- `find_game() -> tuple[int, int, int, int]`: área em coordenadas de tela. Levanta `ValueError` se não houver janela, se houver mais de uma ou se estiver minimizada
- `capture(bbox) -> Image`: `ImageGrab.grab(bbox=bbox, all_screens=True)`

- [ ] **Step 1: Testes que falham**, com `win32gui` e `ImageGrab` simulados
  - `test_negative_monitor`: janela em `(-1920, 0, 0, 1080)`; `find_game()` devolve esse valor e `capture` o repassa com `all_screens=True`.
  - `test_missing_minimized_or_duplicate`: cada um dos três casos levanta `ValueError`.
- [ ] **Step 2:** rodar `python -m unittest tests.test_window -v`; esperado: FAIL por módulo ausente.
- [ ] **Step 3:** implementar. O processo precisa estar em DPI por monitor antes de criar a interface, para captura e clique usarem a mesma escala; configurar em `main.py`.
- [ ] **Step 4:** rodar a suíte; esperado: OK.
- [ ] **Step 5:** commit `Localiza o VisionOT em qualquer monitor`.

### Task 3: Achar a caixa e ler só Modifiers

**Files:** Modify `src/ocr_engine.py`, `src/readers.py`; Create `tests/fixtures/itens/*.png`; Test `tests/test_locate.py`

**Interfaces**
- Consumes: `find_game`, `capture`, `UNIQUE_MODS`
- Produces:
  - `locate_items(image) -> list[tuple[tuple[int, int, int, int], ...]]`: uma lista de blocos por tooltip
  - `Reading.missing: bool = False` (caixa ausente) e `Reading.confirmed: bool = False` (fonte não precisa de segunda leitura; `JsonReader` usa `True`)
  - `AutoReader(dungeon: bool = False).read() -> Reading`, com `button` em coordenadas de tela

**Decisões**
- Um tooltip é um grupo de bordas com mesma esquerda e direita, largura de pelo menos 260 px e três ou mais blocos separados por 2 a 9 px. Os painéis laterais medidos têm até 228 px.
- Modifiers é o bloco cujo texto começa com "Modifiers"; testar do mais alto para o mais baixo. A contagem de linhas continua sendo conferida pela altura (20 px por linha).
- As fixtures são só recortes de tooltip, sem chat, nomes de jogadores nem inventário.

- [ ] **Step 1: Testes que falham**
  - `test_locate_each_fixture`: um tooltip em cada recorte, também colado em uma tela preta de 1936×1056.
  - `test_two_tooltips`: dois recortes na mesma tela resultam em problema "Mais de um item aberto." e nenhum modificador.
  - `test_no_tooltip`: tela preta resulta em `missing=True`.
  - `test_unique`: texto `Modifiers\nBloody Pact\nAll Spells +4` resulta em problema "Item único: não pode ser rolado".
  - `test_dungeon_button_offset`: janela em `(-1920, 0)` soma esse deslocamento ao botão.
  - `test_real_text`, pulado quando não há Tesseract: linhas esperadas dos 10 itens comuns.
- [ ] **Step 2:** rodar `python -m unittest tests.test_locate -v`; esperado: FAIL por `locate_items` ausente.
- [ ] **Step 3:** implementar, mantendo `OCRReader` para "Área manual".
- [ ] **Step 4:** rodar a suíte; esperado: OK.
- [ ] **Step 5:** commit `Encontra item e dungeon sem marcar área`.

### Task 4: Esperar o roll mudar

**Files:** Modify `src/automation.py`, `src/readers.py`; Test `tests/test_reroll.py`

**Interfaces**
- Consumes: `Reading.missing`, `Reading.confirmed`
- Produces: `AutomationEngine._wait_change(reader, previous, dungeon, needs_tiers, delay) -> Reading | None`; `None` significa cancelado

**Decisões**
- Esperar `delay`; depois ler até `modifiers != previous`, com 0,05 s entre leituras. O limite de 3 s conta a partir do fim de `delay`.
- `missing` conta como "ainda não mudou". Qualquer outro problema encerra pelo `validate` atual.
- Após a mudança, ler de novo, salvo `confirmed`. Se as duas leituras divergirem, parar com "Leituras diferentes após o reroll."
- No limite, parar com "O roll não mudou em 3 segundos. Verifique os recursos."
- `JsonReader`: durante a espera, revisão repetida devolve `missing=True`.

- [ ] **Step 1: Testes que falham**; `bad` e `good` são leituras de item, e o relógio é simulado
  - `test_late_game`: leituras `bad, bad, bad, good, good` encontram o alvo com 1 clique.
  - `test_never_changes`: só `bad`; para com 1 clique e a mensagem do limite.
  - `test_disagreement`: `bad, good, other`; levanta `ValueError` com 1 clique.
  - `test_box_blinks`: `bad, missing, good, good`; encontra com 1 clique.
  - `test_illegible_after_click`: `bad`, depois leitura com problema; levanta `ValueError` com 1 clique.
  - `test_stop_while_waiting`: `stop()` durante a espera; 1 clique, sem mensagem de limite.
  - `test_json_single_read`: leitura `confirmed` não pede a segunda.
- [ ] **Step 2:** rodar `python -m unittest tests.test_reroll -v`; esperado: os novos falham.
- [ ] **Step 3:** implementar e ajustar os testes atuais que assumem uma leitura por clique, sem afrouxar as conferências de clique.
- [ ] **Step 4:** rodar a suíte; esperado: OK.
- [ ] **Step 5:** commit `Espera o roll mudar antes de decidir`.

### Task 5: Telas, presets e ajuda

**Files:** Modify `src/ui/components.py`, `src/ui/tabs.py`, `src/app.py`, `README.md`; Test `tests/test_ui_data.py`

**Interfaces**
- Consumes: tudo acima
- Produces:
  - `AttributeRow(..., names=(), tier_mode="min")`; `to_dict()` inclui `tier_mode` quando há tier
  - `unknown_names(rows, names, confirmed) -> list[tuple[str, str | None]]`
  - configuração `capture_mode` (`"auto"` ou `"manual"`, padrão `"auto"`) e `learned_names` (`{"item": [], "dungeon": []}`)

**Decisões**
- `load_data` passa `"exact"` quando `tier_mode` não existe. O botão de adicionar linha usa `"min"`.
- F5 com nome fora da lista pergunta e, no "sim", guarda o nome para a sessão e pede para voltar ao jogo e apertar F5 de novo. A pergunta tira o foco do jogo, e o app só clica com ele em primeiro plano.
- Só nomes de leituras válidas entram em `learned_names`. Mods únicos não entram.
- F1 muda para "Área manual" após uma seleção concluída.
- README: novo passo a passo, "ou melhor", itens únicos e limite de 3 segundos.

- [ ] **Step 1: Testes que falham**
  - `test_legacy_row_round_trip`: linha antiga com tier carrega e salva como `"exact"`.
  - `test_new_row_default`: linha nova com tier salva `"min"`.
  - `test_unknown_names`: "Helth" devolve `[("Helth", "Health")]`; depois de confirmado, `[]`.
  - `test_t7_names_checked`: nomes do modo T7 específico passam pela mesma função.
  - `test_missing_capture_mode_is_auto`: configuração antiga com `regions` abre em `"auto"`.
- [ ] **Step 2:** rodar `python -m unittest tests.test_ui_data -v`; esperado: FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** rodar a suíte e abrir `python main.py`; esperado: OK e as cinco abas aparecem sem erro.
- [ ] **Step 5:** commit `Adiciona lista de atributos e captura automática à interface`.

### Task 6: Validação no jogo, com o jogador

- [ ] F3 em item e em dungeon, no monitor principal e no secundário: leitura igual à tela e nenhum clique.
- [ ] F5 com limite 5 em um item sem valor, no monitor secundário: cliques no item certo, um por roll.
- [ ] F5 com limite 3 em dungeon: cliques só em Reroll Mods.
- [ ] Registrar o resultado no PR de implementação. A versão 1.2.7 e as notas vão neste PR; a publicação ocorre depois da aprovação.
