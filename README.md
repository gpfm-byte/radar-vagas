# Radar de Vagas

Você escolhe seu currículo e o programa busca vagas direto nas APIs dos portais: LinkedIn, Remotive, Himalayas, Jobicy e os quadros de vagas das empresas. Ele dá uma nota de compatibilidade a cada vaga, sugere uma pedida salarial e monta um painel onde você marca as candidaturas e acompanha seu progresso. O programa não usa IA e não precisa de conta em nenhum serviço.

- **Qualquer currículo:** PDF, DOCX ou TXT. O programa lê cargo, área, ferramentas, anos de experiência, idiomas e cidade.
- **Fontes:**
  - LinkedIn (busca pública, sem login)
  - Remotive, Himalayas e Jobicy
  - páginas de vagas de empresas no Greenhouse, Lever e Ashby
  - qualquer link que você colar em `links.txt`
- **Nota de 0 a 100**, com o motivo e as lacunas, se a vaga aceita quem mora no Brasil e qual versão do currículo enviar.
- **Pedida salarial** para as vagas que não informam salário, tirada de uma tabela de faixas de mercado com a fonte de cada faixa.
- **Painel na rede local:** abre no celular ou em outro computador da casa. Você marca "me candidatei", muda o status (Em processo, Entrevista, Proposta, Recusada) e anota datas e observações. O painel guarda tudo e mostra seu ritmo de candidaturas.
- **Planilha e CSV:** saem junto com o painel. O status que você mudar no Excel também volta para o painel.

## Windows: o programa em um arquivo .exe

