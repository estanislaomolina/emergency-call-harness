FROM python:3.14-slim AS base
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home student && mkdir -p /app/var && chown student /app/var
COPY emergency ./emergency
COPY dashboard.py .
USER student
EXPOSE 8000 8501
CMD ["python", "-m", "uvicorn", "emergency.api:app", "--host", "0.0.0.0", "--port", "8000"]


FROM python:3.14-slim AS whisper-build
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates cmake g++ git make \
    && git clone --depth 1 --branch b5907 https://github.com/ggml-org/whisper.cpp.git /src \
    && cmake -S /src -B /src/build -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF \
        -DGGML_SSE42=OFF -DGGML_AVX=OFF -DGGML_AVX2=OFF -DGGML_BMI2=OFF \
        -DGGML_FMA=OFF -DGGML_F16C=OFF \
        -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON \
    && cmake --build /src/build --target whisper-cli -j 2

FROM base AS audio
USER root
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=whisper-build /src/build/bin/whisper-cli /usr/local/bin/whisper-cli
ENV ECH_FFMPEG=/usr/bin/ffmpeg ECH_WHISPER_CLI=/usr/local/bin/whisper-cli ECH_WHISPER_MODEL=/models/ggml-base.bin
USER student

FROM base AS app
