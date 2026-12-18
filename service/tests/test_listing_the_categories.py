from fastapi.testclient import TestClient


def test_the_categories_come_with_their_description_and_cap_expenses_first_and_the_fixed_last(
    api: TestClient,
) -> None:
    answer = api.get("/api/categories")

    assert answer.status_code == 200
    categories = answer.json()["categories"]
    assert categories[0] == {
        "id": 3,
        "name": "Alimentación",
        "kind": "expense",
        "description": "Supermercados y tiendas de comida.",
        "fixed": False,
        "has_asset": False,
        "counts_in_totals": True,
        "cap_cents": 32000,
    }
    assert [(c["name"], c["kind"]) for c in categories] == [
        ("Alimentación", "expense"),
        ("Cuidado personal", "expense"),
        ("Formación", "expense"),
        ("Hogar", "expense"),
        ("Ocio", "expense"),
        ("Ropa", "expense"),
        ("Suscripciones", "expense"),
        ("Transporte", "expense"),
        ("Otros", "expense"),
        ("Piso", "expense"),
        ("Nómina", "income"),
        ("Rentas", "income"),
        ("Otros ingresos", "income"),
    ]
