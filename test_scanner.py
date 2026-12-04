from services.report_scanner import extract_values


def test_extract_values():
    sample_report = """
    Patient Thyroid Profile

    TSH: 3.25 uIU/mL
    Total T3: 1.20 ng/mL
    Total T4: 8.50 ug/dL
    """

    result = extract_values(sample_report)

    assert result is not None
    assert len(result) >= 3


def test_extract_tsh():
    sample_report = "TSH: 3.25 uIU/mL"

    result = extract_values(sample_report)

    assert result is not None
    assert len(result) >= 1
