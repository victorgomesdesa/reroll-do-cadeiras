# Reroll sem marcar área e sem perder item bom

Data: 22/12/2026. Situação: desenho aprovado e código escrito neste PR; testado no jogo no segundo monitor; falta a verificação dos revisores.

## Para que serve

O app faz os cliques repetidos do craft no lugar do jogador. Esta mudança reduz a preparação manual e evita que um roll bom seja apagado.

São quatro melhorias:

1. Achar a caixa do item ou da dungeon sozinho, em qualquer monitor.
2. Só decidir depois de confirmar que o roll mudou.
3. Aceitar "este tier ou melhor".
4. Escolher atributos em uma lista.

## Fora desta mudança

- Tentar de novo após leitura ruim. Uma leitura ilegível continua encerrando o ciclo, como hoje.
- Avisos sobre versões antigas ou sobre o Tesseract.
- Trocar o Tesseract ou ler a memória do jogo.
- Rolar itens únicos. O jogo não permite (informado pelo jogador).
- Skill Spam, histórico e estatísticas.

## Como vai funcionar

### 1. Achar a caixa sozinho

- O app localiza a janela do VisionOT, em qualquer monitor, e procura nela as bordas douradas da caixa.
- **Itens:** o jogador deixa o mouse sobre o item e aperta F5. O app usa só o bloco Modifiers.
- **Dungeons:** o app procura os seis slots e o botão Reroll Mods.
- F3 continua testando sem clicar e mostra o que foi lido.
- F1 continua existindo como alternativa. Uma área marcada à mão só vale se o jogador escolher "Área manual". O padrão passa a ser "Automático", também para quem já tem uma área salva.
- Se não achar a caixa, ou se achar mais de um item aberto (comparação), o app avisa e não clica.

**Itens únicos:** mods como "Bloody Pact" não podem ser rolados. Ao ler um deles, o app para antes do primeiro clique e avisa: "Item único: não pode ser rolado". A lista de mods únicos começa com "Bloody Pact". Um mod único que ainda não esteja nela também impede o clique, com o aviso de linha não reconhecida.

### 2. Só decidir depois que o roll mudou

Depois de cada clique:

1. O app lê até o resultado ficar diferente do anterior.
2. Quando muda, lê mais uma vez. As duas leituras precisam ser iguais.
3. Só então compara com o alvo e decide se para ou clica.

Regras de segurança:

- Se nada mudar em 3 segundos, o app **para e avisa**. Ele não clica de novo. Isso cobre atraso do jogo, falta de recurso e o caso raro de um roll idêntico ao anterior.
- Durante a espera, a caixa sumir por um instante conta como "ainda não mudou". Uma caixa presente com linha ilegível encerra o ciclo, como hoje.
- F6 interrompe a espera na hora.
- O campo Delay vira a espera mínima antes da primeira leitura. O valor salvo é mantido.

### 3. Este tier ou melhor

Vale para Valores Específicos e Busca de Atributos. Dungeons não tem campo de tier e não muda.

```
Nome [Health          v]  Mínimo [800]  Tier [6]  [ou melhor v]  X
```

- As opções são "ou melhor" e "exato". Linhas novas começam em "ou melhor".
- "T6 ou melhor" aceita T6, T7 e acima. Uma linha sem tier não atende.
- Presets e configurações antigos abrem como "exato", para não mudar de sentido sem o jogador perceber.

### 4. Lista de atributos

- O campo de nome vira uma lista com busca: digitar "hea" mostra Health, Health Percent, Health Regen e Health Recovery.
- Há uma lista para itens e outra para dungeons. Elas começam com os nomes vistos nos prints, nos presets e no código atual.
- Nomes novos lidos com sucesso no jogo entram na lista automaticamente.
- Um nome fora da lista ainda pode ser usado, mas F5 pede confirmação antes do primeiro clique: "Helth não está na lista. Você quis dizer Health?"
- O modo "T7 em atributo específico" passa pela mesma conferência de nomes.

## Caminhos considerados

| Caminho | Vantagem | Desvantagem |
|---|---|---|
| **A. Fotografar a área da tela onde está a janela do jogo (escolhido)** | Simples; combina com o app, que já exige o jogo em primeiro plano | O jogo não pode estar coberto |
| B. Pedir a imagem direto à janela | Funciona com o jogo coberto | Nos testes, algumas capturas vieram em branco |
| C. Manter F1 e só incluir o segundo monitor | Menor mudança | Continua manual, e seleção folgada pode falhar |

A escolha do caminho A é proposta de quem vai construir e faz parte desta aprovação.

## Partes do código

- `src/ocr_engine.py`: localizar janela e caixa, capturar em todos os monitores, ler só Modifiers no reroll.
- `src/automation.py`: espera pela mudança e confirmação dupla.
- `src/attributes.py`: tier mínimo ou exato.
- `src/ui/components.py`, `src/ui/tabs.py`, `src/app.py`: lista, opção de tier, modo Automático ou Área manual e textos de ajuda.
- `src/presets.py` e configuração: ler o formato antigo e guardar a opção de tier e os nomes aprendidos.
- `README.md`: novo passo a passo.

## Como vamos saber que funcionou

Testes automáticos, sem mouse real:

- jogo atrasado: o item antigo aparece algumas vezes, depois vem o bom, e há só um clique;
- nada muda: para após o limite, sem segundo clique;
- leituras divergentes após a mudança: não clica;
- T7 atende "T6 ou melhor" e não atende "T6 exato"; preset antigo abre como exato;
- nome fora da lista pede confirmação;
- caixa encontrada nos recortes dos 11 itens capturados, com as linhas certas (exceto o item único);
- item com "Bloody Pact": mostra o aviso de item único e não clica nenhuma vez;
- dois itens abertos: avisa e não clica.

Teste no jogo, feito com o jogador:

- F3 em item e em dungeon, com o jogo no segundo monitor e no principal;
- um reroll curto, com limite de 5, em um item sem valor;
- um reroll curto de dungeon.

## A confirmar no jogo

- A caixa do item se atualiza com o mouse parado após o reroll. O app atual já depende disso.
- O clique cai no lugar certo no segundo monitor.
- As bordas da dungeon são reconhecidas direto na tela. Os prints enviados estavam comprimidos e não servem para confirmar.
- A automação é permitida pelas regras do servidor. Isso cabe ao jogador verificar.
