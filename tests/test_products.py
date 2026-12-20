"""Testes de produtos: catálogo público e gestão pelo dono."""


def _product_payload(**overrides):
    payload = {
        "name": "Teclado mecânico",
        "description": "Switch azul, ABNT2",
        "price": "249.90",
        "stock": 5,
        "category": "Eletrônicos",
        "active": True,
    }
    payload.update(overrides)
    return payload


def _create(client, headers, **overrides):
    response = client.post(
        "/products", json=_product_payload(**overrides), headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_catalog_is_public_and_searchable(client, auth_headers):
    _create(client, auth_headers)
    _create(
        client,
        auth_headers,
        name="Livro de Python",
        description="Guia prático",
        price="89.00",
        category="livros",
    )
    _create(client, auth_headers, name="Produto oculto", active=False)

    catalog = client.get("/products")  # sem login
    assert catalog.status_code == 200
    names = [p["name"] for p in catalog.json()]
    assert "Teclado mecânico" in names
    assert "Produto oculto" not in names  # inativo fora do catálogo

    found = client.get("/products", params={"q": "teclado"})
    assert [p["name"] for p in found.json()] == ["Teclado mecânico"]

    by_category = client.get(
        "/products", params={"category": "LIVROS"}
    )
    assert [p["name"] for p in by_category.json()] == ["Livro de Python"]

    product = catalog.json()[0]
    assert product["price"] in {"249.90", "89.00"}
    detail = client.get(f"/products/{product['id']}")
    assert detail.status_code == 200


def test_create_product_requires_auth(client):
    assert client.post("/products", json=_product_payload()).status_code == 401


def test_only_owner_can_update_and_delete(
    client, auth_headers, other_auth_headers
):
    product = _create(client, auth_headers)

    # Outro usuário: 404, como se não existisse para ele.
    assert (
        client.put(
            f"/products/{product['id']}",
            json=_product_payload(price="1.00"),
            headers=other_auth_headers,
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/products/{product['id']}", headers=other_auth_headers
        ).status_code
        == 404
    )

    updated = client.put(
        f"/products/{product['id']}",
        json=_product_payload(price="199.90", stock=3),
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["price"] == "199.90"
    assert updated.json()["stock"] == 3

    mine = client.get("/products/mine", headers=auth_headers)
    assert [p["id"] for p in mine.json()] == [product["id"]]
    assert client.get("/products/mine", headers=other_auth_headers).json() == []

    assert (
        client.delete(
            f"/products/{product['id']}", headers=auth_headers
        ).status_code
        == 204
    )
    assert client.get(f"/products/{product['id']}").status_code == 404


def test_product_validation(client, auth_headers):
    for overrides in (
        {"price": "0"},
        {"price": "-10.00"},
        {"price": "10.999"},  # fração de centavo
        {"stock": -1},
        {"name": "x"},
        {"category": "inválida!"},
    ):
        response = client.post(
            "/products",
            json=_product_payload(**overrides),
            headers=auth_headers,
        )
        assert response.status_code == 422, overrides
