FROM python:3.14.11-slim-trixie@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS base
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 PIP_ROOT_USER_ACTION=ignore

FROM base AS wheel
WORKDIR /kit
COPY . .
RUN pip install --require-hashes --only-binary :all: --requirement docker/build.txt \
  && python -m hatchling build --target wheel --directory /wheel

FROM base
LABEL org.opencontainers.image.source=https://github.com/zawstudiodev/zawstudioReelsKit
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright

# The base image names the day of its Debian packages. All others come from the archive of the same day.
RUN sed -i -e '/^URIs:/d' -e 's|^# http://snapshot|URIs: http://snapshot|' /etc/apt/sources.list.d/debian.sources \
  && printf '%s\n' 'Acquire::Check-Valid-Until "false";' 'Acquire::Retries "5";' > /etc/apt/apt.conf.d/99snapshot \
  && apt-get update \
  && apt-get install --yes --no-install-recommends ffmpeg fontconfig tini \
  && rm -rf /var/lib/apt/lists/*

RUN --mount=type=bind,source=docker/requirements.txt,target=/tmp/requirements.txt \
  pip install --require-hashes --only-binary :all: --requirement /tmp/requirements.txt \
  && playwright install --with-deps --only-shell chromium \
  && rm -rf /var/lib/apt/lists/*

RUN --mount=type=bind,from=wheel,source=/wheel,target=/tmp/wheel \
  pip install --no-deps --no-index /tmp/wheel/*.whl \
  && useradd --uid 1000 --no-create-home reels

ENV HOME=/tmp
WORKDIR /films
USER reels
ENTRYPOINT ["tini", "--"]
CMD ["reels", "--help"]
