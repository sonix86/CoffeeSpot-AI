"""Run the published multilingual E5 encoder on CPU."""

import hashlib
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


E5_MODEL = "intfloat/multilingual-e5-small"
E5_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
E5_CACHE = Path(__file__).resolve().parents[1] / "data" / ".cache" / f"e5-{E5_REVISION[:8]}"
EMBEDDING_SIZE = 384
MAX_TOKENS = 512
MODEL_FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model.onnx": "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def cached_model_file(cache_dir, upstream_path):
    expected = MODEL_FILES[upstream_path]
    filename = Path(upstream_path).name
    target = cache_dir / filename
    if target.is_file() and sha256(target) == expected:
        return target

    cache_dir.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/{E5_MODEL}/resolve/{E5_REVISION}/{upstream_path}"
    request = Request(url, headers={"User-Agent": "CoffeeSpotAI/0.1 academic model training"})
    with TemporaryDirectory(dir=cache_dir) as download_dir:
        downloaded = Path(download_dir) / filename
        with urlopen(request, timeout=120) as source, downloaded.open("wb") as destination:
            copyfileobj(source, destination, length=1024 * 1024)
        if sha256(downloaded) != expected:
            raise ValueError(f"SHA-256 mismatch for {upstream_path} at revision {E5_REVISION}")
        downloaded.replace(target)
    return target


class E5Encoder:
    """Apply the model card's query prefix, masked mean pooling, and L2 normalization."""

    def __init__(self, cache_dir=E5_CACHE, threads=4):
        tokenizer_path = cached_model_file(cache_dir, "tokenizer.json")
        model_path = cached_model_file(cache_dir, "onnx/model.onnx")
        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self.tokenizer.enable_truncation(max_length=MAX_TOKENS)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self.session = ort.InferenceSession(str(model_path), sess_options=options, providers=["CPUExecutionProvider"])
        self.input_names = {item.name for item in self.session.get_inputs()}

    def encode(self, texts, batch_size=16):
        embeddings = np.empty((len(texts), EMBEDDING_SIZE), dtype=np.float32)
        indices = sorted(range(len(texts)), key=lambda index: len(texts[index]))
        for offset in range(0, len(indices), batch_size):
            batch = indices[offset:offset + batch_size]
            tokens = self.tokenizer.encode_batch([f"query: {texts[index]}" for index in batch])
            attention = np.asarray([token.attention_mask for token in tokens], dtype=np.int64)
            available = {
                "input_ids": np.asarray([token.ids for token in tokens], dtype=np.int64),
                "attention_mask": attention,
                "token_type_ids": np.asarray([token.type_ids for token in tokens], dtype=np.int64),
            }
            hidden, = self.session.run(["last_hidden_state"], {name: available[name] for name in self.input_names})
            mask = attention[..., None].astype(np.float32)
            pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1)
            embeddings[batch] = pooled / np.linalg.norm(pooled, axis=1, keepdims=True)
        return embeddings
