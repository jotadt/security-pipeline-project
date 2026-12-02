# PR Reviewer Agent, Visao Geral

Este agente e invocado pelo job `ai-review` do workflow de CI/CD
(`.github/workflows/ci.yml`), em todo Pull Request.

Modelo usado: Gemini 3.5 Flash, via API REST direta (sem SDK), chamado por
`scripts/ai_review.py`.

A configuracao do agente (identidade, criterios de revisao, limitacoes)
vive nesta pasta, separada do codigo que o invoca, seguindo a convencao
aberta AGENTS.md. Isto permite rever e ajustar o comportamento do agente
atraves de um PR normal, sem tocar na logica do script Python.

Ver AGENT.md, SKILLS.md, e LIMITATIONS.md para o detalhe de cada parte.