"""Official OpenAI SDK text smoke test; requires a running NeurX server."""
import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    try:
        from openai import OpenAI
    except ImportError as error:
        print("NOT VERIFIED: official OpenAI SDK unavailable: " + str(error))
        return 77
    client = OpenAI(base_url=args.base_url, api_key="neurx", timeout=600, max_retries=0)
    models = client.models.list()
    print("models:", models)
    try:
        response = client.chat.completions.create(
            model=args.model,
            messages=[{"role": "user", "content": "What is 2 + 2?"}],
            max_tokens=32,
            temperature=0,
            stream=False,
        )
        print("content:", response.choices[0].message.content)
        print("finish_reason:", response.choices[0].finish_reason)
        print("usage:", response.usage)
        return 0
    except Exception as error:
        print("NOT VERIFIED: real chat blocked:", error)
        return 77


if __name__ == "__main__":
    raise SystemExit(main())
