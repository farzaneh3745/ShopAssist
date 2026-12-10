from src.assistant.llm import write_reply

facts = [
    "OK: order A123 cancelled (simulated).",
    "REJECTED: return window expired. Delivered 42 days ago, limit is 30 days.",
    "TRACK: order B456 shipped on 3 Nov, estimated delivery 12 Nov, not delivered yet.",
]

for fact in facts:
    print("Fact: ", fact)
    print("Reply:", write_reply(fact))
    print()