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


def test_extract_text_keeps_only_the_numbered_questions_of_a_filed_application(client):
    # Shaped like a real online RTI application: a header and subject first, then numbered
    # questions, some with sub-parts on lines of their own.
    data = (
        "RTI REQUEST DETAILS Registration No. : TRAOI/R/T/25/00189 Name : A Citizen\n"
        "Subject: Request for Information Regarding Data Privacy\n"
        "1. What data privacy clauses are mandated for telecom operators?\n"
        "2. Please provide the number of complaints received in the past 3 years related to:\n"
        "c. Failure to comply with DND norms.\n"
        "3. Is there coordination with MeitY?\n"
    ).encode()

    response = client.post("/extract-text", files={"file": ("application.txt", data, "text/plain")})

    assert response.json()["text"].splitlines() == [
        "1. What data privacy clauses are mandated for telecom operators?",
        "2. Please provide the number of complaints received in the past 3 years related to: "
        "c. Failure to comply with DND norms.",
        "3. Is there coordination with MeitY?",
    ]


def test_extract_text_explains_an_unreadable_file(client):
    response = client.post(
        "/extract-text", files={"file": ("scan.pdf", make_pdf([[]]), "application/pdf")}
    )

    assert response.status_code == 422
    assert "even after OCR" in response.json()["detail"]
