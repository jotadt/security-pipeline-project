# Secure Pipeline Project

*Versão em inglês disponível em README.md*

Uma API Flask mínima usada como terreno de testes para construir, do zero,
um pipeline de CI/CD reforçado em segurança. O projeto cobre SAST, SCA,
mitigações de Poisoned Pipeline Execution (PPE), deploy no Azure Container
Apps via OIDC Federation sem segredos armazenados, e um threat model
formal em STRIDE do próprio pipeline.

Este projeto foi construído de forma incremental, fase a fase,
documentando problemas reais de configuração encontrados pelo caminho.
Não é um pipeline polido montado de uma só vez. O registo de
troubleshooting abaixo é propositadamente parte do entregável. Depurar
problemas de integração de scanners e de cloud é tão parte desta
competência quanto escrever a configuração em si.

## Arquitetura

```
Push / PR do developer
        |
        v
[build-and-test]  instala dependencias, smoke test da aplicacao
[sast]            Semgrep, diff aware em PRs, scan baseline completo em push para main
[sca]             pip-audit, analisa o manifesto de dependencias completo
        |
        v
Gate de branch protection (todos os checks obrigatorios), merge para main
        |
        v
[deploy] (so em push para main)
        login OIDC no Azure, sem segredos armazenados
        build e push da imagem Docker para o ACR, com tag pelo commit SHA
        atualiza a Azure Container App com a nova imagem
```

Deploy ao vivo: Azure Container Apps, servido por Gunicorn atras do
ingress da propria plataforma.

## Fases Implementadas

### Fase 0, API Flask Mínima
Uma API trivial (`/health`, `/perfumes`, `/perfumes/<id>`). A aplicação em
si é propositadamente desinteressante. O pipeline à volta dela é o ponto.

### Fase 1, CI Básico
Um workflow do GitHub Actions que instala dependências e faz smoke test ao
endpoint `/health`. Sem nenhuma ferramenta de segurança ainda,
estabelecido como baseline limpo antes de empilhar qualquer coisa em cima.

### Fase 2, SAST (Semgrep)
Análise estática integrada em modo diff aware (`semgrep ci`) para pull
requests. Foi introduzido de propósito um endpoint com SQL injection,
query construída por concatenação de string em `/search`, para validar a
deteção, depois corrigido com uma query parametrizada assim que
confirmada.

### Fase 3, SCA (pip-audit)
Análise de dependências contra a base de dados OSV. Foi introduzida de
propósito uma versão desatualizada do `urllib3`, com um CVE de ReDoS
conhecido, para validar a deteção, depois atualizada juntamente com um
CVE não relacionado do Flask que o scanner também revelou.

### Fase 4, Hardening do Pipeline (Mitigação de PPE)
O workflow usa `pull_request`, não `pull_request_target`, garantindo que
PRs de forks nunca correm com os segredos ou permissões da branch base.
"Require approval for first time contributors" está ativado para
workflows de PRs de forks. Branch protection na `main` exige que todos os
jobs de CI passem antes do merge e proíbe pushes diretos. Todas as GitHub
Actions de terceiros estão fixadas a hashes de commit completos, não a
tags móveis.

### Fase 5, Deploy no Azure via OIDC Federation
Uma App Registration e um Federated Credential confiam especificamente
num repositório e branch do GitHub, de forma que nenhum client secret é
alguma vez armazenado no GitHub. O role assignment tem scope limitado ao
Resource Group do projeto, não à subscription inteira, embora continue
mais amplo do que o estritamente necessário, ver Trade-offs Conhecidos.
O deploy é feito no Azure Container Apps, não App Service, depois de uma
limitação real de quota documentada abaixo, via Azure Container Registry.
O job `deploy` só corre em `push` para `main`, depois de `build-and-test`,
`sast` e `sca` passarem todos, e marca cada imagem com o commit SHA em
vez de uma tag móvel `latest`. O servidor de produção foi trocado do
servidor de desenvolvimento do Flask, Werkzeug, para Gunicorn, removendo
um aviso real e publicamente visível de não usar em produção que estava
ativo no endpoint em produção.

### Fase 6, Threat Model STRIDE
Um threat model completo em STRIDE do próprio pipeline, não da aplicação,
do pipeline, cobrindo 8 elementos, 8 fluxos de dados, e 4 trust boundaries
desde o `git push` até à resposta da API ao utilizador público.

![Diagrama do Threat Model](docs/threat-model/threat-model-diagram.svg)

Modelo completo com análise STRIDE por trust boundary:
[threat-model.json](docs/threat-model/threat-model.json)

Gaps identificados e deixados conscientemente em aberto, registados em
Trade-offs Conhecidos abaixo:
- Branch protection não restringe donos de repositório por padrão
- A role `Contributor` do Service Principal de deploy é mais ampla do
  que o princípio de least privilege exige
