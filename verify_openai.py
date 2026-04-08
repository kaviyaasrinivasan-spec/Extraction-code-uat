import os
try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False

# Hardcoded API Key from your codebase
API_KEY = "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"

def verify_openai():
    if not HAS_OPENAI:
        print("ERROR: 'openai' library is not installed. Run: pip install openai")
        return

    print("--- OpenAI API Verification ---")
    print(f"Using Key: {API_KEY[:10]}...{API_KEY[-10:]}")
    
    client = OpenAI(api_key=API_KEY)
    
    try:
        print("Sending test request to GPT-4o...")
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": "Say 'Connection Successful'"}],
            max_tokens=10
        )
        print(f"SUCCESS! Response: {response.choices[0].message.content.strip()}")
        
    except Exception as e:
        print("\n!!! VERIFICATION FAILED !!!")
        if "insufficient_quota" in str(e):
            print("REASON: Your OpenAI account has exceeded its billing limit or run out of credits (Error 429).")
            print("FIX: Please add credits to your OpenAI dashboard: https://platform.openai.com/account/billing")
        else:
            print(f"REASON: {e}")

if __name__ == "__main__":
    verify_openai()
