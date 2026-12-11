# Runner image for AWS Lambda (container image, arm64 or x86_64).
# Debian rather than the AWS base image: LibreOffice (for Office → PDF
# previews) installs cleanly from apt here and not on Amazon Linux 2023.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SOFFICE_PATH=/usr/bin/soffice

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libreoffice-impress libreoffice-writer libreoffice-calc \
      fonts-dejavu fonts-liberation fonts-noto-core \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /var/task
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt awslambdaric==3.0.0

COPY runner_core.py handler.py ./

# Lambda runs the image read-only except /tmp; every job works under /tmp.
ENTRYPOINT ["python", "-m", "awslambdaric"]
CMD ["handler.lambda_handler"]
