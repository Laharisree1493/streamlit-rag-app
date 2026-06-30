import os
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import TextLoader, PyPDFLoader, Docx2txtLoader, UnstructuredMarkdownLoader

# PASTE YOUR ACTUAL LIVE OPENAI API KEY INSIDE THESE QUOTES DIRECTLY:
OPENAI_KEY = "sk-proj-YOUR_ACTUAL_API_KEY_HERE"

embeddings = OpenAIEmbeddings(api_key=OPENAI_KEY)

def get_vector_store(user_id):
    persist_dir = f"./chroma_db/user_{user_id}"
    return Chroma(persist_directory=persist_dir, embedding_function=embeddings, collection_name=f"user_{user_id}_collection")

def embed_and_store_document(file_path, user_id):
    _, ext = os.path.splitext(file_path.lower())
    try:
        if ext == ".txt":
            loader = TextLoader(file_path, encoding="utf-8")
        elif ext == ".pdf":
            loader = PyPDFLoader(file_path)
        elif ext == ".docx":
            loader = Docx2txtLoader(file_path)
        elif ext == ".md":
            loader = UnstructuredMarkdownLoader(file_path)
        else:
            return False, f"Extension {ext} is not supported."

        raw_documents = loader.load()
        text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
        split_docs = text_splitter.split_documents(raw_documents)

        vectordb = get_vector_store(user_id)
        vectordb.add_documents(split_docs)
        return True, f"Successfully parsed and stored {len(split_docs)} contextual document chunks!"
    except Exception as e:
        return False, str(e)

def query_vector_store(query, user_id, k=4):
    vectordb = get_vector_store(user_id)
    retriever = vectordb.as_retriever(search_kwargs={"k": k})
    return retriever.invoke(query)