# Radar de Vagas

Você coloca um currículo na pasta `curriculos/` e o programa busca vagas no LinkedIn e em outros portais. Ele dá uma nota de compatibilidade a cada vaga, sugere uma pedida salarial e monta um painel onde você marca as candidaturas e acompanha seu progresso.

- **Qualquer currículo:** PDF, DOCX ou TXT. Cada arquivo, ou cada subpasta, vira um candidato com o próprio radar.
- **Fontes:**
  - LinkedIn (busca pública, sem login)
  - Remotive, Himalayas e Jobicy
  - páginas de vagas de empresas no Greenhouse, Lever e Ashby
  - qualquer link que você colar em `links.txt`
- **Avaliação com o Claude:** nota de 0 a 100, motivo e lacunas, se a vaga aceita quem mora no Brasil, pedida salarial e qual versão do currículo enviar.
- **Painel na rede local:** abre no celular ou em outro computador da casa. Você marca "me candidatei", muda o status (Em processo, Entrevista, Proposta, Recusada) e anota datas e observações. O painel guarda tudo e mostra seu ritmo de candidaturas.
- **Planilha e CSV:** saem junto com o painel. O status que você mudar no Excel também volta para o painel.

## Instalação no Windows

1. Instale o **Python 3.11 ou mais novo** em <https://www.python.org/downloads/>. Na primeira tela do instalador, marque **"Add python.exe to PATH"**.
2. Baixe este projeto: botão verde **Code → Download ZIP** no GitHub. Depois descompacte, por exemplo em `Documentos\radar-vagas`.
   - Com o Git instalado, rode `git clone https://github.com/gpfm-byte/radar-vagas.git`.
3. Dê dois cliques em **`instalar.bat`**. Ele cria o ambiente e instala as dependências, em uns 2 minutos.
4. Copie seu currículo para a pasta **`curriculos`**. Para ter versões em outros idiomas, crie uma subpasta com seu nome e ponha todas lá dentro. Arquivos com `_EN` ou `_ES` no nome viram as versões em inglês e espanhol.
5. Configure o acesso ao Claude (próxima seção).
6. Dê dois cliques em **`analisar.bat`**. A primeira execução leva de 5 a 15 minutos.
7. Dê dois cliques em **`servir.bat`**. Neste computador, abra <http://localhost:8765>. No celular ou em outro computador da casa, abra o **link com senha** que aparece na janela: o navegador guarda a senha e depois o endereço sem ela também funciona. Na primeira vez, o Windows pergunta sobre o firewall: permita em **Redes privadas**.

Para o painel ligar sozinho sempre que você entrar no Windows, rode `servir_ao_iniciar.bat` uma vez. Para desfazer, use `parar_inicio_automatico.bat`.

## Instalação no Mac (e no Linux)

1. Instale o **Python 3.11 ou mais novo**: baixe o instalador para macOS em <https://www.python.org/downloads/>, ou rode `brew install python@3.12` se você usa o Homebrew. O `python3` que vem com o Mac costuma ser antigo demais.
2. Baixe o projeto (**Code → Download ZIP**) e descompacte, por exemplo em `Documentos/radar-vagas`.
3. Abra o **Terminal** (Cmd + Espaço, digite "Terminal"). Digite `cd ` com um espaço no fim, arraste a pasta do projeto para a janela e aperte Enter.
4. Rode `bash instalar.sh`.
5. Copie seu currículo para a pasta `curriculos` e configure o acesso ao Claude (próxima seção). No Mac, a CLI sai com `brew install anthropics/tap/ant`.
6. Rode `bash analisar.sh` e depois `bash servir.sh`. Abra <http://localhost:8765>. Na primeira vez, o Mac pergunta se o Python pode aceitar conexões: permita, para o painel abrir no celular.

Para o painel ligar sozinho quando você entrar no computador, rode `bash servir_ao_iniciar.sh` uma vez (no Mac ele usa o launchd; no Linux, o systemd). Para desfazer, use `bash parar_inicio_automatico.sh`.

Os comandos aceitam as mesmas opções do Windows, por exemplo `bash analisar.sh --sem-ia`.

## Acesso ao Claude

O programa usa a API do Claude, que a Anthropic cobra por uso em uma conta do **Claude Console**. Essa conta é separada da assinatura do claude.ai.

**Opção 1 (recomendada): login pelo navegador.** Instale a CLI `ant` seguindo o passo a passo de <https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart>. Depois rode:

```
ant auth login
```

Uma aba do navegador abre. Entre na sua conta do Console (ou crie uma) e aprove. Você não precisa criar nem copiar nenhuma chave.

