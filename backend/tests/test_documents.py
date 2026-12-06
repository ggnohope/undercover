from backend import documents


def test_contents_of_each_document(client):
    wording = client.get("/api/documents/policy_wording").json()
    manual = client.get("/api/documents/claims_manual").json()
    assert [section["number"] for section in wording] == [
        str(number) for number in range(1, 13)
    ]
    assert [section["number"] for section in manual] == [
        str(number) for number in range(1, 15)
    ]
    assert wording[2] == {"number": "3", "title": "Trip Delay"}
    assert manual[0] == {"number": "1", "title": "Purpose and scope"}


def test_read_a_section(client):
    response = client.get("/api/documents/claims_manual/sections/7")
    assert response.status_code == 200
    assert response.text.startswith("## 7. Interpretation notes")
    assert "Wild animals" in response.text
    assert "## 8." not in response.text


def test_the_text_before_the_first_section_is_left_out():
    assert all(
        not section["text"].startswith("# ")
        for sections in documents.sections().values()
        for section in sections.values()
    )


def test_unknown_document_or_section(client):
    assert client.get("/api/documents/brochure").status_code == 404
    assert client.get("/api/documents/brochure/sections/1").status_code == 404
    assert client.get("/api/documents/claims_manual/sections/99").status_code == 404


def test_search_finds_the_section(client):
    found = client.get("/api/search", params={"query": "MONKEY"}).json()
    assert found
    assert found[0]["document"] == "claims_manual"
    assert found[0]["number"] == "7"
    assert found[0]["title"] == "Interpretation notes"
    assert "Monkeys" in found[0]["text"]


def test_search_returns_at_most_ten_paragraphs(client):
    assert len(client.get("/api/search", params={"query": "the"}).json()) == 10


def test_search_with_no_match(client):
    assert client.get("/api/search", params={"query": "zeppelin"}).json() == []


def test_a_read_is_recorded_on_the_claim(client):
    response = client.post(
        "/api/claims/CLM-1001/reads",
        json={"document": "claims_manual", "number": "7"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Interpretation notes"
    client.post(
        "/api/claims/CLM-1001/reads", json={"document": "policy_wording", "number": "3"}
    )
    reads = client.get("/api/claims/CLM-1001").json()["sections_read"]
    assert [(read["document"], read["number"], read["title"]) for read in reads] == [
        ("claims_manual", "7", "Interpretation notes"),
        ("policy_wording", "3", "Trip Delay"),
    ]
    assert reads[0]["read_at"]


def test_a_read_of_an_unknown_section_or_claim(client):
    assert (
        client.post(
            "/api/claims/CLM-1001/reads",
            json={"document": "claims_manual", "number": "99"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/claims/CLM-9999/reads",
            json={"document": "claims_manual", "number": "7"},
        ).status_code
        == 404
    )
