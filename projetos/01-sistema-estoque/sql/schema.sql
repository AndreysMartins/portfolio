-- ==================================================
-- ESTRUTURA DO BANCO DE DADOS
-- Sistema de Controle de Estoque
-- ==================================================
-- Execute este script no banco PostgreSQL que será usado
-- pela aplicação. Ele cria tabelas, regras e índices.
--
-- O script pode ser executado novamente sem apagar dados.
-- Também completa as duas restrições de produtos em bancos
-- criados por versões anteriores deste arquivo.

-- ==================================================
-- 1. TABELA DE PRODUTOS
-- ==================================================

CREATE TABLE IF NOT EXISTS produtos (
    id SERIAL PRIMARY KEY,
    nome VARCHAR(150) NOT NULL,
    descricao TEXT,
    preco NUMERIC(10, 2) NOT NULL,
    quantidade INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT ck_produtos_preco_positivo CHECK (preco > 0),
    CONSTRAINT ck_produtos_quantidade_nao_negativa CHECK (quantidade >= 0)
);

-- Migração segura para bancos antigos. Se a restrição equivalente
-- já existir com outro nome, ela é reaproveitada sem duplicação.

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'public.produtos'::regclass
          AND contype = 'c'
          AND pg_get_expr(conbin, conrelid) LIKE '%preco >%'
    ) THEN
        ALTER TABLE public.produtos
            ADD CONSTRAINT ck_produtos_preco_positivo CHECK (preco > 0);
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'public.produtos'::regclass
          AND contype = 'c'
          AND pg_get_expr(conbin, conrelid) LIKE '%quantidade >=%'
    ) THEN
        ALTER TABLE public.produtos
            ADD CONSTRAINT ck_produtos_quantidade_nao_negativa
            CHECK (quantidade >= 0);
    END IF;
END
$$;

-- Impede produtos com o mesmo nome, descrição e preço.
-- Espaços repetidos e diferenças entre maiúsculas/minúsculas
-- são ignorados. A quantidade não faz parte da identidade.

CREATE UNIQUE INDEX IF NOT EXISTS uq_produtos_identidade
ON produtos (
    regexp_replace(lower(btrim(nome)), '\\s+', ' ', 'g'),
    regexp_replace(lower(btrim(COALESCE(descricao, ''))), '\\s+', ' ', 'g'),
    preco
);

-- ==================================================
-- 2. TABELA DE MOVIMENTAÇÕES
-- ==================================================
-- O nome do produto fica registrado no histórico mesmo
-- se o cadastro do produto for removido posteriormente.

CREATE TABLE IF NOT EXISTS movimentacoes_estoque (
    id BIGSERIAL PRIMARY KEY,
    produto_id INTEGER REFERENCES produtos(id) ON DELETE SET NULL,
    produto_nome VARCHAR(150) NOT NULL,
    tipo VARCHAR(10) NOT NULL CHECK (tipo IN ('entrada', 'saida')),
    quantidade INTEGER NOT NULL CHECK (quantidade > 0),
    data_hora TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    estoque_apos_movimentacao INTEGER NOT NULL
        CHECK (estoque_apos_movimentacao >= 0)
);

-- Acelera a busca do histórico filtrado por produto e data.
-- O ID continua sendo usado pela API como critério de desempate.

CREATE INDEX IF NOT EXISTS idx_movimentacoes_produto_data_id
ON movimentacoes_estoque (produto_id, data_hora DESC, id DESC);

-- Remove o índice anterior, que não incluía o ID usado no desempate.
-- A criação do novo índice acontece antes da remoção do antigo.

DROP INDEX IF EXISTS idx_movimentacoes_produto_data;

-- Atende à listagem geral do histórico e aos relatórios por período,
-- mantendo a mesma ordenação usada pela API.

CREATE INDEX IF NOT EXISTS idx_movimentacoes_data_id
ON movimentacoes_estoque (data_hora DESC, id DESC);
