from core.memory.memory_reasoner import (
    MemoryReasoner
)


print(
    "STARTING MEMORY REASONER TEST"
)

reasoner = MemoryReasoner()

questions = [
    "What travel documents do I have?",
    "Find bank files",
    "Show finance documents",
    "Retrieve passport",
]

for question in questions:

    print()
    print("=" * 50)

    print(
        "QUESTION:"
    )

    print(question)

    response = reasoner.ask(
        question
    )

    print()
    print(
        "RESPONSE:"
    )

    print(response)

    print()
    print(
        "SUMMARY:"
    )

    print(
        reasoner.summarize(
            response
        )
    )   