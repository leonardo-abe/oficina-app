# ADR-001: Um único API Gateway, com Lambda authorizer e revalidação na API

- **Status:** aceita
- **Data:** 2026-12-13

## Contexto

O sistema tem dois tipos de rota: as de login, atendidas por Functions, e as de negócio
(`/api/...`), atendidas pela API no EKS. As rotas de negócio precisam ser protegidas no
gateway, antes de chegar ao cluster.

## Decisão

- **Um único API Gateway (HTTP API) por ambiente** atende as duas coisas:
  - `POST /auth/cliente` e `POST /auth/funcionario` vão para as Functions de login;
  - `/api/{proxy+}` vai para a API, pelo VPC Link (ver [ADR-005](ADR-005-nlb-interno-com-vpc-link.md));
  - `/health`, `/docs` e `/openapi.json` ficam públicas, também encaminhadas à API.
- Todas as rotas `/api/...` passam por um **Lambda authorizer** (REQUEST, payload 2.0,
  resposta simples, cache de 5 minutos por cabeçalho `Authorization`).
- **A API valida o token de novo** e aplica a autorização por perfil e por dono da OS.

## Consequências

- O cliente e o front usam uma URL só. O token emitido em `/auth/...` vale nas rotas
  `/api/...` do mesmo endereço.
- A autenticação fica num lugar só, com throttling e logs de acesso centralizados.
- O Swagger da API, aberto pelo gateway, documenta e testa também as rotas de login
  (ver [ADR-002](ADR-002-login-100-serverless.md)).
- Custo: a primeira requisição com um token novo paga a invocação do authorizer. O cache
  de 5 minutos dilui esse custo. Um token revogado continua aceito no gateway por até 5
  minutos, mas a API valida a expiração de novo.

## Alternativas descartadas

- **Dois gateways (um para login, outro para a API):** dois endereços para o cliente e a
  configuração de autenticação duplicada, sem ganho, porque são o mesmo produto.
- **Authorizer JWT nativo do gateway:** exige um emissor OIDC com chave pública (JWKS),
  incompatível com HS256 e segredo compartilhado.
- **Sem revalidação na API:** a API passaria a confiar em qualquer requisição que chegasse
  pela rede. A dupla validação custa microssegundos.
