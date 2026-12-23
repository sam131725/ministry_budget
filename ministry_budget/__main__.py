"""Terminal chat: python -m ministry_budget"""
import anthropic

from .agents import answer


def main():
    history = []
    print("Ministry Budget. Ask a question (Ctrl-D to quit).")
    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if not question:
            continue
        try:
            reply, trace = answer(question, history)
        except anthropic.AuthenticationError:
            print("Sign-in failed. Run `ant auth login` or set ANTHROPIC_API_KEY.")
            continue
        except TypeError as error:          # no credentials found
            print(error)
            continue
        except Exception as error:          # API errors differ by provider
            print(f"Request failed: {error}")
            continue
        for step in trace:
            print(f"  [{step['step']}] {step['detail']}")
        print(f"\n{reply}")
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": reply}]


if __name__ == "__main__":
    main()
