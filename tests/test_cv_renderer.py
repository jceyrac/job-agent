

def test_the_master_export_creates_its_directory(tmp_path):
    from core.cv_agent import renderer
    target = tmp_path / "fresh" / "pipeline" / "cv_data_master.json"
    renderer._atomic_write(str(target), "{}")
    assert target.read_text() == "{}"
