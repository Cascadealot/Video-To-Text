"""Vector embedding generation for CTT.

Uses sentence-transformers to generate embeddings for content.
Model is lazy-loaded on first use.
"""

from ctt.db import EMBEDDING_DIMS

_model = None
_model_name = None

DEFAULT_MODEL = "all-MiniLM-L6-v2"  # 384 dims, fast


def get_model(model_name=None):
    """Load the sentence-transformers model (cached after first call)."""
    global _model, _model_name
    model_name = model_name or DEFAULT_MODEL
    if _model is None or _model_name != model_name:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(model_name)
        _model_name = model_name
    return _model


def embed_text(text, model_name=None):
    """Generate an embedding vector for the given text.

    Args:
        text: The text to embed. Truncated internally by the model.
        model_name: Optional model override.

    Returns:
        List of floats with length == EMBEDDING_DIMS.
    """
    model = get_model(model_name)
    vec = model.encode(text)
    return vec.tolist()


def embed_item_text(title, content=None, max_content_tokens=512):
    """Build the text to embed for an item: title + truncated content.

    This is the standard embedding recipe: title provides the topic signal,
    first chunk of content provides detail.
    """
    parts = [title]
    if content:
        # Rough token approximation: split on whitespace, take first N
        words = content.split()[:max_content_tokens]
        parts.append(" ".join(words))
    return embed_text(" ".join(parts))
