from corpus_support import make_pdf


def test_extract_text_reads_a_plain_text_file(client):
    data = "Copy of the work order\n\nDetails of amount spent".encode()

    response = client.post("/extract-text", files={"file": ("application.txt", data, "text/plain")})

    assert response.status_code == 200
    text = response.json()["text"]
    assert "Copy of the work order" in text
    assert "Details of amount spent" in text


def test_extract_text_reads_a_pdf(client):
    data = make_pdf([["Copy of the work order", "Details of amount spent"]])

    response = client.post("/extract-text", files={"file": ("application.pdf", data, "application/pdf")})

    assert response.status_code == 200
    assert "Copy of the work order" in response.json()["text"]
    assert "Details of amount spent" in response.json()["text"]


def test_extract_text_explains_an_unreadable_file(client):
    response = client.post(
        "/extract-text", files={"file": ("scan.pdf", make_pdf([[]]), "application/pdf")}
    )

    assert response.status_code == 422
    assert "even after OCR" in response.json()["detail"]
