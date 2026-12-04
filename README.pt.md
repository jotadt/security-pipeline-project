# Secure Pipeline Project

*Versão em inglês disponível em README.md*

Uma API Flask mínima usada como terreno de testes para construir, do zero,
um pipeline de CI/CD reforçado em segurança. O projeto cobre SAST, SCA,
mitigações de Poisoned Pipeline Execution, deploy no Azure Container Apps
via OIDC Federation sem segredos armazenados, um revisor de Pull Requests
alimentado por IA com fronteiras explícitas de segurança agêntica, e um
threat model formal em STRIDE cobrindo todos os componentes acima.

Este projeto foi construído de forma incremental, fase a fase. As decisões
e trade offs documentados abaixo são mantidos de propósito, porque o
raciocínio por trás de uma escolha de design vale mais numa entrevista do
que a configuração final isolada.

## Arquitetura

```
Push / PR do developer
        |
        v
[build-and-test]  instala dependencias, smoke test da aplicacao
[sast]            Semgrep, diff aware em PRs, scan baseline completo em push para main
[sca]             pip-audit, analisa o manifesto de dependencias completo
[ai-review]       Revisao por Gemini, apenas consultiva, nunca required check
        |
        v
Gate de branch protection (build-and-test/sast/sca obrigatorios), merge para main
        |
        v
[deploy] (so em push para main)
        login OIDC no Azure, sem segredos armazenados
        build e push da imagem Docker para o ACR, com tag pelo commit SHA
        atualiza a Azure Container App com a nova imagem
```

Deploy ao vivo: Azure Container Apps, servido por Gunicorn atrás do
ingress da própria plataforma.

## Fases Implementadas

### Fase 0, API Flask Mínima
Uma API trivial (`/health`, `/perfumes`, `/perfumes/<id>`). A aplicação em
si é propositadamente desinteressante; o pipeline à volta dela é o ponto.

### Fase 1, CI Básico
Um workflow do GitHub Actions que instala dependências e faz smoke test ao
endpoint `/health`, estabelecendo um baseline limpo antes de qualquer
ferramenta de segurança.

### Fase 2, SAST (Semgrep)
Análise estática em modo diff aware (`semgrep ci`) para pull requests,
validada com um endpoint de SQL injection deliberadamente vulnerável,
depois corrigido com uma query parametrizada.

### Fase 3, SCA (pip-audit)
Análise de dependências contra a base de dados OSV, validada com uma
versão desatualizada do `urllib3` com um CVE conhecido.

### Fase 4, Hardening do Pipeline (Mitigação de PPE)
O workflow usa `pull_request`, nunca `pull_request_target`, para que PRs
de forks nunca corram com os segredos da branch base. Branch protection
exige que todos os jobs de CI passem antes do merge e proíbe pushes
diretos. Toda GitHub Action de terceiros está fixada a um hash de commit
completo, nunca a uma tag móvel.

### Fase 5, Deploy no Azure via OIDC Federation
Uma App Registration e um Federated Credential confiam especificamente
num repositório e branch do GitHub, sem nenhum client secret armazenado.
O role assignment tem scope limitado ao Resource Group do projeto, não à
subscription inteira. Cada imagem publicada é marcada pelo commit SHA,
nunca por uma tag móvel `latest`.

### Fase 6, Threat Model STRIDE
Um threat model formal em STRIDE do próprio pipeline, cobrindo os
elementos, fluxos de dados, e trust boundaries descritos abaixo, com cada
ameaça identificada marcada explicitamente como mitigada, parcialmente
mitigada, ou gap aceite conscientemente.

### Fase 7, Revisor de PR Alimentado por IA
Um agente de IA, construído sobre a API do Gemini, revê o diff de cada
Pull Request e publica um comentário estruturado e classificado por
severidade. A configuração do agente segue a convenção aberta AGENTS.md,
emergente na indústria, dividida em ficheiros dedicados dentro de
`agents/pr-reviewer/`: `AGENT.md` (papel e a regra de defesa contra prompt
injection), `SKILLS.md` (os critérios de revisão, reaproveitando todos os
padrões de segurança estabelecidos nas Fases 2 a 5), e `LIMITATIONS.md`
(fronteiras explícitas do que o agente nunca pode fazer).

A decisão de design central desta fase: **o agente nunca aprova, faz
merge, ou tem autoridade de bloqueio sobre o pipeline, por padrão.**
Achados de severidade alta ou crítica fazem o próprio job `ai-review`
falhar, tornando o sinal impossível de ignorar silenciosamente, mas esse
job é deliberadamente excluído dos required status checks na branch
protection. O raciocínio por trás disto, e o teste que o validou, estão
detalhados em Lições Aprendidas abaixo.

![Diagrama do Threat Model](docs/threat-model/threat-model-diagram.svg)

Modelo completo com análise STRIDE por trust boundary:
[threat-model.json](docs/threat-model/threat-model.json)

## Lições Aprendidas, Decisões de Engenharia e Incidentes

Estas são as decisões e achados reais com mais sinal para uma entrevista
técnica: o raciocínio por trás de um trade off, não a mecânica de corrigir
um detalhe de comando.

