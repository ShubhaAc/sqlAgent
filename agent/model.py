import os
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model


# Load environment variables from .env file
load_dotenv()

#Select LLM
model = init_chat_model("groq:llama-3.3-70b-versatile")
