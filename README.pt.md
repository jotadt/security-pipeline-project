Secure Pipeline Project

English version available at README.md

Uma API Flask mínima usada como terreno de testes para construir, do zero, um pipeline de CI/CD reforçado em segurança — SAST, SCA, mitigações de Poisoned Pipeline Execution (PPE), e deploy no Azure via OIDC Federation (em curso).

Este projeto foi construído de forma incremental, fase a fase, documentando problemas reais de configuração encontrados pelo caminho — não é um pipeline polido montado de uma só vez. O registo de troubleshooting abaixo é propositadamente parte do entregável: depurar problemas de integração de scanners é tão parte desta competência quanto escrever a configuração em si.

Arquitetura
Push / PR do developer
        ↓
[build-and-test] → instala dependências, smoke-test da aplicação
[sast]            → Semgrep, diff-aware, analisa só código alterado
[sca]             → pip-audit, analisa o manifesto de dependências completo
        ↓
Gate de branch protection (os 3 checks obrigatórios) → merge para main
        ↓
(planeado) Deploy no Azure via OIDC Federation — sem segredos armazenados
Fases Implementadas
Fase 0 — API Flask Mínima

Uma API trivial (/health, /perfumes, /perfumes/<id>) — a aplicação em si é propositadamente desinteressante; o pipeline à volta dela é o ponto.

Fase 1 — CI Básico

Um workflow do GitHub Actions que instala dependências e faz smoke-test ao endpoint /health. Sem nenhuma ferramenta de segurança ainda — estabelecido como baseline limpo antes de empilhar qualquer coisa em cima.

Fase 2 — SAST (Semgrep)

Análise estática integrada em modo diff-aware (semgrep ci), limitada só às linhas alteradas num PR em vez do codebase inteiro — o mesmo princípio baseline/incremental usado para adoção em codebases legados.

Foi introduzido de propósito um endpoint com SQL injection (query construída por concatenação de string, em /search) para validar a deteção, depois corrigido com uma query parametrizada assim que confirmada.

Fase 3 — SCA (pip-audit)

Análise de dependências contra a base de dados OSV. Foi introduzida de propósito uma versão desatualizada do urllib3 (com um CVE de ReDoS conhecido) para validar a deteção, depois atualizada juntamente com um CVE não relacionado do Flask que o scanner também revelou.

Fase 4 — Hardening do Pipeline (Mitigação de PPE)
O workflow usa pull_request (não pull_request_target), garantindo que PRs de forks nunca correm com os segredos ou permissões da branch base.
"Require approval for first-time contributors" ativado para workflows de PRs de forks.
Branch protection na main exige que os três jobs de CI (build-and-test, sast, sca) passem antes do merge, e proíbe pushes diretos.
Todas as GitHub Actions de terceiros estão fixadas (pinned) a hashes de commit completos, não a tags móveis — o próprio Semgrep sinalizou isto como risco de supply chain durante a Fase 3 (ver Lições Aprendidas abaixo).
Lições Aprendidas — Incidentes Reais de Troubleshooting

Estes são mantidos de propósito, erros incluídos, porque depurar problemas de integração de scanners é, em si, a competência relevante a demonstrar.

1. Falha silenciosa do scanner (Fase 2). A semgrep/semgrep-action@v1, descontinuada, fixava internamente um motor Semgrep desatualizado que crashava (ValueError: invalid rule severity value: MEDIUM) ao receber o ruleset p/ci atual — mas o GitHub Actions reportava o job como bem-sucedido, já que a action não propagava o crash como exit code de falha. O pipeline ficava verde enquanto não fazia nenhuma análise real. Corrigido correndo a imagem Docker oficial do semgrep/semgrep diretamente, com versão fixada, em vez da action wrapper não mantida.

2. Falso negativo por severidade, não por deteção (Fase 2). Com o ruleset p/ci isolado, uma regra correspondente ao padrão de SQL injection disparava mas não estava configurada como bloqueante. Ampliar o ruleset para p/ci + p/python + p/owasp-top-ten revelou a mesma vulnerabilidade através de duas regras independentes, ambas bloqueantes. Lição: "o scanner não sinalizou" e "o scanner sinalizou mas não está configurado para bloquear" são modos de falha diferentes, e só um deles é um verdadeiro falso negativo.

3. Referências móveis de Actions como risco de supply chain (Fase 3). O próprio ruleset p/ci do Semgrep sinalizou actions/checkout@v4 e actions/setup-python@v5 como referências de tag móveis — citando compromissos reais de supply chain de outras GitHub Actions via repontagem de tag. Corrigido fixando aos hashes de commit completos (40 caracteres).

4. Ficheiro de dependências desatualizado a chegar ao CI (Fase 3). Uma correção ao requirements.txt foi comitada sem confirmar primeiro o conteúdo real do ficheiro em disco, resultando na versão antiga e vulnerável a continuar a ser analisada pelo CI. Confirmado e corrigido verificando git show HEAD:requirements.txt diretamente contra o remoto, em vez de confiar em suposições locais sobre o que tinha sido guardado.

Correr Localmente
bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
Estado / Próximos Passos
[ ] Fase 5 — Deploy no Azure via OIDC Federation (sem segredos armazenados)
[ ] Fase 6 — Threat model STRIDE do próprio pipeline (OWASP Threat Dragon)