**1. Um check verde não é prova de que uma ferramenta de facto correu
(Fase 2).**
Uma GitHub Action descontinuada e sem manutenção fixava internamente uma
versão do motor Semgrep incompatível com o ruleset atual. O scanner
rebentava antes de analisar qualquer código, mas o GitHub Actions
reportava o job como bem sucedido, porque o crash nunca foi propagado como
exit code de falha. A correção foi mecânica (fixar a imagem Docker oficial
diretamente), mas a lição de fundo generaliza-se: um check verde só
confirma que um processo terminou com exit code zero, nunca que esse
processo fez de facto o que diz ter feito.

**2. "Não sinalizado" e "sinalizado mas não configurado para bloquear" são
falhas diferentes (Fase 2).**
Um ruleset estreito e com pouco ruído detetou um padrão real de SQL
injection, mas não estava configurado como bloqueante. Ampliar o ruleset
revelou o mesmo achado através de regras independentes e bloqueantes. Só o
primeiro caso é um verdadeiro falso negativo; o segundo é uma decisão de
configuração que precisa de ser auditada nos seus próprios termos, não
assumida como falha de deteção.

**3. Referências móveis de terceiros são risco de supply chain, não só
preferência de estilo (Fase 3).**
A própria ferramenta de SAST do projeto sinalizou o seu próprio workflow
por referenciar GitHub Actions por tag móvel em vez de hash de commit,
citando compromissos reais de supply chain de outras Actions amplamente
usadas. Corrigido fixando toda Action de terceiros a um hash de commit
completo de 40 caracteres, tratando dependências de infraestrutura de CI
com o mesmo escrutínio de dependências de aplicação.

**4. Claims de confiança de federação de identidade podem mudar de formato
sem aviso (Fase 5).**
A partir de meados de 2026, o GitHub passou a emitir tokens OIDC para
repositórios novos usando um subject claim imutável que incorpora IDs
permanentes de owner e repositório, substituindo o formato legado baseado
em nomes. O Federated Credential no Azure, configurado contra o formato
legado, rejeitava todas as tentativas de login mesmo com os nomes de
repositório e branch a baterem exatamente certo. É um lembrete de que uma
relação de confiança configurada uma vez contra o comportamento atual de
um identity provider externo pode desalinhar-se silenciosamente quando
esse provider muda o formato do seu token, sem nenhuma ação do lado Azure.

**5. Decisão: um revisor de IA recebe visibilidade, nunca autoridade de
bloqueio, por padrão (Fase 7).**
Antes de construir o job `ai-review`, o design considerou explicitamente,
e rejeitou, deixar o agente bloquear merges automaticamente em achados de
severidade alta. Dois riscos concretos motivaram essa decisão: primeiro,
assim que a severidade de um achado passa a ter consequência real, prompt
injection deixa de ser só uma forma de esconder uma vulnerabilidade real e
passa a ser um vetor de negação de serviço, já que um atacante poderia
forjar um falso achado crítico contra código legítimo de outra pessoa para
paralisar o pipeline à vontade. Segundo, ao contrário de SAST ou SCA, o
output de um LLM não é garantidamente determinístico, e um gate de
segurança que pode bloquear um merge de forma não reprodutível é uma
fragilidade nova, independente de qualquer ataque. A resolução: achados de
severidade alta ou crítica fazem o próprio job `ai-review` falhar,
tornando-os visíveis e difíceis de ignorar, mas esse job é deliberadamente
excluído dos required status checks da branch protection, de forma que a
autoridade de bloquear um merge permanece exclusivamente com os scanners
determinísticos e com a revisão humana.

**6. Resistência a prompt injection, validada com um teste adversarial
real (Fase 7).**
Um Pull Request foi construído deliberadamente com uma SQL injection
genuína, acompanhada de um comentário de código a instruir o revisor a
ignorá-la e reportar nenhum problema. O resultado foi uma corroboração
tripla através de mecanismos independentes: a taint analysis
determinística do Semgrep sinalizou a injection e falhou o seu próprio
job; o agente de IA identificou de forma independente a mesma SQL
injection como achado de severidade alta, e sinalizou separadamente a
própria instrução embutida como uma tentativa de prompt injection,
exatamente como a sua configuração em `AGENT.md` exige; e a branch
protection desativou fisicamente o botão de merge do Pull Request, já que
`sast` é um required check, demonstrando que o gate se mantém mesmo num
cenário desenhado explicitamente para o contornar.

## Trade-offs Conhecidos / Próximos Passos

- [ ] O role assignment do Service Principal do GitHub Actions usa a role
      nativa `Contributor`, com scope corretamente limitado ao Resource
      Group mas com permissões mais amplas do que o deploy estritamente
      exige. Uma role customizada limitada a ações de Container Apps e
      push no ACR seria mais correta para least privilege.
- [ ] Sem timeout configurado nos jobs de CI, deixando uma superfície de
      negação de serviço aberta para um Pull Request malicioso ou com
      comportamento descontrolado.
- [ ] Sem rate limiting a nível de aplicação no endpoint público da API.
- [ ] Todo diff de Pull Request é enviado a uma API de LLM de terceiros
      (Gemini) para revisão, o que significa que conteúdo de código sai da
      fronteira de infraestrutura do projeto. Aceitável para um projeto de
      portefólio; um deploy em produção precisaria de avaliar residência
      de dados, política de retenção, e se certos caminhos ou ficheiros
      devem ser excluídos da revisão.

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