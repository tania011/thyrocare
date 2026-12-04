from services.thyroid_analyzer import analyze_thyroid


def test_thyroid_analysis():
    values = {
        "TSH": {
            "value": 3.0,
            "reference_range": "0.4-4.0"
        },
        "T3": {
            "value": 5.0,
            "reference_range": "0.8-2.0"
        },
        "T4": {
            "value": 8.0,
            "reference_range": "5.0-12.0"
        }
    }

    result = analyze_thyroid(values)

    assert result["TSH"]["status"] == "Normal"
    assert result["T3"]["status"] == "High"
    assert result["T4"]["status"] == "Normal"