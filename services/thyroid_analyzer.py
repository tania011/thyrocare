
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
    t3_status = analysis["T3"]["status"]
    t4_status = analysis["T4"]["status"]
    t4_type = analysis["T4"]["test_name"]

    condition = "Inconclusive Thyroid Pattern"

    overall = (
        "The available thyroid values do not establish "
        "a common combined thyroid pattern. Please consult "
        "a healthcare professional."
    )

    if t4_type == "Free T4":

        if tsh_status == "High" and t4_status == "Low":
            condition = "Possible Hypothyroid Pattern"
            overall = (
                "TSH is high and Free T4 is low. "
                "This may indicate a hypothyroid pattern."
            )

        elif tsh_status == "High" and t4_status == "Normal":
            condition = "Possible Subclinical Hypothyroid Pattern"
            overall = (
                "TSH is high while Free T4 is normal. "
                "This may indicate a subclinical hypothyroid pattern."
            )

        elif tsh_status == "Low" and t4_status == "High":
            condition = "Possible Hyperthyroid Pattern"
            overall = (
                "TSH is low and Free T4 is high. "
                "This may indicate a hyperthyroid pattern."
            )

        elif tsh_status == "Low" and t4_status == "Normal":
            condition = "Possible Subclinical Hyperthyroid Pattern"
            overall = (
                "TSH is low while Free T4 is normal. "
                "This may indicate a subclinical hyperthyroid pattern."
            )

        elif tsh_status == "Normal" and t4_status == "Normal":
            if t3_status == "High":
                condition = "Discordant Thyroid Results"
                overall = (
                    "TSH and Free T4 are normal, but T3 is high. "
                    "This combination needs clinical review."
                )
            elif t3_status == "Low":
                condition = "Discordant Thyroid Results"
                overall = (
                    "TSH and Free T4 are normal, but T3 is low. "
                    "This combination needs clinical review."
                )
            else:
                condition = "No Abnormal Pattern Detected"
                overall = (
                    "TSH, Free T4 and T3 are within their "
                    "respective laboratory reference ranges."
                )

    analysis["condition"] = condition
    analysis["overall"] = overall

    analysis["medical_note"] = (
        "This is an educational, rule-based interpretation "
        "and not a medical diagnosis. Results must be reviewed "
        "by a qualified healthcare professional."
    )

    return analysis
