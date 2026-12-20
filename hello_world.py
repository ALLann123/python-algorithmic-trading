from langchain_groq import ChatGroq
from dotenv import load_dotenv
import os

load_dotenv()

MODEL="openai/gpt-oss-120b"

llm = ChatGroq(
    temperature=0.2,
    groq_api_key=os.getenv("GROQ_API_KEY"),
    model_name=MODEL,
)

result=llm.invoke("Hello")
print(f"AI: {result.content}")