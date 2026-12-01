# Portfólio de Projetos

Repositório de projetos práticos de desenvolvimento de software, APIs, banco de dados e automação.

Os projetos são organizados em pastas independentes. Cada README de projeto apresenta seu objetivo, tecnologias, funcionalidades, instalação, execução e exemplos de uso.

## Projetos

### 01 — Sistema de Controle de Estoque

API REST para cadastro e consulta de produtos, controle de entradas e saídas, histórico de movimentações e relatórios de estoque.

**Tecnologias:** Python 3.13, FastAPI, PostgreSQL, Psycopg e Pydantic.

**O que demonstra:**
- Desenvolvimento de API REST com operações CRUD.
- Modelagem relacional e integridade de dados no PostgreSQL.
- Controle transacional de estoque e histórico de movimentações.
- Validação de dados, paginação, filtros e relatórios.
- Autenticação para operações administrativas.
- Testes automatizados e testes de integração com PostgreSQL.

**Documentação:** [Acessar README, instalação, rotas e exemplos da API](projetos/01-sistema-estoque/README.md).

---

## Organização do repositório

```text
portfolio/
├── README.md
└── projetos/
    └── 01-sistema-estoque/
        ├── README.md
        ├── main.py
        ├── database.py
        ├── security.py
        ├── routers/
        ├── schemas/
        ├── sql/
        └── tests/
```

Novos projetos serão adicionados nesta página conforme forem desenvolvidos.
