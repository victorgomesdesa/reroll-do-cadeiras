# Plano do novo layout

**Desenho:** `docs/superpowers/specs/2026-12-22-novo-layout-design.md`

**Restrições:** nenhuma mudança em leitura, clique ou formato dos presets; `active_tab` continua de 0 a 4; `game_automation.py` não é tocado; o painel nunca recebe o foco.

- [x] 1. `src/attributes.py`: `Criteria.compare(attributes) -> [(regra, atributo ou None, atende)]`, com a mesma associação de `check`. Testes em `tests/test_reroll.py`.
- [x] 2. `src/config.py` e `src/ui/`: paleta única `THEME`, páginas com cabeçalho fixo e corpo rolável, `PresetSelector` com "Excluir preset" na lista, `ReadingCard`.
- [x] 3. `src/app.py`: menu lateral, barra de baixo e página Ajustes.
- [x] 4. `src/ui/panel.py`: `Panel` e `panel_position(area, size, mouse, saved)`; `AutomationEngine` passa o resultado para `app.finish`.
- [x] 5. Testes de interface: configuração de ida e volta, troca de telas, estados do painel e posição.
- [ ] 6. Conferir as telas reais, claro e escuro. README, versão 1.2.8, `.exe` e PR.

**Conferir na revisão:** janela pequena, muitos alvos no painel, jogo fechado, dois monitores com escalas diferentes, configuração da 1.2.7.
