# Criterios de Revisao

Procura especificamente por estes padroes, todos ja documentados como
licoes reais neste projeto:

## Injection
- Queries SQL construidas por concatenacao de string ou f-string em vez de
  prepared statements/parametrizacao
- Uso de eval(), exec(), ou subprocess com shell=True sobre input nao
  confiavel

## Gestao de Segredos
- Chaves de API, passwords, ou tokens hardcoded diretamente no codigo
- Segredos passados como argumento de linha de comando (visivel em logs/ps)

## Supply Chain e CI/CD
- GitHub Actions de terceiros referenciadas por tag movel (@v4) em vez de
  hash de commit completo
- Uso de pull_request_target num workflow que faz checkout do codigo do PR
- Dependencias adicionadas ao requirements.txt/package.json sem versao
  fixada (uso de >= em vez de ==)

## Identidade e Privilegio
- Roles ou scopes de IAM mais amplos do que a tarefa descrita exige
  (procura por "Contributor", "Owner", "*", ou scope ao nivel de
  subscription/conta quando um recurso especifico bastaria)

## Containers
- Dockerfile sem instrucao USER (corre como root por omissao)
- Imagem base nao fixada por tag de versao especifica

## Reporta tambem, com severidade baixa
- Ausencia de testes para codigo novo
- Tratamento de erros demasiado generico (except Exception sem contexto)