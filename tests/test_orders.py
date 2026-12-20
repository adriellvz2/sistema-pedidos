"""Testes de pedidos: estoque atômico, total e fluxo de status."""


def _create_product(client, headers, **overrides):
    payload = {
        "name": "Mouse sem fio",
        "description": "2.4 GHz",
        "price": "99.90",
        "stock": 10,
        "category": "eletrônicos",
        "active": True,
    }
    payload.update(overrides)
    response = client.post("/products", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _stock(client, product_id):
    return client.get(f"/products/{product_id}").json()["stock"]


def test_happy_order_decrements_stock_and_snapshots_price(
    client, auth_headers, other_auth_headers
):
    mouse = _create_product(client, auth_headers)
    keyboard = _create_product(
        client, auth_headers, name="Teclado", price="200.00", stock=2
    )

    # Comprador é outro usuário; itens duplicados são somados (1+1 mouse).
    response = client.post(
        "/orders",
        json={
            "items": [
                {"product_id": mouse["id"], "quantity": 1},
                {"product_id": keyboard["id"], "quantity": 1},
                {"product_id": mouse["id"], "quantity": 1},
            ]
        },
        headers=other_auth_headers,
    )
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["status"] == "pending"
    # 2 x 99.90 + 1 x 200.00
    assert order["total"] == "399.80"
    items = {i["product_id"]: i for i in order["items"]}
    assert items[mouse["id"]]["quantity"] == 2
    assert items[mouse["id"]]["unit_price"] == "99.90"
    assert items[mouse["id"]]["subtotal"] == "199.80"
    assert items[mouse["id"]]["product_name"] == "Mouse sem fio"

    assert _stock(client, mouse["id"]) == 8
    assert _stock(client, keyboard["id"]) == 1

    # Snapshot: mudar o preço depois não muda o pedido já feito.
    client.put(
        f"/products/{mouse['id']}",
        json={
            "name": "Mouse sem fio",
            "description": "2.4 GHz",
            "price": "149.90",
            "stock": 8,
            "category": "eletrônicos",
            "active": True,
        },
        headers=auth_headers,
    )
    again = client.get(
        f"/orders/{order['id']}", headers=other_auth_headers
    ).json()
    assert again["total"] == "399.80"


def test_insufficient_stock_is_atomic(client, auth_headers):
    product = _create_product(client, auth_headers, stock=2)
    other = _create_product(client, auth_headers, name="Cabo USB", stock=5)

    response = client.post(
        "/orders",
        json={
            "items": [
                {"product_id": other["id"], "quantity": 1},
                {"product_id": product["id"], "quantity": 3},
            ]
        },
        headers=auth_headers,
    )
    assert response.status_code == 409
    # Nada baixou, nenhum pedido foi criado.
    assert _stock(client, product["id"]) == 2
    assert _stock(client, other["id"]) == 5
    assert client.get("/orders", headers=auth_headers).json() == []


def test_missing_and_inactive_product(client, auth_headers):
    inactive = _create_product(client, auth_headers, active=False)

    missing = client.post(
        "/orders",
        json={"items": [{"product_id": 9999, "quantity": 1}]},
        headers=auth_headers,
    )
    assert missing.status_code == 404

    blocked = client.post(
        "/orders",
        json={"items": [{"product_id": inactive["id"], "quantity": 1}]},
        headers=auth_headers,
    )
    assert blocked.status_code == 409
    assert _stock(client, inactive["id"]) == 10


def test_order_validation(client, auth_headers):
    product = _create_product(client, auth_headers)
    for items in (
        [],
        [{"product_id": product["id"], "quantity": 0}],
        [{"product_id": product["id"], "quantity": -1}],
    ):
        response = client.post(
            "/orders", json={"items": items}, headers=auth_headers
        )
        assert response.status_code == 422, items
    assert client.post("/orders", json={"items": [
        {"product_id": product["id"], "quantity": 1}
    ]}).status_code == 401


def test_orders_are_isolated_between_users(
    client, auth_headers, other_auth_headers
):
    product = _create_product(client, auth_headers)
    order = client.post(
        "/orders",
        json={"items": [{"product_id": product["id"], "quantity": 1}]},
        headers=auth_headers,
    ).json()

    assert client.get("/orders", headers=other_auth_headers).json() == []
    assert (
        client.get(
            f"/orders/{order['id']}", headers=other_auth_headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/orders/{order['id']}/status",
            json={"status": "paid"},
            headers=other_auth_headers,
        ).status_code
        == 404
    )


def test_status_flow_and_invalid_transitions(client, auth_headers):
    product = _create_product(client, auth_headers, stock=3)
    order = client.post(
        "/orders",
        json={"items": [{"product_id": product["id"], "quantity": 1}]},
        headers=auth_headers,
    ).json()
    url = f"/orders/{order['id']}/status"

    # Não pode pular etapas.
    assert (
        client.patch(url, json={"status": "shipped"}, headers=auth_headers)
        .status_code
        == 409
    )
    assert (
        client.patch(url, json={"status": "delivered"}, headers=auth_headers)
        .status_code
        == 409
    )

    for expected in ("paid", "shipped", "delivered"):
        response = client.patch(
            url, json={"status": expected}, headers=auth_headers
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == expected

    # Entregue é final: não cancela nem volta.
    assert (
        client.post(
            f"/orders/{order['id']}/cancel", headers=auth_headers
        ).status_code
        == 409
    )
    assert _stock(client, product["id"]) == 2


def test_cancel_restores_stock(client, auth_headers):
    product = _create_product(client, auth_headers, stock=4)
    order = client.post(
        "/orders",
        json={"items": [{"product_id": product["id"], "quantity": 3}]},
        headers=auth_headers,
    ).json()
    assert _stock(client, product["id"]) == 1

    # Cancelar também vale depois de pago.
    client.patch(
        f"/orders/{order['id']}/status",
        json={"status": "paid"},
        headers=auth_headers,
    )
    cancelled = client.post(
        f"/orders/{order['id']}/cancel", headers=auth_headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert _stock(client, product["id"]) == 4

    # Cancelado é final.
    assert (
        client.post(
            f"/orders/{order['id']}/cancel", headers=auth_headers
        ).status_code
        == 409
    )
    assert _stock(client, product["id"]) == 4
