import open_clip
import torch
from PIL import Image
from pathlib import Path
from typing import Union, List
import numpy as np
from pixelvault.exceptions import ModelLoadError, EncodingError

class SafeHFTokenizer:
    """Wrapper to fix open_clip.tokenizer.HFTokenizer for transformers 5.x."""
    def __init__(self, hf_tokenizer):
        self.hf_tokenizer = hf_tokenizer
    
    def __call__(self, texts: Union[str, List[str]], context_length: int = None):
        if isinstance(texts, str):
            texts = [texts]
            
        # SigLIP default context length is 64, CLIP is 77
        # We can try to infer, but purely text-based fallback is 64
        max_len = context_length or 64
        
        # Use underlying tokenizer directly
        out = self.hf_tokenizer.tokenizer(
            texts,
            max_length=max_len,
            padding="max_length",
            truncation=True,
            return_tensors="pt"
        )
        return out["input_ids"]



class CLIPEncoder:
    """Singleton CLIP encoder for image and text embedding."""

    def __init__(self, model_name: str, pretrained: str, device: str = "auto"):
        self.device = self._resolve_device(device)
        try:
            self.model, _, self.preprocess = open_clip.create_model_and_transforms(
                model_name, pretrained=pretrained, device=self.device
            )
            tokenizer = open_clip.get_tokenizer(model_name)
            
            # Fix for transformers 5.x / open_clip incompatibility
            if hasattr(tokenizer, "tokenizer"): # It's an HFTokenizer wrapper
                self.tokenizer = SafeHFTokenizer(tokenizer)
            else:
                self.tokenizer = tokenizer
                
            self.model.eval()  # inference mode
            self._embedding_dim = self._get_embedding_dim()
        except Exception as e:
            raise ModelLoadError(f"Failed to load CLIP model: {e}")



    @staticmethod
    def _resolve_device(device: str) -> str:
        if device != "auto":
            return device
        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
        return "cpu"

    def _get_embedding_dim(self) -> int:
        """Determine embedding dimension from model."""
        dummy = torch.zeros(1, 3, 256, 256).to(self.device)
        with torch.no_grad():
            out = self.model.encode_image(dummy)
        return out.shape[1]

    @property
    def embedding_dim(self) -> int:
        return self._embedding_dim

    @torch.no_grad()
    def encode_image(self, image: Image.Image) -> np.ndarray:
        """Encode a single PIL Image into a normalized embedding vector."""
        try:
            tensor = self.preprocess(image).unsqueeze(0).to(self.device)
            embedding = self.model.encode_image(tensor)
            embedding = embedding / embedding.norm(dim=-1, keepdim=True)
            return embedding.cpu().numpy().flatten()
        except Exception as e:
            raise EncodingError(f"Failed to encode image: {e}")

    @torch.no_grad()
    def encode_images_batch(self, images: List[Image.Image]) -> np.ndarray:
        """Encode a batch of PIL Images."""
        if not images:
            return np.array([])
        try:
            tensors = torch.stack([self.preprocess(img) for img in images]).to(self.device)
            embeddings = self.model.encode_image(tensors)
            embeddings = embeddings / embeddings.norm(dim=-1, keepdim=True)
            return embeddings.cpu().numpy()
        except Exception as e:
            raise EncodingError(f"Failed to encode batch: {e}")

    @torch.no_grad()
    def encode_text(self, text: str) -> np.ndarray:
        """Encode a text query into a normalized embedding vector."""
        try:
            tokens = self.tokenizer([text]).to(self.device)
            embedding = self.model.encode_text(tokens)
            embedding = embedding / embedding.norm(dim=-1, keepdim=True)
            return embedding.cpu().numpy().flatten()
        except Exception as e:
            raise EncodingError(f"Failed to encode text: {e}")

    def release_memory(self):
        """Release GPU memory after batch processing."""
        if self.device == "cuda":
            torch.cuda.empty_cache()
        elif self.device == "mps":
            torch.mps.empty_cache()
