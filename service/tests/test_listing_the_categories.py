from fastapi.testclient import TestClient


def test_the_categories_come_with_their_descriptions_expenses_first_and_otros_last(
    api: TestClient,
) -> None:
    answer = api.get("/api/categories")

    assert answer.status_code == 200
    categories = answer.json()["categories"]
    assert categories[0] == {
        "name": "Alimentación",
        "kind": "expense",
        "description": "Supermercados y tiendas de comida.",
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
        ("Nómina", "income"),
        ("Rentas", "income"),
        ("Otros ingresos", "income"),
    ]
