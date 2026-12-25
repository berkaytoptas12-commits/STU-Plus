Language data of the Tesseract OCR engine, used offline by techrag/ingest/ocr.py to read scanned pages.
Licence of both: Apache License 2.0, https://www.apache.org/licenses/LICENSE-2.0

eng.traineddata     - the accurate model (tesseract-ocr/tessdata_best, integer version), as distributed in the npm package
                      @tesseract.js-data/eng 1.0.0
engfast.traineddata - the small model (tesseract-ocr/tessdata_fast), as distributed in the Debian/Ubuntu package
                      tesseract-ocr-eng 4.1.0-2 (there: eng.traineddata). It reads every page a second time.
