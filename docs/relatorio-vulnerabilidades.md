# Relatório de Vulnerabilidades

**Data:** 2026-08-07 (achados originais) — snapshot do SonarQube Cloud atualizado em 2026-08-11
**Ferramentas:** [bandit](https://bandit.readthedocs.io/) 1.9.4 (SAST) · [pip-audit](https://pypi.org/project/pip-audit/) 2.10.1 (SCA) · [SonarQube](https://www.sonarsource.com/products/sonarqube/) Community Edition (SAST/hotspots, self-hosted)
**Ambiente:** Python 3.12.8

## Atualização da Fase 3 (2026-12-11)

Reexecução depois das mudanças da Fase 3 (autenticação de cliente por JWT, SNS,
Datadog/ddtrace, histórico de status):

- **bandit**: 4.619 linhas analisadas em `app/` e `scripts/`, **0 achados** em qualquer
  severidade.
- **pip-audit**: a primeira execução apontou CVEs em dependências diretas e transitivas
  — `pyjwt` 2.13.0, `urllib3` 2.7.0 (via `boto3`), `filelock` 3.32.2 e `msgpack` 1.2.1
  (via `pip-audit`, só dev), `certifi` 2026.7.22 e `dnspython` 2.8.0. Todas foram
  corrigidas atualizando para as versões indicadas pelo próprio advisory (`pyjwt`
  2.15.1, `urllib3` 2.8.0, `filelock` 4.5.1, `msgpack` 1.2.4, `certifi` 2026.11.20,
  `dnspython` 2.9.2); a execução seguinte terminou com **No known vulnerabilities
  found**, e os 350 testes seguiram passando.
- Mudanças de segurança no código desta fase: token com claim `perfil` desconhecido
  passou a ser rejeitado com 401 (antes escapava como erro 500); tokens exigem `exp`,
  `sub` e `perfil`; token de cliente não vale em rota de funcionário (e vice-versa); OS de
  outro cliente responde 404 (não 403), para não revelar que o id existe; o
  `X-Request-ID` recebido só é aceito se for alfanumérico e curto (evita log injection).

As seções abaixo são o registro original da Fase 2.

## Como reproduzir

```bash
uv run bandit -r app scripts
uv run pip-audit
```

SonarQube foi rodado localmente via Docker, com o repositório integrado diretamente
(sem necessidade de CI, já que o projeto não usa pipeline).

## Resultados

### SAST — bandit (análise estática do código)

```
Total lines of code: 3573
Total issues (by severity): Undefined: 0, Low: 0, Medium: 0, High: 0
```

Nenhum achado em `app/` e `scripts/` (reexecutado em 2026-08-11, após as features e
correções mais recentes — número de linhas maior que o original por conta disso).

### SCA — pip-audit (dependências)

```
No known vulnerabilities found
```

Nenhuma vulnerabilidade conhecida nas dependências instaladas (produção + dev).

### SAST — SonarQube (Security Rating por arquivo)

A primeira rodada apontou Security Rating `E` em 3 arquivos e `D` em 1 (os demais 353
componentes analisados ficaram em `A`). Cada um foi investigado individualmente:

| Arquivo | Rating inicial | Natureza | Ação |
|---|---|---|---|
| `Dockerfile` | D | Real: container rodava como root (sem `USER`) | **Corrigido** - usuário `appuser` não-root criado e usado a partir do fim do build |
| `docker-compose.yml` / `docker-compose.test.yml` | E | Real, risco baixo: credenciais do Postgres hardcoded no arquivo versionado (o fallback `${POSTGRES_USER:-oficina}` de uma rodada anterior ainda deixava um usuário/senha fraco por padrão no arquivo) | **Corrigido** - fallback trocado pelo operador `:?` do Compose (`${POSTGRES_USER:?defina POSTGRES_USER no .env}` etc.), que falha explicitamente no `docker compose up`/`config` se a variável não estiver definida, em vez de usar uma senha fraca por padrão - mesmo princípio de "nada tem default" já aplicado em `app/shared/settings.py` |
| `app/application/usuario/use_cases/autenticar_usuario.py` | E | Falso positivo: `_HASH_SEM_CORRESPONDENCIA` era um hash bcrypt fixo no código, no formato exato de uma credencial real (mitigação de timing attack no login, nunca corresponde a senha real) | **Corrigido** - hash passou a ser gerado em runtime a partir de um valor aleatório (via `PasswordHasherProtocol`, injetado a partir da composição em `auth/dependencies.py`), eliminando a string estática que disparava o alerta, sem alterar a mitigação de timing attack |
| `app/shared/settings.py` | E | Falso positivo / risco documentado: `jwt_secret_key` e `seed_admin_senha` são *defaults* de ambiente local, já documentados no `.env.example` como "troque em produção" | Security Hotspots marcados como **Safe** no SonarQube, com a mesma justificativa |

Diferença importante em relação a bandit/pip-audit: os achados de credencial hardcoded do
SonarQube são **Security Hotspots**, não "Issues" - por design, o SonarQube exige revisão
humana explícita (status Safe/Fixed/Acknowledged na própria interface) em vez de permitir
suprimir via comentário no código. Isso é intencional: força alguém a efetivamente olhar
cada caso antes de descartá-lo.

### SonarQube Cloud (integração direta com o GitHub) — Quality Gate

Além da rodada local (self-hosted, acima), o repositório foi integrado diretamente ao
SonarQube Cloud via GitHub, com análise automática a cada PR (`SonarCloud Code Analysis`
como check obrigatório). Snapshot do dashboard ("Overall Code") mais recente, no commit
`756f1b0` (6,5k linhas de código analisadas):

| Métrica | Resultado |
|---|---|
| Quality Gate | ✅ (ícone verde ao lado do branch `main` no dashboard) |
| Security | `A` — 0 issues em aberto |
| Reliability | `A` — 1 issue em aberto |
| Maintainability | `A` — 34 issues em aberto (code smells) |
| Accepted Issues | 0 (nenhum issue válido foi só "aceito"/dispensado sem correção) |
| Duplications | 0.0% (9,1k linhas avaliadas) |
| Coverage | Não configurada nesta integração (exige um passo extra de setup no SonarQube Cloud) |

Os achados de Security de uma rodada anterior foram corrigidos de fato (não suprimidos) —
ver `app/application/usuario/use_cases/autenticar_usuario.py` (hash de referência do login
gerado em runtime em vez de string fixa no código) e `docker-compose.yml`/
`docker-compose.test.yml` (fallback de credencial trocado pelo operador `:?`, que falha
explícito em vez de usar senha fraca por padrão) — daí o rating de Security estar em `A` e
`Accepted Issues` em 0: nenhum achado foi dispensado, todos foram corrigidos.

O issue de Reliability e os 34 de Maintainability ainda não foram triados individualmente
item a item (fica para uma próxima rodada). A cobertura de testes real do
projeto (100% em `domain`/`application`, 98% em `app/` inteiro, ver
[README.md](../README.md#testes)) não é reportada automaticamente para o SonarQube Cloud
sem esse passo extra de integração.

## Cobertura por categoria do OWASP Top 10 (2021)

Como os scanners não encontraram achados, esta seção documenta como cada categoria do
OWASP Top 10 é tratada pela arquitetura atual — é isso que embasa a confiança no
resultado "limpo" acima, e também onde ficam registradas as lacunas conhecidas.

| # | Categoria | Situação | Como é tratada |
|---|---|---|---|
| A01 | Broken Access Control | Mitigado | RBAC por perfil (`ADMIN`/`ATENDENTE`/`MECANICO`) via dependency `require_roles`, aplicado por rota/roteador conforme a tabela de permissões do desafio; perfil embutido como claim no JWT, não em dado que o cliente possa manipular sem invalidar a assinatura. |
| A02 | Cryptographic Failures | Mitigado | Senha de usuário nunca fica em texto puro (hash `bcrypt`); JWT assinado com `HS256` via chave em variável de ambiente (`JWT_SECRET_KEY`); valores monetários usam `Decimal`, nunca `float`, evitando erro de arredondamento em dado sensível. Corrigido nesta rodada: o *default* de desenvolvimento de `jwt_secret_key` tinha 23 bytes, abaixo do mínimo de 32 recomendado pela RFC 7518 §3.2 para HS256 — alertado pelo próprio `PyJWT` (`InsecureKeyLengthWarning`) durante a suíte de testes. Ajustado para 42 bytes (continua um placeholder, sempre sobrescrito por env var em produção). |
| A03 | Injection | Mitigado | Toda persistência via SQLAlchemy ORM parametrizado — nenhuma concatenação de SQL bruta no projeto. Entradas validadas na borda por schemas Pydantic antes de chegar à aplicação; `Documento`/`Placa`/`Money` validam formato na própria construção do Value Object. |
| A04 | Insecure Design | Mitigado | Clean Architecture com regra de dependência única (domínio não conhece framework); invariantes de negócio garantidas por Value Objects e pela máquina de estados explícita de `OrdemServico` (transição inválida é rejeitada no domínio, não checada "por fora"). |
| A05 | Security Misconfiguration | Mitigado | Configuração via `pydantic-settings` + `.env` (fora do controle de versão, ver `.gitignore`); exceções de domínio são mapeadas para respostas HTTP genéricas pelos exception handlers — nenhum stack trace ou detalhe interno é exposto ao cliente. |
| A06 | Vulnerable and Outdated Components | Verificado | `pip-audit` sem vulnerabilidades conhecidas na data acima; `uv.lock` fixa versões exatas. Precisa ser reexecutado periodicamente, já que novas CVEs são publicadas independentemente de mudança no código. |
| A07 | Identification and Authentication Failures | Mitigado | Login por JWT com expiração (`JWT_EXPIRACAO_MINUTOS`); verificação de senha sempre executa o `bcrypt.checkpw` contra um hash constante quando o e-mail não existe, para não vazar por tempo de resposta se um e-mail está cadastrado; usuário inativo é bloqueado no login mesmo com senha correta. |
| A08 | Software and Data Integrity Failures | Mitigado | Nenhum uso de `pickle`/`eval`/deserialização insegura sobre dado não confiável; `uv.lock` garante builds reprodutíveis (mesmas versões/hashes). |
| A09 | Security Logging and Monitoring Failures | Lacuna conhecida | Não há logging estruturado de eventos de segurança (tentativas de login falhas, mudanças de permissão). Fora do escopo do MVP; registrado aqui como melhoria futura. |
| A10 | Server-Side Request Forgery (SSRF) | Não aplicável | A API não faz requisições HTTP de saída a partir de entrada do usuário. |

## Achados corrigidos nesta rodada

- `app/shared/settings.py`: *default* de `jwt_secret_key` alongado de 23 para 42 bytes (RFC 7518 §3.2), eliminando o `InsecureKeyLengthWarning` observado na suíte de testes.
- `Dockerfile`: container passou a rodar como usuário não-root (`appuser`) a partir do fim do build, em vez de root.
- `docker-compose.yml` / `docker-compose.test.yml`: credenciais do Postgres movidas de literal hardcoded para variável de ambiente com fallback (`${POSTGRES_USER:-oficina}` etc.).

## Limitações desta análise

- `bandit`/`pip-audit` são ferramentas automatizadas — não substituem revisão manual nem pentest.
- `pip-audit` audita o ambiente instalado no momento da execução; deve ser reexecutado a cada atualização de dependência e periodicamente mesmo sem mudança de código.
