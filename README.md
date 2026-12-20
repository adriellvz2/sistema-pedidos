# Sistema de Pedidos

[![CI](https://github.com/adriellvz2/sistema-pedidos/actions/workflows/ci.yml/badge.svg)](https://github.com/adriellvz2/sistema-pedidos/actions/workflows/ci.yml)

Mini e-commerce full-stack para gerenciar produtos e pedidos,
construído com **Python + FastAPI** como projeto de portfólio
back-end/full-stack.

O foco aqui é regra de negócio de verdade: baixa de estoque
atômica (ou o pedido inteiro entra, ou nada muda), snapshot de
preço no item do pedido e um fluxo de status que não deixa pular
etapas.

## Funcionalidades

- Catálogo público de produtos ativos, com busca por texto (`?q=`)
  e filtro por categoria (`?category=`)
- Cadastro e login com senha protegida por hash e token JWT
- Vendedor cadastra, edita e exclui os próprios produtos
  (produto de outro usuário responde `404`)
- Carrinho no frontend e finalização de pedido com vários itens
  (itens duplicados do mesmo produto são somados)
- Estoque insuficiente responde `409 Conflict` **sem baixar nada**
  e sem criar pedido parcial
- Item do pedido guarda snapshot de nome e preço unitário: mudar o
  preço depois não altera pedidos já feitos
- Fluxo de status do pedido com transições validadas e
  cancelamento restaurando o estoque
- Cada comprador enxerga apenas os próprios pedidos
- Interface web em português servida pela própria API, com valores
  em real (BRL), sem build e sem framework JS
- Endpoint de saúde (`GET /health`) e documentação interativa em
  `/docs`

## Fluxo de status do pedido

```text
pending ──► paid ──► shipped ──► delivered
   │          │
   └──────────┴──► cancelled (restaura o estoque)
```

Qualquer outra transição (pular etapa, voltar, cancelar pedido já
enviado/entregue) responde `409 Conflict`.

> **Limitação assumida da v1:** não há gateway de pagamento —
> `paid` é só a marcação do status. E quem avança/cancela o status
> é o comprador dono do pedido; papéis separados de vendedor/admin
> estão no roadmap.

## Stack

| Camada | Tecnologia |
| --- | --- |
| Linguagem | Python 3.12 |
| Framework web | FastAPI |
| Validação de dados | Pydantic |
| ORM | SQLAlchemy 2 |
| Banco de dados | PostgreSQL (Docker) ou SQLite (local/testes) |
| Autenticação | JWT (python-jose), hash de senha PBKDF2-HMAC-SHA256 |
| Frontend | HTML/CSS/JS vanilla servido pelo FastAPI |
| Testes | pytest + TestClient |
| Container | Docker + Docker Compose |
| CI | GitHub Actions (pytest a cada push/PR) |

Dinheiro é sempre `Decimal`/`Numeric(12, 2)` e trafega no JSON como
string com 2 casas (`"399.80"`), sem erro de float.

## Estrutura

```text
sistema-pedidos/
├── app/
│   ├── main.py            # aplicação, /health e frontend em /
│   ├── database.py        # SQLAlchemy, DATABASE_URL, SQLite fallback
│   ├── models.py          # User, Product, Order, OrderItem
│   ├── schemas.py         # schemas Pydantic e validações
│   ├── security.py        # JWT e hash de senha (PBKDF2 stdlib)
│   ├── routers/
│   │   ├── auth.py        # cadastro, login, perfil
│   │   ├── products.py    # catálogo público e gestão do vendedor
│   │   └── orders.py      # pedidos, estoque atômico e status
│   └── static/            # index.html, styles.css, app.js
├── tests/                 # auth, produtos e pedidos
├── .github/workflows/ci.yml
├── Dockerfile
├── docker-compose.yml     # API + Postgres 16
└── requirements.txt
```

## Como rodar

### Local (SQLite, sem Docker)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Abra <http://localhost:8000> para a loja e
<http://localhost:8000/docs> para a documentação da API.

### Com Docker (Postgres)

```bash
docker compose up --build
```

A API sobe em <http://localhost:8000>, com o Postgres gerenciado
pelo Compose (volume persistente e healthcheck). Variáveis de
exemplo estão em `.env.example` — copie para `.env` e troque os
valores; nunca commite o `.env` real.

## Endpoints

| Método | Rota | Auth | Descrição |
| --- | --- | --- | --- |
| GET | `/` | não | Interface web da loja |
| GET | `/health` | não | Saúde da API |
| POST | `/auth/register` | não | Cadastro (e-mail duplicado → `409`) |
| POST | `/auth/login` | não | Login, retorna JWT |
| GET | `/me` | sim | Perfil do usuário logado |
| GET | `/products?q=&category=` | não | Catálogo público (só ativos) |
| GET | `/products/{id}` | não | Detalhe do produto |
| GET | `/products/mine` | sim | Meus produtos, incl. inativos |
| POST | `/products` | sim | Cadastrar produto (vendedor) |
| PUT | `/products/{id}` | sim | Editar produto próprio |
| DELETE | `/products/{id}` | sim | Excluir produto próprio |
| POST | `/orders` | sim | Criar pedido e baixar estoque |
| GET | `/orders` | sim | Meus pedidos |
| GET | `/orders/{id}` | sim | Detalhe do pedido próprio |
| PATCH | `/orders/{id}/status` | sim | Avançar/cancelar status |
| POST | `/orders/{id}/cancel` | sim | Cancelar e restaurar estoque |

Exemplo de pedido:

```bash
curl -X POST http://localhost:8000/orders \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"items": [{"product_id": 1, "quantity": 2}]}'
```

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Os testes usam SQLite em memória isolado e cobrem autenticação,
catálogo e busca, dono do produto, pedido com baixa de estoque e
total conferido, estoque insuficiente sem efeitos colaterais,
produto inexistente/inativo, isolamento entre usuários, fluxo de
status válido e inválido e cancelamento restaurando o estoque.

## Próximos passos

- [x] CI no GitHub Actions rodando os testes a cada push
- [ ] Papéis de vendedor/admin separados do comprador
- [ ] Pagamento de verdade (gateway) e webhook de confirmação
- [ ] Migrations com Alembic em vez de `create_all`
- [ ] Paginação e ordenação do catálogo
- [ ] Upload de imagem do produto
- [ ] Cupom de desconto e frete
- [ ] Deploy público com HTTPS

## Licença

Projeto de estudo/portfólio. Sinta-se livre para usar como referência.
