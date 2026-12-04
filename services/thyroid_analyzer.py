
import re


def get_status(value, reference_range):
    """Compare a value with its laboratory reference range."""

    if value is None or not reference_range:
        return "Range Unavailable"

    try:
        cleaned = reference_range.replace("–", "-").replace("—", "-")

        match = re.search(
            r"(-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)",
            cleaned
        )

        if not match:
            return "Range Unavailable"

        lower = float(match.group(1))
        upper = float(match.group(2))

        if value < lower:
            return "Low"
        elif value > upper:
            return "High"
        return "Normal"

    except (ValueError, TypeError):
        return "Range Unavailable"


def identify_test_type(test, raw_text):
    """Identify whether T3/T4 is Free or Total."""

    text = raw_text.upper()

    if test == "T3":
        if re.search(r"\b(?:FREE\s*T3|FT3)\b", text):
            return "Free T3"
        if re.search(r"\bTOTAL\s*T3\b", text):
            return "Total T3"

    if test == "T4":
        if re.search(r"\b(?:FREE\s*T4|FT4)\b", text):
            return "Free T4"
        if re.search(r"\bTOTAL\s*T4\b", text):
            return "Total T4"

    return "Type Not Confirmed"


def analyze_thyroid(values, raw_text=""):
    """Analyze thyroid readings and identify common thyroid patterns."""

    analysis = {}

    for test in ["TSH", "T3", "T4"]:

        details = values.get(test, {})

        value = details.get("value")
        reference_range = details.get("reference_range", "")
        unit = details.get("unit", "")

        status = get_status(value, reference_range)

        test_name = (
            "TSH"
            if test == "TSH"
            else identify_test_type(test, raw_text)
        )

        if status == "Normal":
            message = (
                f"{test_name} is within the laboratory reference range."
            )
        elif status == "High":
            message = (
                f"{test_name} is above the laboratory reference range."
            )
        elif status == "Low":
            message = (
                f"{test_name} is below the laboratory reference range."
            )
        else:
            message = (
                "A valid value and laboratory reference range "
                "are needed for comparison."
            )

        analysis[test] = {
            "value": value,
            "unit": unit,
            "reference_range": reference_range,
            "status": status,
            "test_name": test_name,
            "message": message
        }

    # Combined thyroid pattern analysis

    tsh_status = analysis["TSH"]["status"]
    t4_status = analysis["T4"]["status"]
    t4_type = analysis["T4"]["test_name"]

    condition = "Inconclusive"

    if t4_type == "Free T4":

        if tsh_status == "High" and t4_status == "Low":
            condition = "Possible Overt Hypothyroidism"
            overall = (
                "Possible Overt Hypothyroidism: TSH is high and "
                "Free T4 is low. This pattern may be associated "
                "with an underactive thyroid. Clinical evaluation "
                "is required."
            )

        elif tsh_status == "High" and t4_status == "Normal":
            condition = "Possible Subclinical Hypothyroidism"
            overall = (
                "Possible Subclinical Hypothyroidism: TSH is high "
                "while Free T4 remains within its reference range. "
                "A healthcare professional should assess this pattern."
            )

        elif tsh_status == "Low" and t4_status == "High":
            condition = "Possible Hyperthyroidism"
            overall = (
                "Possible Hyperthyroidism: TSH is low and Free T4 "
                "is high. This pattern may be associated with an "
                "overactive thyroid. Clinical evaluation is required."
            )

        elif tsh_status == "Low" and t4_status == "Normal":
            condition = "Possible Subclinical Hyperthyroidism"
            overall = (
                "Possible Subclinical Hyperthyroidism: TSH is low "
                "while Free T4 remains within its reference range. "
                "Further clinical assessment is needed."
            )

        elif tsh_status == "Normal" and t4_status == "Normal":
            condition = "No Abnormal Pattern Detected"
            overall = (
                "TSH and Free T4 are within their laboratory "
                "reference ranges. This does not rule out every "
                "thyroid condition."
            )

        else:
            overall = (
                "Inconclusive Thyroid Pattern: The available results "
                "do not match a common interpretation pattern. "
                "A healthcare professional should review the report."
            )

    else:
        overall = (
            "Inconclusive Thyroid Pattern: Free T4 was not confirmed "
            "in the report. Total T4 cannot be treated as equivalent "
            "to Free T4. A reliable combined interpretation cannot "
            "be generated from this information."
        )

    analysis["condition"] = condition
    analysis["overall"] = overall

    analysis["medical_note"] = (
        "This is an educational, rule-based interpretation and not "
        "a medical diagnosis. Results must be reviewed by a "
        "qualified healthcare professional."
    )

    return analysis
