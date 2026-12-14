# ADR-002: Toda emissão de token em Functions serverless, inclusive a do funcionário

- **Status:** aceita
- **Data:** 2026-12-14

## Contexto

O enunciado pede que o cliente se autentique pelo CPF numa Function serverless. O login
do funcionário (e-mail e senha) existia na API desde a Fase 2, na rota
`POST /api/v1/auth/login`. Mantê-lo ali deixaria o sistema com dois emissores de token,
um serverless e outro dentro do cluster.

## Decisão

- Criar a Function `auth-funcionario`, exposta em `POST /auth/funcionario`, que lê o
  usuário no RDS, confere a senha com bcrypt e devolve o mesmo formato de JWT que a API
  já aceitava (`sub`, `perfil`, `exp`).
- Renomear a rota do cliente para `POST /auth/cliente`.
- **Remover o login da API.** A API passa a só validar tokens.
- O cadastro de funcionários e a geração do hash continuam na API
  (`POST /api/v1/usuarios`, só `ADMIN`). A API segue dona da tabela `usuarios`; a Function
  só lê.
- Duas Functions separadas, em vez de uma com dois caminhos: cada uma com uma única
  responsabilidade, throttling próprio e métrica própria (`tipo:cliente` ou
  `tipo:funcionario`). O código comum (conexão com o banco, emissão de token, logs) fica
  num módulo compartilhado do repositório.

## Consequências

- Um único lugar emite tokens, com o mesmo throttling (5 req/s), o mesmo padrão de log e
  a mesma métrica de tentativas.
- O authorizer e a API não mudaram: o token tem o mesmo formato de antes.
- **A regra de senha fica em dois repositórios.** A API gera o hash e a Function o
  confere. Trocar o algoritmo (por exemplo, de bcrypt para Argon2) exige mudança
  coordenada.
- Localmente, sem gateway, o desenvolvedor gera um token com `scripts/gerar_token.py`.
- As rotas de login são documentadas no Swagger da API, na seção "autenticação
  (serverless)", para quem abre o `/docs` encontrar como obter o token.

## Alternativas descartadas

- **Manter o login do funcionário na API:** menos código, mas dois emissores de token com
  regras e proteções diferentes.
- **Uma Function só para os dois logins:** misturaria duas entradas, dois públicos e duas
  regras na mesma função, e não daria para ter throttling e alarmes separados.
- **Cognito para os funcionários:** melhor para um sistema real (MFA, recuperação de
  senha), mas fora do escopo. Registrado como evolução na
  [RFC-003](../rfc/RFC-003-autenticacao.md).
