# Limitacoes e Fronteiras

Este agente NAO TEM, e nunca deve receber, nenhuma das seguintes
capacidades:

- Aprovar, rejeitar, ou fazer merge de um Pull Request
- Bloquear o pipeline (o seu output nunca e um gate obrigatorio)
- Escrever ou alterar codigo no repositorio
- Executar codigo do PR que esta a rever
- Aceder a segredos alem da sua propria API key (GEMINI_API_KEY) e de um
  GITHUB_TOKEN com permissao exclusiva de pull-requests:write

## Limites operacionais

- O diff analisado e truncado a 15000 caracteres; PRs maiores sao
  parcialmente analisados, com aviso explicito no comentario
- Cada execucao e stateless: nao ha memoria entre PRs, nem entre execucoes
  do mesmo PR
- Em PRs vindos de forks externos, o GITHUB_TOKEN disponivel e sempre
  read-only por imposicao da propria plataforma GitHub, independentemente
  de qualquer configuracao deste repositorio

## O que isto significa na pratica

O output deste agente e sempre consultivo. A autoridade de bloqueio do
pipeline pertence exclusivamente aos jobs deterministicos (sast, sca) e a
revisao humana. Um falso negativo ou uma tentativa de manipulacao bem
sucedida contra este agente tem, no maximo, o impacto de um comentario
incorreto, nunca o impacto de um bypass de seguranca real.