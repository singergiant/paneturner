# syntax=docker/dockerfile:1
FROM python:3.12-slim
WORKDIR /app
# MoveNet SinglePose Lightning (int8, version 4) by Google, Apache License 2.0. Downloaded from Google when you build,
# and refused when it is not exactly the file this was tested with.
ADD --checksum=sha256:cd7cc22fa946e5d146a7b98d496853e1923e22828d3972d579973f27f91bb105 --chmod=644 \
    https://tfhub.dev/google/lite-model/movenet/singlepose/lightning/tflite/int8/4?lite-format=tflite /app/movenet.tflite
COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY paneturner ./paneturner
USER 1000
EXPOSE 18097
CMD ["python", "-u", "-m", "paneturner"]
