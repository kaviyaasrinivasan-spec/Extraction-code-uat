from engine.extractors.client1_format1 import clean_consignee_with_gpt

def test_chatgpt():
    test_input = "UTCL POONAMALLE Door no 177, AVADI ROAD,KADUVE"
    print(f"Testing ChatGPT with input: '{test_input}'")
    
    try:
        # This will call the actual OpenAI API using the key in client1_format1.py
        result = clean_consignee_with_gpt(test_input)
        
        if result == test_input:
            print("\nRESULT: RAW (Failed or fell back)")
            print("Note: If you saw a 429 error in the console, your OpenAI quota is exceeded.")
        else:
            print(f"\nRESULT: SUCCESS! Cleaned name: '{result}'")
            
    except Exception as e:
        print(f"\nAn error occurred during verification: {e}")

if __name__ == "__main__":
    test_chatgpt()