**Opção 2: chave de API.** Crie uma chave no Console, em *API Keys*, e grave a chave numa variável de ambiente do Windows:

```
setx ANTHROPIC_API_KEY "sua-chave-aqui"
```

Feche e abra de novo o terminal depois do `setx`. No Mac, acrescente a linha `export ANTHROPIC_API_KEY="sua-chave-aqui"` ao arquivo `~/.zshrc` e abra um Terminal novo.

> **Se você usa o Claude Code no mesmo computador:** quando ele avisar que o `/login` dele vai expirar ou expirou, rode `/login` antes de continuar. Sem isso, o Claude Code pode passar a usar o login do `ant` sem perguntar, e aí a conversa vai para a organização do Console, que paga a conta.

**Sem acesso ao Claude?** Rode `analisar.bat --sem-ia`. Nesse modo o programa dá a nota por palavra-chave e não sugere pedida salarial. Antes, preencha `termos_extras` no `config.toml` com os cargos que você procura, por exemplo `["analista de dados", "operations analyst"]`.

### Quanto custa

O programa usa o modelo `claude-opus-5-5` com esforço `medium`. Cada execução lê o currículo uma vez e avalia até 60 vagas novas, em lotes de 8. O programa guarda o perfil e as avaliações, então uma vaga avaliada não volta para a IA na execução seguinte. Uma execução costuma custar alguns décimos de dólar. Para gastar menos, troque o `modelo` em `config.toml` por `claude-sonnet-5-5` ou `claude-haiku-5-5`, ou baixe `max_vagas_analisadas`.

O programa liga o **fallback automático** da API (`fallbacks = "default"`). Se o modelo principal recusar um pedido por política de segurança, o servidor da Anthropic repete o pedido em outro modelo.

## Configuração (`config.toml`)

| Seção | O que muda |
|---|---|
| `[ia]` | modelo, esforço, vagas por lote e o limite de vagas avaliadas por execução |
| `[busca]` | país, locais aceitos (LATAM, worldwide...), termos extras, termos que excluem a vaga (senior, lead...), idade máxima da vaga |
| `[fontes]` | liga e desliga cada fonte; empresas do Greenhouse, Lever e Ashby para acompanhar (o nome que aparece na URL do quadro de vagas) |
| `[servidor]` | porta do painel (padrão 8765) e `rede_local` (`false` deixa o painel só neste computador) |

Para acompanhar uma vaga específica de qualquer site, cole o link em `links.txt`, um por linha.

## Comandos

```
python -m radar_vagas analisar                     # todos os currículos
python -m radar_vagas analisar --curriculo maria   # só um candidato
python -m radar_vagas analisar --sem-ia            # sem o Claude
python -m radar_vagas servir                       # painel na rede local
python -m radar_vagas candidatos                   # lista os currículos encontrados
```

## Onde ficam os arquivos

```
saida/
  index.html                  lista de candidatos
  <candidato>/
    index.html                painel
    vagas.xlsx, vagas.csv     planilha e CSV
    acompanhamento.json       suas marcações e o histórico (faça backup deste arquivo)
    perfil.json               perfil extraído do currículo
    avaliacoes.json           avaliações guardadas da IA
```

As pastas `curriculos/` e `saida/` e o arquivo `links.txt` ficam **fora do Git**, porque guardam dados pessoais. Para levar seu progresso para outro computador, copie a pasta `saida/` junto.

## Avisos

- **LinkedIn:** o programa usa a busca pública de vagas, sem login e sem a sua conta. Os termos de uso do LinkedIn proíbem coleta automatizada. Por isso, o programa faz poucas buscas, espera entre os pedidos e lê no máximo 25 descrições por execução (`linkedin_descricoes`). Quando o LinkedIn bloqueia por excesso de pedidos (erro 429), a vaga recebe nota só pelo título. O risco é um bloqueio temporário do seu IP, e a sua conta não corre risco. Se preferir, desligue com `linkedin = false`.
- **Remotive, Himalayas e Jobicy:** o painel cita cada fonte e leva ao anúncio original, como essas APIs pedem.
- **Notas e pedidas salariais** são estimativas da IA. Confira o anúncio antes de se candidatar ou negociar.
- **Rede local:** de outro aparelho, o painel só abre com o link com senha. Mesmo assim, não compartilhe esse link: quem tiver ele vê seus currículos. Para trocar a senha, apague `saida/_senha.txt` e rode `servir.bat` de novo. Em rede pública, use `rede_local = false`.
