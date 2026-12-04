
import re
import fitz
import pytesseract

from PIL import Image, ImageEnhance, ImageOps
from pytesseract import Output


# Tesseract installation path
pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)


def prepare_image(image):
    """Improve image quality before OCR."""

    image = ImageOps.exif_transpose(image)
    image = image.convert("RGB")

    # Increase size for small printed text
    if image.width < 1600:
        ratio = 1600 / image.width
        image = image.resize(
            (1600, int(image.height * ratio))
        )

    gray = ImageOps.grayscale(image)
    gray = ImageEnhance.Contrast(gray).enhance(2.0)
    gray = ImageEnhance.Sharpness(gray).enhance(2.0)

    return gray


def create_image_variants(image):
    """Create different versions for better OCR."""

    gray = prepare_image(image)

    variants = [gray]

    # Black and white version
    threshold = gray.point(
        lambda pixel: 255 if pixel > 160 else 0
    )
    variants.append(threshold)

    # Sharper version
    sharp = ImageEnhance.Sharpness(gray).enhance(3.0)
    variants.append(sharp)

    return variants


def perform_ocr(image):
    """Run OCR using multiple Tesseract modes."""

    results = []

    for mode in [6, 11, 4]:
        config = f"--oem 3 --psm {mode}"

        try:
            text = pytesseract.image_to_string(
                image,
                config=config
            )

            if text.strip():
                results.append(
                    f"\n--- OCR MODE {mode} ---\n{text}"
                )

        except Exception as error:
            print("OCR mode error:", error)

    return "\n".join(results)


def find_thyroid_table(image):
    """
    Locate the Thyroid Profile heading and crop
    the area below it for focused OCR.
    """

    try:
        data = pytesseract.image_to_data(
            image,
            output_type=Output.DICT,
            config="--oem 3 --psm 11"
        )

        heading_y = None

        for index, word in enumerate(data["text"]):
            cleaned = re.sub(
                r"[^a-zA-Z]",
                "",
                word
            ).lower()

            if cleaned in ["thyroid", "thyroidprofile"]:
                heading_y = data["top"][index]
                break

        if heading_y is None:
            return None

        width, height = image.size

        top = max(0, heading_y - 50)
        bottom = min(
            height,
            heading_y + int(height * 0.35)
        )

        cropped = image.crop(
            (0, top, width, bottom)
        )

        return cropped

    except Exception as error:
        print("Table crop error:", error)
        return None


def read_image(image_path):
    """Read an image report with normal and focused OCR."""

    image = Image.open(image_path)
    image = prepare_image(image)

    all_text = []

    # OCR on complete image using different versions
    for variant_number, variant in enumerate(
        create_image_variants(image),
        start=1
    ):
        text = perform_ocr(variant)

        if text.strip():
            all_text.append(
                f"\n--- IMAGE VERSION {variant_number} ---\n{text}"
            )

    # Focused OCR on thyroid table
    table_crop = find_thyroid_table(image)

    if table_crop is not None:
        for variant_number, variant in enumerate(
            create_image_variants(table_crop),
            start=1
        ):
            text = perform_ocr(variant)

            if text.strip():
                all_text.append(
                    f"\n--- THYROID TABLE CROP {variant_number} ---\n{text}"
                )

    return "\n".join(all_text)


def read_pdf(pdf_path):
    """Read PDF reports using text extraction and OCR."""

    document = fitz.open(pdf_path)
    all_text = []

    for page_number, page in enumerate(document):
        # First try normal PDF text extraction
        page_text = page.get_text("text")

        if page_text.strip():
            all_text.append(
                f"\n--- PDF PAGE {page_number + 1} TEXT ---\n"
                + page_text
            )

        # OCR is also performed to catch table text
        pixmap = page.get_pixmap(
            matrix=fitz.Matrix(2.5, 2.5),
            alpha=False
        )

        image = Image.frombytes(
            "RGB",
            [pixmap.width, pixmap.height],
            pixmap.samples
        )

        image = prepare_image(image)

        for variant_number, variant in enumerate(
            create_image_variants(image),
            start=1
        ):
            text = perform_ocr(variant)

            if text.strip():
                all_text.append(
                    f"\n--- PDF PAGE {page_number + 1} OCR {variant_number} ---\n{text}"
                )

        # Focused thyroid table OCR
        table_crop = find_thyroid_table(image)

        if table_crop is not None:
            text = perform_ocr(table_crop)

            if text.strip():
                all_text.append(
                    f"\n--- PDF THYROID TABLE CROP ---\n{text}"
                )

    document.close()

    return "\n".join(all_text)


