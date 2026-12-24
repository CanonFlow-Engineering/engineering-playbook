FROM python:3.14.7-slim@sha256:51dafde81dbdb6ebde285137a295cf18a47ca95234fe388a343719cb97305b3d
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o 65532 -g 65532 /state
COPY forgejo-runner-13.2.2-linux-amd64 /usr/local/bin/forgejo-runner
ADD python-assay.tar /opt
COPY python-assay.source /opt/python-assay.source
COPY wheels/ /opt/wheels/
COPY wheels.sha256 /opt/wheels.sha256
RUN cd /opt && sha256sum --check wheels.sha256 \
    && python -m pip --disable-pip-version-check install --no-index --no-deps --no-cache-dir wheels/*.whl \
    && python -m pip check
ENV HOME=/tmp/forgejo-runner
USER 65532:65532
WORKDIR /state
ENTRYPOINT ["forgejo-runner"]
