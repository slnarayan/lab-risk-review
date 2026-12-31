import io

import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(data_dir=tmp_path / "analyses")
    app.config["TESTING"] = True
    return app.test_client()


def test_index_loads(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"Upload lab reports" in r.data


def test_analyze_without_files_redirects_with_message(client):
    r = client.post("/analyze", data={}, follow_redirects=True)
    assert b"Choose at least one PDF" in r.data


def test_non_pdf_is_rejected(client):
    r = client.post("/analyze", data={"reports": (io.BytesIO(b"hello"), "notes.txt")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert b"is not a PDF" in r.data


def test_bad_measurement_number_is_rejected(client):
    r = client.post("/analyze", data={"hba1c": "abc", "reports": (io.BytesIO(b"%PDF-1.4"), "a.pdf")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert b"Check the numbers" in r.data


def test_unknown_analysis_is_404(client):
    assert client.get("/analysis/000000000000").status_code == 404
    assert client.get("/analysis/../../etc").status_code == 404


def test_analysis_page_has_listen_button_with_summary(client, tmp_path):
    from app.rules import evaluate
    from app.store import Store
    store = Store(tmp_path / "analyses")
    result = evaluate({"ldl": {"value": 146, "name": "LDL", "flag": "High"}}, {"sex": "male"})
    aid = store.save({"files": [], "profile": {}, "analytes": [], "result": result})
    page = client.get(f"/analysis/{aid}").data.decode()
    assert 'id="speak"' in page
    assert "speechSynthesis" in page
    assert "Number 1: Heart and stroke risk from cholesterol" in page


def test_delete_analysis(client, tmp_path):
    from app.rules import evaluate
    from app.store import Store
    store = Store(tmp_path / "analyses")
    aid = store.save({"files": [], "profile": {}, "analytes": [], "result": evaluate({}, {})})
    assert client.get(f"/analysis/{aid}").status_code == 200
    client.post(f"/analysis/{aid}/delete")
    assert client.get(f"/analysis/{aid}").status_code == 404
