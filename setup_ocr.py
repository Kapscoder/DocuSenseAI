"""Install the English Tesseract data used by PyMuPDF in this environment."""
from hashlib import sha256
from pathlib import Path
import sys
from urllib.request import urlopen


if __name__ == "__main__":
    target = Path(sys.prefix) / "tessdata" / "eng.traineddata"
    url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata"
    with urlopen(url, timeout=60) as response:
        data = response.read()
    if sha256(data).hexdigest() != "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2":
        raise RuntimeError("Unexpected OCR model. Nothing installed.")
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)
    print("English OCR ready:", target)
