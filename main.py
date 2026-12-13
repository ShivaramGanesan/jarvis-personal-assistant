
import ollama

MODEL = "qwen2.5:3b"

print("\nJARVIS: Online. How can I help you?")
print("Type 'exit' to quit.\n")

messages = [
    {
        "role": "system",
        "content": (
            "You are JARVIS, a helpful personal voice assistant. "
            "Be conversational, concise and practical."
        )
    }
]

while True:
    user_input = input("You: ").strip()

    if user_input.lower() in ["exit", "quit"]:
        print("JARVIS: Goodbye!")
        break

    if not user_input:
        continue

    messages.append({"role": "user", "content": user_input})

    response = ollama.chat(
        model=MODEL,
        messages=messages
    )

    answer = response["message"]["content"]
    print(f"\nJARVIS: {answer}\n")

    messages.append({"role": "assistant", "content": answer})