1. Baixe o **`RadarDeVagas.exe`** na página [Releases](https://github.com/gpfm-byte/radar-vagas/releases/latest) deste projeto.
2. Dê dois cliques nele. Na primeira vez, o Windows pode mostrar "O Windows protegeu o computador", porque o arquivo não tem assinatura digital paga: clique em **Mais informações → Executar assim mesmo**.
3. Na janela, clique em **Escolher currículo** e selecione o arquivo. Se você tiver versões em inglês ou espanhol, selecione todas juntas: arquivos com `_EN` ou `_ES` no nome viram essas versões.
4. Se quiser, escreva os cargos que você procura, separados por vírgula. Sem isso, o programa escolhe os cargos pelo currículo.
5. Clique em **Buscar vagas**. A busca leva de 3 a 10 minutos e, no fim, o painel abre no navegador.
6. Para voltar ao painel outro dia, abra o programa e clique em **Abrir painel**. Deixe a janela aberta enquanto usa o painel.

O programa guarda tudo em `Documentos\Radar de Vagas`: o currículo, o painel, a planilha, o `config.toml` e o `salarios.toml`. O botão **Abrir pasta dos arquivos** leva até lá. Na primeira vez que o painel abrir, o Windows pergunta sobre o firewall: permita em **Redes privadas** para abrir o painel no celular, com o link com senha que aparece na janela.

## Mac e Linux (ou Windows pelo código-fonte)

1. Instale o **Python 3.11 ou mais novo**: baixe o instalador em <https://www.python.org/downloads/>, ou rode `brew install python@3.12` se você usa o Homebrew. O `python3` que vem com o Mac costuma ser antigo demais.
2. Baixe o projeto (**Code → Download ZIP**) e descompacte, por exemplo em `Documentos/radar-vagas`.
3. Abra o **Terminal** (Cmd + Espaço, digite "Terminal"). Digite `cd ` com um espaço no fim, arraste a pasta do projeto para a janela e aperte Enter.
4. Rode `bash instalar.sh`.
5. Copie seu currículo para a pasta `curriculos`. Para ter versões em outros idiomas, crie uma subpasta com seu nome e ponha todas lá dentro.
6. Rode `bash analisar.sh` e depois `bash servir.sh`. Abra <http://localhost:8765>. Na primeira vez, o Mac pergunta se o Python pode aceitar conexões: permita, para o painel abrir no celular.

Para o painel ligar sozinho quando você entrar no computador, rode `bash servir_ao_iniciar.sh` uma vez (no Mac ele usa o launchd; no Linux, o systemd). Para desfazer, use `bash parar_inicio_automatico.sh`. No Windows, os mesmos passos existem como `instalar.bat`, `analisar.bat`, `servir.bat` e `servir_ao_iniciar.bat`.

## Como sai a nota

O programa compara o anúncio com o currículo e soma pontos por critério. Os pesos ficam em `PESOS`, no arquivo `radar_vagas/avaliacao.py`:

| Critério | Efeito |
|---|---|
| Título da vaga contém um dos seus cargos | até +18 |
| A vaga é da sua área (logística, dados, suporte...) | até +14 |
| Aceita quem mora no seu país, na América Latina ou em qualquer lugar | +10 |
| Idioma exigido que você fala com fluência | +5,5 cada (até 2) |
| Idioma exigido que você não fala bem | −12 |
| Ferramenta exigida que você tem ou não tem | +3 ou −3 cada (até 4) |
| Anos de experiência pedidos acima dos seus | −5 por ano (até 4) |
| Vaga de estágio, e você ainda estuda | +10 (−11 se você não estuda) |

Uma vaga sem descrição recebe nota só pelo título, com teto de 70. Faixas: 70 ou mais é boa aposta; de 50 a 69, possível com lacunas; abaixo de 50, pouco provável.

Os pesos vieram de uma calibração: o programa reproduziu 18 notas que o Claude deu antes a vagas reais com descrição completa, com erro médio de 7 pontos. Para recalibrar com as suas próprias notas, monte um JSON com `titulo`, `local`, `descricao` e `nota` de cada vaga e rode `python calibracao/calibrar.py suas_notas.json`. O script mostra o erro antes e depois e os pesos novos.

## Como sai a pedida salarial

O arquivo `salarios.toml` guarda faixas de mercado por tipo de vaga (CLT, PJ, estágio ou remoto para empresa de fora), cada uma com a fonte. O programa escolhe a faixa pelas palavras do título e da descrição e pede 60% do caminho entre o piso e o teto (`posicao_na_faixa` no `config.toml`). Quando a vaga exige um idioma que você fala com fluência, a pedida sobe 10 pontos da faixa. Comparada com 20 pedidas que o Claude sugeriu antes, a diferença média ficou em 9%.

A tabela atual cobre logística, operações, dados, suporte, customer success, implantação, Sales Ops, estágio e projetos em ONG. Para outra área, o programa deixa a pedida em branco e avisa. Para cobrir uma área nova, acrescente uma faixa em `salarios.toml` com o piso, o teto e a fonte.

## Configuração (`config.toml`)

| Seção | O que muda |
|---|---|
| `[perfil]` | ferramentas que o currículo não cita e anos de experiência, caso a leitura automática erre |
| `[salario]` | `posicao_na_faixa`: 0 pede o piso, 1 pede o teto |
| `[busca]` | país, locais aceitos (LATAM, worldwide...), `termos_extras` com os cargos que você quer, termos que excluem a vaga (senior, lead...), idade máxima da vaga |
| `[fontes]` | liga e desliga cada fonte; empresas do Greenhouse, Lever e Ashby para acompanhar (o nome que aparece na URL do quadro de vagas) |
| `[servidor]` | porta do painel (padrão 8765) e `rede_local` (`false` deixa o painel só neste computador) |

Para acompanhar uma vaga específica de qualquer site, cole o link em `links.txt`, um por linha.

## Comandos

```
python -m radar_vagas analisar                     # todos os currículos
python -m radar_vagas analisar --curriculo maria   # só um candidato
python -m radar_vagas servir                       # painel na rede local
python -m radar_vagas candidatos                   # lista os currículos encontrados
python "Radar de Vagas.pyw"                        # a mesma janela do .exe
```

## Onde ficam os arquivos

```
saida/
  index.html                  lista de candidatos
  <candidato>/
    index.html                painel
    vagas.xlsx, vagas.csv     planilha e CSV
    acompanhamento.json       suas marcações e o histórico (faça backup deste arquivo)
    perfil.json               perfil lido do currículo
```

No .exe, essas pastas ficam em `Documentos\Radar de Vagas`. No código-fonte, as pastas `curriculos/` e `saida/` e o arquivo `links.txt` ficam **fora do Git**, porque guardam dados pessoais. Para levar seu progresso para outro computador, copie a pasta `saida/` junto.

## Como o .exe é montado

O GitHub monta o `RadarDeVagas.exe` com o PyInstaller numa máquina Windows sempre que alguém publica uma tag `v*` (arquivo `.github/workflows/exe-windows.yml`). Antes de publicar, o fluxo abre o .exe em modo de teste e confere que ele carrega tudo e cria a pasta de dados.

## Avisos

- **LinkedIn:** o programa usa a busca pública de vagas, sem login e sem a sua conta. Os termos de uso do LinkedIn proíbem coleta automatizada. Por isso, o programa faz poucas buscas, espera entre os pedidos e lê no máximo 25 descrições por execução (`linkedin_descricoes`). Quando o LinkedIn bloqueia por excesso de pedidos (erro 429), a vaga recebe nota só pelo título. O risco é um bloqueio temporário do seu IP, e a sua conta não corre risco. Se preferir, desligue com `linkedin = false`.
- **Remotive, Himalayas e Jobicy:** o painel cita cada fonte e leva ao anúncio original, como essas APIs pedem.
- **Notas e pedidas** saem de regras e de uma tabela de mercado. Confira o anúncio antes de se candidatar ou negociar.
- **Rede local:** de outro aparelho, o painel só abre com o link com senha. Mesmo assim, não compartilhe esse link: quem tiver ele vê seus currículos. Para trocar a senha, apague `saida/_senha.txt` e abra o painel de novo. Em rede pública, use `rede_local = false`.
