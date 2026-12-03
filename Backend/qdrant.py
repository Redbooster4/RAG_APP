"""Manual dense retrieval smoke example; importing this module has no side effects."""
from retrieval import retrieve


def search(question: str, k: int = 3):
    return retrieve(question, mode="dense", k=k)


if __name__ == "__main__":
    for i, result in enumerate(search("What are high-risk AI obligations under the EU AI Act?"), 1):
        print(f"\nResult {i} | score={result['score']:.4f}")
        print("Document:", result["document"])
        print("Source:", result["source"])
        print("Content:", result["text"][:300])
