# Reroll do Cadeiras

Ferramenta em Python para leitura de itens e dos seis modificadores da tela Dungeons do VisionOT. Use automação somente onde ela for autorizada. Verifique as [regras do servidor](https://visionot.online/terms) antes de ativar cliques.

![Tela Item, com os modificadores procurados e a última leitura](docs/img/janela-item.png)

![Aba Implícitos, com os valores procurados e a última leitura](docs/img/janela-implicitos.png)

![Tela Dungeon, com os modificadores procurados e a última leitura](docs/img/janela-dungeon.png)

## Execução no Windows

Use Python 3.10 ou mais recente. O ambiente local de validação usa Python 3.12. Na raiz do projeto, execute no PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Se o ambiente já estiver preparado, basta a última linha. Para OCR, use Tesseract com o idioma inglês na instalação padrão do Windows ou coloque o executável em `tesseract_portable/tesseract.exe` e o [modelo inglês](https://github.com/tesseract-ocr/tessdata_fast/blob/main/eng.traineddata) em `tesseract_portable/tessdata/eng.traineddata`. Os binários e o ambiente virtual ficam fora do Git.

## Primeiro teste sem gastar recursos

1. Escolha **Item** ou **Dungeon** no menu e deixe a leitura em **Automático**. No jogo, deixe o mouse sobre o item ou abra o Dungeon Master.
2. O programa procura a caixa na janela do VisionOT, em qualquer monitor. Deixe a janela visível e só um item aberto. Se a caixa não for encontrada, pressione **F1** e arraste para marcar a área; a leitura passa para **Área manual**. Essa opção fica em **Ajustes**. Itens e dungeons têm áreas independentes. Para itens, basta a área encostar na caixa: o programa lê a caixa inteira e mostra o resultado na hora.
3. Volte ao jogo e pressione **F3**. O painel mostra a leitura e o que atende ao alvo. O teste não clica. Se faltar uma linha, não use F5.
4. Escolha a **Velocidade** em **Ajustes** e o limite de rerolls. **Rápida** é a indicada para o uso normal. Se o jogo ou a internet estiver lento, use **Segura**. Em **Personalizada**, você define a espera depois de cada roll e a duração do clique. Com o VisionOT em primeiro plano, use **F5** para iniciar e **F6** para parar. Os atalhos podem ser trocados em **Ajustes** ou deixados em branco, para o app ficar aberto sem reagir a nenhuma tecla. A tecla do Skill Spam fica na tela dele e também pode ser apagada. As regras são fixadas no início de cada execução.
5. Ao iniciar, a janela é minimizada e um painel pequeno aparece no canto do jogo mais distante do mouse, com o contador, os alvos e o motivo da parada. Ele não tira o foco do jogo. Arraste-o pela faixa de cima se precisar; ele não deve cobrir o item.

O programa avalia o estado inicial e o resultado do último clique permitido. Depois de cada clique, espera o roll mudar e exige duas leituras iguais antes de decidir. O sorteio pode repetir o resultado: se o item continuar igual por 3 segundos, conta como um roll e o programa segue. Com 5 rolls seguidos iguais, ou 15 nos implícitos e em item único, para e pede para conferir o material. A velocidade define a espera antes da primeira leitura; a conferência é a mesma em todas. Se a imagem do item for idêntica à anterior, o texto não é lido de novo. Falhas de leitura detectadas interrompem o ciclo. O OCR pode confundir um nome, número ou tier mesmo em uma leitura aparentemente completa.

### Itens

O tipo de cada implícito é fixo, mas o valor pode ser rolado. O material dos implícitos é diferente do dos modificadores, por isso cada busca tem a sua aba. Durante os rolls no modo Automático, só o quadro da aba aberta é lido: **Implicits** em Implícitos e **Modifiers** nas outras. O outro quadro fica parado, e isso não interrompe os rolls. Em Modificadores e T7, o teste (F3) também mostra os implícitos, só para conferência. Na área manual, selecione os quadros inteiros de **Implicits** e **Modifiers**, incluindo as bordas, ou só o texto do quadro que vai rolar. Qualidade, nível, requisitos e o aprimoramento no título também ficam fora da busca. Para rerrolar, primeiro selecione no jogo o material de roll, porque o programa não o escolhe. Depois mantenha o cursor sobre o item. A ação é Shift + clique esquerdo. Em item único, o tipo de cada modificador é fixo e só o valor muda, com o material próprio para isso: busque pelo modificador e pelo valor mínimo. A linha laranja, como Bloody Pact, é um efeito sem valor e o programa a ignora.

Em **Última leitura**, o botão **+** leva a linha lida para a lista de alvos, já com o valor e o tier, e o **−** tira de lá. Depois é só ajustar o mínimo.

O campo de nome sugere opções enquanto você digita. Um nome fora da lista pede confirmação antes de iniciar. Nomes novos lidos no jogo entram na lista.

- **Implícitos** preenche os alvos ao testar a leitura do item. Cada leitura válida remove os alvos ausentes, mantém os mínimos já ajustados dos implícitos em comum e usa o valor lido como mínimo dos novos. Ajuste o mínimo desejado antes de iniciar a rolagem. Nomes novos ficam salvos no catálogo local.
- **Modificadores** permite deixar o mínimo ou o tier vazios. Para Health de pelo menos 800 em T4, digite `Health`, `800` e `4`. Para percentuais, use o nome da tela e o sufixo % no valor, como `Health Regen` e `32%`. O nome `Health Percent` continua aceitando o mínimo `32` de presets antigos.
- Para combinar T4 Health e T6 Health Percent, adicione duas linhas e use Todos. Uma linha lida só pode atender a um requisito por vez. Esta aba reúne as antigas Valores e Atributos, e os presets das duas são mantidos.
- **Tier** pode ser "ou melhor" (T6 aceita T6, T7 e acima) ou "exato". Linhas novas começam em "ou melhor"; presets antigos abrem como "exato".
- **T7** aceita qualquer T7 ou um dos nomes exatos separados por vírgulas. Uma leitura sem nenhum tier interrompe buscas que exigem tiers.

### Dungeons

No Dungeon Master, escolha a dungeon e adicione os seis mods. Na área manual, selecione com F1 a coluna central inteira, desde MODIFIERS até abaixo de **Reroll Mods**, incluindo as bordas laterais dos slots. Cadastre os nomes como aparecem na tela, sem T3, valor ou Stat Multiplier. Maiúsculas e espaços repetidos são ignorados.

Para aceitar Boss Life e pelo menos um entre Dodge Chance e Spell Avoid, adicione os três nomes, marque Boss Life como obrigatório e escolha Pelo menos 2. Em Todos, cada nome precisa aparecer. A lista de candidatos pode ter mais de seis nomes no modo Pelo menos.

Cada clique em Reroll Mods troca os seis juntos e pode consumir recursos. O leitor valida a legenda, a posição e seis linhas completas. Golden Realm, Abyss Realm, Iced Realm, Tar Realm, Thunder Realm e Boss Clone podem aparecer apenas pelo nome. O Stat Multiplier não conta como mod nem como valor do mod especial. Os demais mods exigem tier e valor. Se os seis resultados permanecerem idênticos por 3 segundos, o ciclo para. Não há clique em Max Mods ou Enter Dungeon. O fluxo antigo de chave, Orb e mochila foi retirado da aplicação modular. Os presets antigos de chaves ficam separados dos novos presets de dungeon.

## Arquitetura e investigação da leitura direta

- `main.py` mostra o splash e inicia `GameAutomation` em `src/app.py`. A interface e os presets ficam em `src/ui/` e `src/presets.py`. No `.exe`, os presets e as configurações ficam na mesma pasta do programa. Na primeira vez, o app pergunta onde ficar e sugere `C:\Reroll do Cadeiras`; em **Ajustes** dá para abrir ou mudar a pasta e também desinstalar (`src/folder.py`). A desinstalação remove o programa e os atalhos; os presets e as configurações só saem se você marcar, e vão para a Lixeira. Pelo código-fonte, ficam na pasta atual. A consulta de versões usa `src/updater.py`. Skill Spam continua independente dos rerolls. `game_automation.py` é a versão legada, sem as mudanças desta season.
- `src/readers.py` define o contrato `Reader.read() -> Reading`. `src/window.py` localiza e fotografa a janela do jogo. `src/ocr_engine.py` encontra as caixas e faz o OCR. `src/catalog.py` guarda os nomes conhecidos. `src/attributes.py` mantém valor decimal, sinal, percentual, nome e tier por ocorrência e avalia combinações. `src/automation.py` recebe a fonte e os critérios e decide quando parar.
- O cliente observado foi **VisionOT - Chernobyl**, com versão de arquivo Windows **1.0.0.0**. Isso não confirma o número da season nem a versão do conteúdo. A consulta ao [site oficial](https://visionot.online/) e à [página de download](https://visionot.online/download) não identificou uma API pública para obter o estado corrente dos mods. As páginas acessíveis durante a análise não permitiram confirmar autorização para automação.
- Existem módulos locais `item_tooltip` e `dungeons`. Os arquivos Lua examinados não eram texto UTF-8 legível. Não foram decodificados, executados ou modificados. Nos três logs de console recentes, apareceram referências a atualizações de interface, sem os exemplos de valores ou listas estruturadas pesquisados. Não se leu tráfego, memória ou dumps.
- A [leitura de memória no Windows](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-readprocessmemory) exige acesso de leitura e uma região acessível. Não foi identificado contrato autorizado que descreva os dados. O projeto não abre o processo para ler memória. A [acessibilidade via UI Automation](https://learn.microsoft.com/en-us/dotnet/framework/ui-automation/ui-automation-support-for-the-tooltip-control-type) depende de o cliente expor controles e texto. A verificação ao vivo ficou inconclusiva por erro de registro do ambiente de automação do Windows (`windows.uiAccess`, 0x80070005).
- A fonte padrão é OCR. A detecção geométrica usa as molduras douradas e as medidas das capturas fornecidas. Mudanças de escala, cores ou espaçamento podem exigir recalibração. O teste das capturas cobriu 5 implícitos, 13 modificadores de itens e 6 mods de dungeon. T7 foi exercitado com texto de teste.

### Fonte JSON opcional

A opção **JSON** lê um arquivo local gerado por um exportador autorizado independente. É um contrato do projeto. Não há indicação de que o VisionOT produza esse arquivo nativamente. A leitura de itens por JSON dispensa F1, Tesseract e screenshots. Dungeons aceita JSON para F3. Para clicar, requer OCR para validar o botão na tela. Não há troca automática de fonte durante um ciclo.

```json
{
  "kind": "item",
  "revision": 42,
  "timestamp_ms": 0,
  "implicits": [{"name": "Health", "value": 304}],
  "modifiers": [
    {"name": "Health", "value": 825, "tier": 4},
    {"name": "Health Percent", "value": 32, "tier": 6, "percent": true},
    {"name": "All Spells", "value": 8}
  ]
}
```

O exportador deve publicar o arquivo completo de forma atômica, preencher `timestamp_ms` com a hora Unix real em milissegundos e incrementar `revision` a cada novo resultado. O exemplo com zero é rejeitado deliberadamente. Limites de 3 segundos e 64 KiB. Para `kind` igual a `dungeon`, informe seis modificadores. Golden Realm, Abyss Realm, Iced Realm, Tar Realm, Thunder Realm e Boss Clone podem omitir o valor e o tier juntos. Um futuro adaptador autorizado pode implementar o mesmo contrato e ser selecionado em `GameAutomation._reader`.

## Testes

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Os testes simulam o mouse e o teclado. A validação visual com as capturas da season deve ser repetida quando mudar a interface.
