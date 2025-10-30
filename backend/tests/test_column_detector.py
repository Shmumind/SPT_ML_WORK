from backend.ml.column_detector import ColumnDetectionService
def test_import():
    svc = ColumnDetectionService(model_dir="models/column_classifier")
    assert svc is not None