- Sem timeout configurado nos jobs de CI, uma superfície de negação de
  serviço para PRs maliciosos
- Sem rate limiting a nível de aplicação no endpoint público

## Lições Aprendidas, Incidentes Reais de Troubleshooting

Estes são mantidos de propósito, erros incluídos, porque depurar
problemas de integração de scanners e de cloud é, em si, a competência
relevante a demonstrar.

**1. Falha silenciosa do scanner (Fase 2).**
A `semgrep/semgrep-action@v1`, descontinuada, fixava internamente um
motor Semgrep desatualizado que crashava
(`ValueError: invalid rule severity value: MEDIUM`) ao receber o ruleset
`p/ci` atual, mas o GitHub Actions reportava o job como bem sucedido, já
que a action não propagava o crash como exit code de falha. Corrigido
correndo a imagem Docker oficial do `semgrep/semgrep` diretamente, com
versão fixada.

**2. Falso negativo por severidade, não por deteção (Fase 2).**
Com o ruleset `p/ci` isolado, uma regra correspondente ao padrão de SQL
injection disparava mas não estava configurada como bloqueante. Ampliar
para `p/ci + p/python + p/owasp-top-ten` revelou a vulnerabilidade
através de duas regras bloqueantes independentes. Não sinalizado e
sinalizado mas não configurado para bloquear são modos de falha
diferentes. Só um deles é um verdadeiro falso negativo.

**3. Referências móveis de Actions como risco de supply chain (Fase 3).**
O próprio ruleset do Semgrep sinalizou `actions/checkout@v4` e
`actions/setup-python@v5` como referências de tag móveis, citando
compromissos reais de supply chain de outras GitHub Actions. Corrigido
fixando aos hashes de commit completos, 40 caracteres. Esta correção
teve de ser reaplicada duas vezes, uma por cada job adicionado mais tarde
ao workflow, já que a análise diff aware em pull requests não volta a
sinalizar referências não fixadas pré existentes fora do diff atual. Só
surgiram quando um `push` para `main` disparou um scan baseline completo
de todo o repositório.

**4. Ficheiro de dependências desatualizado a chegar ao CI (Fase 3).**
Uma correção ao `requirements.txt` foi comitada sem confirmar primeiro o
conteúdo real do ficheiro em disco, resultando na versão antiga e
vulnerável a continuar a ser analisada. Confirmado e corrigido
verificando `git show HEAD:requirements.txt` diretamente contra o
remoto.

**5. Limites de quota na cloud são independentes de créditos de
faturação (Fase 5).**
Uma conta Azure Free com crédito disponível substancial continuou a
falhar ao provisionar um plano App Service F1 em três regiões diferentes
(`westeurope`, `eastus`, `centralus`), todas reportando
`Current Limit (F1 App Service instances): 0`. Créditos controlam quanto
podes gastar. Quota é um limite de autorização separado, por tipo de
recurso, que pode ser zero em contas novas independentemente do saldo.
Resolvido mudando o alvo de deploy para Azure Container Apps em vez de
esperar por um pedido de aumento de quota.

**6. Formato de subject claim OIDC imutável do GitHub (Fase 5).**
A partir de 15 de julho de 2026, o GitHub passou a emitir
automaticamente tokens OIDC usando um formato de subject imutável para
repositórios novos,
`repo:<owner>@<owner_id>/<repo>@<repo_id>:ref:refs/heads/main`, em vez
do formato legado baseado em nomes. O Federated Credential no Azure,
configurado com o formato legado, rejeitava todas as tentativas de login
com `AADSTS700213: No matching federated identity record found`, mesmo
com os nomes de owner e repositório a baterem exatamente certo.
Corrigido atualizando o subject do federated credential para incluir os
IDs imutáveis de owner e repositório, que o próprio log de erro do
GitHub convenientemente incluía na assertion falhada.

## Trade-offs Conhecidos / Próximos Passos

- [ ] O role assignment do Service Principal do GitHub Actions usa
      atualmente a role nativa `Contributor`, com scope corretamente
      limitado ao Resource Group mas com permissões mais amplas do que
      o estritamente necessário, por exemplo poderia apagar o ACR ou o
      Log Analytics workspace no mesmo grupo. Uma role customizada
      limitada a ações de Container Apps e push no ACR seria a
      configuração de least privilege mais correta.
- [ ] Sem timeout configurado nos jobs de CI, deixando uma superfície
      de negação de serviço aberta para PRs maliciosos.
- [ ] Sem rate limiting a nível de aplicação no endpoint público da API.

## Correr Localmente

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Correr via Docker (equivalente a produção)

```bash
docker build -t secure-pipeline-api .
docker run -p 5000:5000 secure-pipeline-api
```