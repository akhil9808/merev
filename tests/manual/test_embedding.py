from core.memory.embedding_engine import EmbeddingEngine

print("STARTING EMBEDDING TEST")

engine = EmbeddingEngine()

print("ENGINE READY")

vec = engine.embed_text(
    "Nexora semantic memory test"
)

print("TEXT VECTOR SHAPE:")
print(vec.shape)

vec2 = engine.embed_image(
    r"tests/datasets/test_pipeline/passport_scan.jpg"
)

print("IMAGE VECTOR SHAPE:")
print(vec2.shape)

print("ALL TESTS PASSED")