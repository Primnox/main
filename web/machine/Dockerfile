# The machine that makes files for a chat in Primnox Web: one for each chat that asks, on AWS Lambda MicroVMs, gone when it is done.
# What runs here was written by a model (runner.py). README.md says how it is built and what it costs.
FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends util-linux fonts-dejavu-core fonts-liberation fonts-crosextra-carlito fonts-noto-core \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin maker
COPY requirements.txt /opt/machine/
RUN pip install --no-cache-dir -r /opt/machine/requirements.txt
COPY runner.py /opt/machine/
# What the desktop makes documents with (backend/primnox2/sandbox/doc_themes.py), under the name its scripts import.
COPY primnox_docs.py /opt/machine/lib/
# matplotlib looks at every font once and keeps what it found: here, and not each time a machine starts.
ENV MPLCONFIGDIR=/opt/machine/mpl PYTHONDONTWRITEBYTECODE=1
RUN python -c "import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot, pandas, docx, pptx, openpyxl, reportlab.platypus, pypdf" && chmod -R a+rX /opt/machine
EXPOSE 8080
CMD ["python", "/opt/machine/runner.py"]
