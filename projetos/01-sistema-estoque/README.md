# Sistema de Controle de Estoque

API REST para gerenciamento de produtos, controle de entradas e saídas de estoque, histórico de movimentações e relatórios.

O projeto utiliza PostgreSQL para persistência dos dados e FastAPI para disponibilizar as operações por HTTP. As alterações de estoque são registradas em conjunto com o histórico, dentro de transações no banco de dados.

## Índice

- [Funcionalidades](#funcionalidades)
- [Tecnologias](#tecnologias)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Regras de negócio e integridade](#regras-de-negócio-e-integridade)
- [Instalação e configuração](#instalação-e-configuração)
- [Executar a API](#executar-a-api)
- [Autenticação](#autenticação)
- [Documentação interativa](#documentação-interativa)
- [Referência de rotas](#referência-de-rotas)
- [Exemplos de requisições e respostas](#exemplos-de-requisições-e-respostas)
- [Filtros e paginação](#filtros-e-paginação)
- [Formato de erros](#formato-de-erros)
- [Testes](#testes)
- [Banco de dados](#banco-de-dados)
- [Limitações e observações](#limitações-e-observações)

## Funcionalidades

### Produtos
- Cadastrar, consultar, listar, atualizar e excluir produtos.
- Buscar por nome ou descrição.
- Filtrar por intervalo de estoque e preço.
- Impedir duplicidade considerando nome, descrição e preço, ignorando diferenças de caixa e espaços repetidos.
- Alterar o estoque somente por movimentações, não pela atualização cadastral.

### Movimentações
- Registrar entradas e saídas.
- Bloquear saídas superiores ao estoque disponível.
- Consultar histórico geral ou por produto.
- Filtrar por produto, tipo, nome e período.
- Registrar data/hora e saldo após cada movimentação.
- Preservar o histórico quando um produto é excluído.

### Relatórios
- Listar produtos com estoque abaixo de um limite.
- Consultar movimentações por período, com filtros e paginação.
- Apresentar totais gerais do resultado filtrado, independentemente da página exibida.
- Apresentar valor financeiro atual do estoque, entradas, saídas e saldo líquido no período.

## Tecnologias

| Tecnologia | Utilização |
|---|---|
| Python 3.13 | Linguagem da aplicação |
| FastAPI | Construção da API REST |
| PostgreSQL | Banco de dados relacional |
| Psycopg 3 | Conexão e operações SQL |
| Pydantic 2 | Validação e estrutura dos dados |
| Uvicorn | Servidor ASGI |
| HTTPX | Cliente utilizado nos testes |
| unittest | Testes automatizados |

## Estrutura do projeto

```text
01-sistema-estoque/
├── main.py
├── database.py
├── security.py
├── requirements.txt
├── .env.example
├── README.md
├── sql/
│   └── schema.sql
├── routers/
│   ├── __init__.py
│   ├── produtos.py
│   ├── movimentacoes.py
│   └── relatorios.py
├── schemas/
│   ├── __init__.py
│   ├── produto.py
│   ├── movimentacao.py
│   └── relatorio.py
└── tests/
    ├── test_operacoes.py
    ├── test_erros.py
    ├── test_integridade.py
    ├── test_postgres_integracao.py
    ├── test_relatorios.py
    └── test_seguranca.py
```

- `main.py`: inicializa a aplicação, registra as rotas e padroniza erros.
- `database.py`: configura e abre conexões com PostgreSQL.
- `security.py`: valida a chave administrativa.
- `routers/`: contém as operações HTTP.
- `schemas/`: define os formatos e validações dos dados.
- `sql/schema.sql`: cria e atualiza a estrutura do banco.
- `tests/`: reúne testes unitários e de integração.

## Regras de negócio e integridade

- O preço deve ser maior que zero.
- A quantidade em estoque nunca pode ser negativa.
- A quantidade de uma movimentação deve ser um inteiro positivo.
- Uma saída só é aceita quando existe saldo suficiente.
- Atualizar os dados cadastrais não altera a quantidade em estoque.
- Uma movimentação atualiza o saldo e grava o histórico na mesma transação.
- Se a gravação do histórico falhar, a alteração do estoque é revertida.
- Ao excluir um produto, suas movimentações permanecem no histórico; a referência ao produto passa a ser nula e o nome registrado é preservado.
- A identidade de um produto considera nome, descrição e preço.

## Instalação e configuração

### 1. Pré-requisitos

- Windows, Linux ou macOS.
- Python 3.13.
- PostgreSQL em execução.
- Git para clonar o repositório.

### 2. Obter o projeto

Clone o repositório e entre na pasta do projeto:

```powershell
git clone URL_DO_REPOSITORIO
cd portfolio/projetos/01-sistema-estoque
```

Substitua `URL_DO_REPOSITORIO` pelo endereço do repositório Git.

### 3. Criar o ambiente virtual

No Windows, usando o inicializador Python:

```powershell
py -3.13 -m venv .venv
```

Se o comando `py` não estiver disponível, utilize o comando `python` caso ele esteja configurado no PATH.

Ative o ambiente:

```powershell
.\.venv\Scripts\Activate.ps1
```

No Linux/macOS:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
```

### 4. Instalar dependências

```powershell
python -m pip install -r requirements.txt
```

### 5. Criar o banco de dados

1. Crie um banco vazio no PostgreSQL, por exemplo `sistema_estoque`.
2. Abra o pgAdmin 4 e conecte-se ao banco criado.
3. Abra o Query Tool.
4. Execute todo o conteúdo de `sql/schema.sql`.

O script cria as tabelas, restrições e índices necessários. Ele pode ser executado novamente para completar a estrutura sem apagar os registros existentes.

### 6. Configurar as variáveis de ambiente

Faça uma cópia de `.env.example` com o nome `.env`:

```powershell
Copy-Item .env.example .env
```

Edite o arquivo `.env` e informe os dados do seu PostgreSQL:

| Variável | Descrição | Exemplo |
|---|---|---|
| `DB_HOST` | Endereço do servidor | `localhost` |
| `DB_PORT` | Porta do PostgreSQL | `5432` |
| `DB_NAME` | Banco utilizado pela API | `sistema_estoque` |
| `DB_USER` | Usuário do banco | `postgres` |
| `DB_PASSWORD` | Senha do usuário | valor local |
| `API_ADMIN_TOKEN` | Chave administrativa | chave aleatória longa |

Gere uma chave administrativa:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copie o resultado para `API_ADMIN_TOKEN` no arquivo `.env`.

**Segurança:** não publique nem compartilhe o arquivo `.env`, a senha do banco ou a chave administrativa. O arquivo `.env` deve permanecer ignorado pelo Git. O arquivo `.env.example` contém apenas valores ilustrativos.

## Executar a API

Com o ambiente virtual ativado e o banco configurado:

```powershell
uvicorn main:app --reload
```

Endereços locais padrão:

- API: http://127.0.0.1:8000
- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI JSON: http://127.0.0.1:8000/openapi.json

Para encerrar o servidor, pressione `Ctrl+C` no terminal em que ele está executando.

## Autenticação

As rotas que modificam dados exigem autenticação HTTP Bearer, por meio da variável `API_ADMIN_TOKEN`.

| Operação | Autenticação |
|---|---|
| Cadastrar produto | Obrigatória |
| Atualizar produto | Obrigatória |
| Excluir produto | Obrigatória |
| Registrar entrada | Obrigatória |
| Registrar saída | Obrigatória |
| Consultar produtos | Não exigida |
| Consultar histórico | Não exigida |
| Consultar relatórios | Não exigida |

No Swagger:

1. Clique em **Authorize**.
2. Informe somente o valor da chave administrativa.
3. Confirme a autorização.

Não digite a palavra `Bearer` no campo do Swagger. A interface monta o cabeçalho:

```http
Authorization: Bearer SUA_CHAVE_ADMINISTRATIVA
```

Respostas relacionadas à autenticação:
- `401 Unauthorized`: chave ausente ou incorreta.
- `503 Service Unavailable`: chave administrativa não configurada corretamente no servidor.

Em produção, a API deve ser servida por HTTPS.

## Documentação interativa

O Swagger está disponível em `/docs`. Nele é possível consultar os parâmetros, visualizar os schemas, enviar requisições e conferir as respostas.

A especificação OpenAPI está disponível em `/openapi.json`.

## Referência de rotas

A URL base local é `http://127.0.0.1:8000`.

### Raiz

| Método | Rota | Autenticação | Resultado |
|---|---|---|---|
| GET | `/` | Não | Mensagem de disponibilidade da API |

### Produtos

| Método | Rota | Autenticação | Resultado |
|---|---|---|---|
| POST | `/produtos/` | Sim | Cadastra produto; HTTP 201 |
| GET | `/produtos/` | Não | Lista produtos; HTTP 200 |
| GET | `/produtos/{produto_id}` | Não | Consulta produto; HTTP 200 |
| PUT | `/produtos/{produto_id}` | Sim | Atualiza dados cadastrais; HTTP 200 |
| DELETE | `/produtos/{produto_id}` | Sim | Exclui produto; HTTP 204 |

**Campos para cadastro — POST `/produtos/`:**

| Campo | Tipo | Obrigatório | Regra |
|---|---|---|---|
| `nome` | texto | Sim | 1 a 150 caracteres; não pode ficar vazio |
| `descricao` | texto ou nulo | Não | Até 1.000 caracteres |
| `preco` | decimal | Sim | Maior que zero; até 2 casas decimais |
| `quantidade` | inteiro | Sim | Maior ou igual a zero |

**Campos para atualização — PUT `/produtos/{produto_id}`:**

Recebe `nome`, `descricao` e `preco`, com as mesmas regras do cadastro. A quantidade não faz parte dessa operação: utilize as rotas de movimentação para alterar o estoque.

**Filtros de GET `/produtos/`:**

| Parâmetro | Tipo | Regra |
|---|---|---|
| `limite` | inteiro | Padrão 20; mínimo 1; máximo 100 |
| `deslocamento` | inteiro | Padrão 0; mínimo 0 |
| `busca` | texto | Procura trecho no nome ou descrição; até 150 caracteres |
| `estoque_minimo` | inteiro | Maior ou igual a zero |
| `estoque_maximo` | inteiro | Maior ou igual a zero |
| `preco_minimo` | decimal | Maior que zero |
| `preco_maximo` | decimal | Maior que zero |

Os filtros podem ser combinados. Intervalos invertidos retornam HTTP 400.

### Movimentações

| Método | Rota | Autenticação | Resultado |
|---|---|---|---|
| POST | `/movimentacoes/entrada` | Sim | Registra entrada; HTTP 201 |
| POST | `/movimentacoes/saida` | Sim | Registra saída; HTTP 201 |
| GET | `/movimentacoes/` | Não | Consulta histórico geral; HTTP 200 |
| GET | `/movimentacoes/produto/{produto_id}` | Não | Consulta histórico de um produto; HTTP 200 |

**Corpo de entrada e saída:**

| Campo | Tipo | Obrigatório | Regra |
|---|---|---|---|
| `produto_id` | inteiro | Sim | Maior que zero |
| `quantidade` | inteiro | Sim | Maior que zero |

**Filtros do histórico geral — GET `/movimentacoes/`:**

| Parâmetro | Tipo | Regra |
|---|---|---|
| `limite` | inteiro | Padrão 20; mínimo 1; máximo 100 |
| `deslocamento` | inteiro | Padrão 0; mínimo 0 |
| `produto_id` | inteiro | Opcional; maior que zero |
| `tipo` | texto | `entrada` ou `saida` |
| `produto_nome` | texto | Busca parcial; até 150 caracteres |
| `data_inicio` | data | Formato `AAAA-MM-DD` |
| `data_fim` | data | Formato `AAAA-MM-DD` |

**Filtros do histórico individual — GET `/movimentacoes/produto/{produto_id}`:**

Aceita `limite`, `deslocamento`, `tipo`, `data_inicio` e `data_fim`.

As datas inicial e final são inclusivas: todo o dia informado em `data_fim` é considerado.

### Relatórios

| Método | Rota | Autenticação | Resultado |
|---|---|---|---|
| GET | `/relatorios/estoque-baixo` | Não | Produtos no limite de estoque; HTTP 200 |
| GET | `/relatorios/movimentacoes` | Não | Totais e página de movimentações; HTTP 200 |
| GET | `/relatorios/resumo` | Não | Indicadores gerais; HTTP 200 |

**GET `/relatorios/estoque-baixo`:**
- `limite`: quantidade de estoque considerada baixa; padrão 5; mínimo 0.
- `busca`: filtro opcional por trecho do nome do produto.

**GET `/relatorios/movimentacoes`:**
- Obrigatórios: `data_inicio` e `data_fim`, no formato `AAAA-MM-DD`.
- Opcionais: `tipo` (`entrada` ou `saida`), `produto_id` (maior que zero), `produto_nome` (até 150 caracteres).
- Paginação: `limite` (padrão 20; de 1 a 100) e `deslocamento` (padrão 0; mínimo 0).
- Os totais de entradas, saídas e movimentações representam todos os registros que correspondem aos filtros, não apenas os itens da página.

**GET `/relatorios/resumo`:**
- Obrigatórios: `data_inicio` e `data_fim`.
- Opcional: `limite_estoque_baixo`, padrão 5; mínimo 0.
- Os indicadores de produtos, unidades e valor do estoque representam a situação atual.
- Os totais de entrada, saída, saldo líquido e quantidade de movimentações consideram o período informado.
- O valor do estoque é calculado por `preco × quantidade` para todos os produtos.
- O saldo líquido é calculado por `total_entradas − total_saidas`.

## Exemplos de requisições e respostas

Os exemplos abaixo utilizam dados ilustrativos. Os IDs e valores retornados em uma execução real dependem do banco.

### 1. Cadastrar produto

Requisição:

```http
POST /produtos/
Authorization: Bearer SUA_CHAVE_ADMINISTRATIVA
Content-Type: application/json
```

```json
{
  "nome": "Café em pó 500g",
  "descricao": "Pacote de café torrado e moído",
  "preco": 18.90,
  "quantidade": 20
}
```

Resposta — HTTP 201:

```json
{
  "id": 1,
  "nome": "Café em pó 500g",
  "descricao": "Pacote de café torrado e moído",
  "preco": "18.90",
  "quantidade": 20
}
```

### 2. Listar e filtrar produtos

```http
GET /produtos/?busca=cafe&estoque_minimo=5&preco_maximo=30&limite=10&deslocamento=0
```

Resposta — HTTP 200:

```json
[
  {
    "id": 1,
    "nome": "Café em pó 500g",
    "descricao": "Pacote de café torrado e moído",
    "preco": "18.90",
    "quantidade": 20
  }
]
```

### 3. Atualizar dados cadastrais

```http
PUT /produtos/1
Authorization: Bearer SUA_CHAVE_ADMINISTRATIVA
Content-Type: application/json
```

```json
{
  "nome": "Café tradicional 500g",
  "descricao": "Café torrado e moído",
  "preco": 19.50
}
```

Resposta — HTTP 200: retorna o produto atualizado. A quantidade em estoque permanece inalterada.

### 4. Registrar entrada

```http
POST /movimentacoes/entrada
Authorization: Bearer SUA_CHAVE_ADMINISTRATIVA
Content-Type: application/json
```

```json
{
  "produto_id": 1,
  "quantidade": 10
}
```

Resposta — HTTP 201:

```json
{
  "id": 1,
  "produto_id": 1,
  "produto_nome": "Café em pó 500g",
  "tipo": "entrada",
  "quantidade": 10,
  "data_hora": "2026-12-01T10:30:00-03:00",
  "estoque_apos_movimentacao": 30
}
```

### 5. Registrar saída

```http
POST /movimentacoes/saida
Authorization: Bearer SUA_CHAVE_ADMINISTRATIVA
Content-Type: application/json
```

```json
{
  "produto_id": 1,
  "quantidade": 3
}
```

Resposta — HTTP 201: segue o mesmo formato da entrada, com `tipo: "saida"` e o saldo atualizado.

### 6. Consultar histórico

```http
GET /movimentacoes/?produto_id=1&tipo=entrada&data_inicio=2026-12-01&data_fim=2026-12-31
```

Resposta — HTTP 200: lista de movimentações no formato demonstrado acima.

### 7. Consultar estoque baixo

```http
GET /relatorios/estoque-baixo?limite=5
```

Resposta — HTTP 200:

```json
[
  {
    "id": 2,
    "nome": "Arroz 5kg",
    "quantidade": 3,
    "preco": "27.90"
  }
]
```

### 8. Consultar movimentações por período

```http
GET /relatorios/movimentacoes?data_inicio=2026-12-01&data_fim=2026-12-31&tipo=entrada&limite=20&deslocamento=0
```

Resposta — HTTP 200:

```json
{
  "data_inicio": "2026-12-01",
  "data_fim": "2026-12-31",
  "total_entradas": 10,
  "total_saidas": 3,
  "quantidade_movimentacoes": 4,
  "limite": 20,
  "deslocamento": 0,
  "movimentacoes": [
    {
      "id": 1,
      "produto_id": 1,
      "produto_nome": "Café em pó 500g",
      "tipo": "entrada",
      "quantidade": 10,
      "data_hora": "2026-12-01T10:30:00-03:00",
      "estoque_apos_movimentacao": 30
    }
  ]
}
```

Os valores de totais acima são ilustrativos e correspondem ao conjunto filtrado, não necessariamente à lista parcial apresentada no exemplo.

### 9. Consultar resumo

```http
GET /relatorios/resumo?data_inicio=2026-12-01&data_fim=2026-12-31&limite_estoque_baixo=5
```

Resposta — HTTP 200:

```json
{
  "total_produtos_cadastrados": 10,
  "total_unidades_em_estoque": 127,
  "produtos_com_estoque_baixo": 2,
  "limite_estoque_baixo": 5,
  "valor_total_em_estoque": "2450.70",
  "data_inicio": "2026-12-01",
  "data_fim": "2026-12-31",
  "total_entradas": 30,
  "total_saidas": 12,
  "saldo_liquido_movimentacoes": 18,
  "quantidade_movimentacoes_periodo": 8
}
```

### 10. Excluir produto

```http
DELETE /produtos/1
Authorization: Bearer SUA_CHAVE_ADMINISTRATIVA
```

Resposta — HTTP 204: sem corpo de resposta. O histórico de movimentações é preservado.

## Filtros e paginação

As listagens usam os parâmetros:
- `limite`: quantidade máxima de itens por resposta. Padrão 20; mínimo 1; máximo 100.
- `deslocamento`: número de itens ignorados antes do início da resposta. Padrão 0.

Exemplo: para consultar a segunda página com 20 itens por página, use `limite=20&deslocamento=20`.

Os filtros podem ser combinados quando disponíveis na rota. Os resultados são ordenados por identificador ou pela data/hora mais recente, conforme o recurso consultado.

## Formato de erros

As respostas de erro seguem o formato:

```json
{
  "erro": {
    "codigo": "requisicao_invalida",
    "mensagem": "Os dados enviados são inválidos. Confira os campos informados.",
    "campos": [
      {
        "campo": "body.quantidade",
        "mensagem": "Input should be greater than 0"
      }
    ]
  }
}
```

O campo `campos` aparece quando há erros de validação de entrada.

### Códigos HTTP utilizados

| HTTP | Código interno típico | Quando ocorre |
|---|---|---|
| 400 | `requisicao_invalida` | Filtros incompatíveis ou período invertido |
| 401 | `erro_http` | Chave administrativa ausente ou incorreta |
| 404 | `recurso_nao_encontrado` | Produto não encontrado |
| 409 | `conflito` | Produto duplicado ou estoque insuficiente |
| 422 | `requisicao_invalida` | Campo ausente, tipo incorreto ou valor fora das regras |
| 500 | `erro_banco_dados` ou `erro_interno` | Falha interna |
| 503 | `banco_indisponivel` | Falha de conexão ou configuração incompleta do PostgreSQL |
| 503 | `erro_http` | Chave administrativa ausente ou com menos de 32 caracteres na configuração do servidor |

Exemplos:

**HTTP 409 — estoque insuficiente**

```json
{
  "erro": {
    "codigo": "conflito",
    "mensagem": "Estoque insuficiente. Quantidade disponível: 2."
  }
}
```

**HTTP 404 — produto inexistente**

```json
{
  "erro": {
    "codigo": "recurso_nao_encontrado",
    "mensagem": "Produto não encontrado."
  }
}
```

**HTTP 401 — autenticação ausente ou inválida**

A resposta utiliza o formato padronizado de erro e inclui o cabeçalho `WWW-Authenticate: Bearer`.

**HTTP 503 — banco indisponível**

```json
{
  "erro": {
    "codigo": "banco_indisponivel",
    "mensagem": "O banco de dados está indisponível no momento. Tente novamente mais tarde."
  }
}
```

Mensagens SQL, credenciais e rastreamentos técnicos não são enviados ao cliente.

## Testes

Os testes automatizados são executados com `unittest`.

### Testes padrão

```powershell
python -m unittest discover -s tests -v
```

Essa execução verifica operações, validações, regras de negócio, segurança e relatórios. Os testes que dependem de um PostgreSQL real ficam ignorados por padrão.

### Testes de integração com PostgreSQL

Para executar os testes reais:

1. Crie um banco separado chamado `sistema_estoque_testes`.
2. Execute nele o arquivo `sql/schema.sql`.
3. Confirme que o arquivo `.env` contém as credenciais de conexão.
4. Execute no PowerShell:

```powershell
$env:RUN_POSTGRES_INTEGRATION="1"
python -m unittest discover -s tests -v
```

Os testes verificam se o banco configurado tem o nome esperado antes de executar operações. Eles utilizam o banco isolado `sistema_estoque_testes`, não o banco principal da aplicação.

Para verificar dependências:

```powershell
python -m pip check
```

## Banco de dados

O arquivo `sql/schema.sql` define duas tabelas:

### `produtos`

Armazena identificador, nome, descrição, preço e quantidade atual.

Restrições:
- Preço maior que zero.
- Quantidade maior ou igual a zero.
- Índice único funcional para impedir duplicidade de identidade.

### `movimentacoes_estoque`

Armazena identificador da movimentação, referência opcional ao produto, nome registrado do produto, tipo, quantidade movimentada, data/hora e estoque após a operação.

Relacionamento:
- `produto_id` referencia `produtos.id`.
- A exclusão do produto define `produto_id` como nulo, preservando o histórico.

Índices:
- Produtos: identidade normalizada.
- Movimentações: produto/data/ID e data/ID, para apoiar consultas do histórico.

O script de instalação pode ser executado novamente e inclui as restrições necessárias para bancos criados por versões anteriores.

## Limitações e observações

- A autenticação atual utiliza uma chave administrativa compartilhada, não contas individuais ou níveis de permissão por usuário.
- As rotas de consulta são públicas nesta versão.
- A aplicação não inclui interface gráfica própria; o Swagger é utilizado para explorar e testar a API.
- O valor financeiro do estoque utiliza o preço cadastrado atual multiplicado pela quantidade disponível; não representa custo histórico ou margem de lucro.
- Antes de disponibilizar a API publicamente, configure HTTPS, política de acesso à rede, gestão segura de segredos e monitoramento.

---

Projeto desenvolvido como parte de um portfólio de desenvolvimento de software.