def get_numbers(text):
    """Extract decimal or integer numbers from a line."""

    matches = re.findall(
        r"(?<![A-Za-z])\d+(?:\.\d+)?",
        text
    )

    return [float(number) for number in matches]


def extract_values(text):
    """
    Extract TSH, T3 and T4.

    Important:
    A reference range must not be mistaken for
    the patient's actual test result.
    """

    results = {
        "TSH": {
            "value": None,
            "unit": "",
            "reference_range": ""
        },
        "T3": {
            "value": None,
            "unit": "",
            "reference_range": ""
        },
        "T4": {
            "value": None,
            "unit": "",
            "reference_range": ""
        }
    }

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    patterns = {
        "TSH": re.compile(
            r"\bTSH\b|THYROID\s+STIMULATING",
            re.IGNORECASE
        ),
        "T3": re.compile(
            r"\b(?:TOTAL\s*)?T3\b|TRIIODOTHYRONINE",
            re.IGNORECASE
        ),
        "T4": re.compile(
            r"\b(?:TOTAL\s*)?T4\b|THYROXINE",
            re.IGNORECASE
        )
    }

    unit_pattern = re.compile(
        r"(uIU/?mL|µIU/?mL|mIU/?L|"
        r"ng/dL|ng/mL|pg/mL|"
        r"ug/dL|µg/dL|mcg/dL|"
        r"nmol/L|pmol/L)",
        re.IGNORECASE
    )

    for index, line in enumerate(lines):

        for test_name, pattern in patterns.items():

            if not pattern.search(line):
                continue

            # Do not mix T3 and T4 rows
            if test_name == "T3" and re.search(
                r"\bT4\b", line, re.IGNORECASE
            ):
                continue

            if test_name == "T4" and re.search(
                r"\bT3\b", line, re.IGNORECASE
            ):
                continue

            candidate_text = line

            # Sometimes OCR puts the value on the next line
            if index + 1 < len(lines):
                next_line = lines[index + 1]

                contains_another_test = any(
                    other_pattern.search(next_line)
                    for other_name, other_pattern in patterns.items()
                    if other_name != test_name
                )

                if not contains_another_test:
                    candidate_text += " " + next_line

            numbers = get_numbers(candidate_text)

            # Three numbers usually mean:
            # result + lower reference limit + upper limit
            #
            # Two numbers may only be a reference range.
            # We avoid guessing in that situation.
            if len(numbers) >= 3:
                value = numbers[0]

                results[test_name]["value"] = value
                results[test_name]["reference_range"] = (
                    f"{numbers[1]} - {numbers[2]}"
                )

            elif len(numbers) == 1:
                results[test_name]["value"] = numbers[0]

            unit_match = unit_pattern.search(candidate_text)

            if unit_match:
                results[test_name]["unit"] = unit_match.group(0)

    return results


def scan_report(file_path):
    """Main function used by the Flask application."""

    extension = file_path.lower().split(".")[-1]

    if extension == "pdf":
        raw_text = read_pdf(file_path)

    elif extension in ["png", "jpg", "jpeg", "bmp", "tiff"]:
        raw_text = read_image(file_path)

    else:
        raise ValueError(
            "Unsupported file format. Please upload PDF or image."
        )

    values = extract_values(raw_text)

    return {
        "extracted_values": values,
        "raw_text": raw_text
    }
