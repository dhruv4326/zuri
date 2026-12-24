"""Turns text into vectors, so passages can be found by meaning, across English and Hindi.

The model runs here, on the processor: free, and customers' documents are not sent to anyone.
Download it once (135 MB): python -m app.embeddings
"""

import hashlib
import urllib.request
from functools import cache
from pathlib import Path
from threading import Lock

FOLDER = Path(__file__).parents[1] / "models"
SOURCE = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/"
FILES = {
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}
MAX_TOKENS = 512
BATCH = 8

_loading = Lock()


def download() -> None:
    FOLDER.mkdir(exist_ok=True)
    for name, expected in FILES.items():
        file = FOLDER / Path(name).name
        if file.exists() and hashlib.sha256(file.read_bytes()).hexdigest() == expected:
            continue
        with urllib.request.urlopen(SOURCE + name, timeout=60) as response:
            content = response.read()
        if hashlib.sha256(content).hexdigest() != expected:
            raise RuntimeError(f"{name} is not the file we expect")
        file.write_bytes(content)
        print(f"Saved {file}")


@cache
def _model():
    import onnxruntime
    from tokenizers import Padding, Tokenizer, Truncation

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 2  # calls share this processor
    session = onnxruntime.InferenceSession(
        FOLDER / "model_quantized.onnx", options, providers=["CPUExecutionProvider"]
    )
    tokenizer = Tokenizer.from_file(str(FOLDER / "tokenizer.json"))
    tokenizer.truncation = Truncation(MAX_TOKENS)
    tokenizer.padding = Padding(pad_id=1, pad_token="<pad>")
    return session, tokenizer.compile()


def load():
    with _loading:  # two first uses at once must not load it twice
        return _model()


def _embed(texts: list[str]) -> list[list[float]]:
    import numpy as np

    session, tokenizer = load()
    vectors = []
    for start in range(0, len(texts), BATCH):
        encoded = tokenizer.encode_batch(texts[start : start + BATCH])
        ids = np.array([e.ids for e in encoded], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        output = session.run(None, inputs)[0]
        # The average over the real words, scaled to length 1
        average = (output * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
        vectors += (average / np.linalg.norm(average, axis=1, keepdims=True)).tolist()
    return vectors


# The model was trained with these two labels in front of the text.
def embed_passages(texts: list[str]) -> list[list[float]]:
    return _embed([f"passage: {text}" for text in texts])


def embed_question(text: str) -> list[float]:
    return _embed([f"query: {text}"])[0]


if __name__ == "__main__":
    download()
