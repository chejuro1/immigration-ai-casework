from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

zip_path = Path("case-management-api.zip")

with ZipFile(zip_path, "w", ZIP_DEFLATED) as archive:

    archive.write("requirements.txt")

    for file in Path("app").rglob("*.py"):
        if "__pycache__" not in file.parts:
            archive.write(file, file.as_posix())

print("Deployment ZIP rebuilt successfully.")


https://immigration-ai-dev-gzrgz.azurewebsites.net/cases/
