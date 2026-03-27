import os
from typing import List, Dict, Optional
import google.generativeai as genai
from app.core.config import settings
from app.services.faiss_db import FaissDB

import requests

class RAGService:
    def __init__(self):
        self.faiss_db = FaissDB(settings.FAISS_DB_PATH, dim=384)
        self.hf_api_key = settings.HUGGINGFACE_API_KEY
        self.embed_url = "https://api-inference.huggingface.co/models/sentence-transformers/all-MiniLM-L6-v2"

    def add_documents(self, documents: List[Dict[str, str]]):
        """Add documents to the vector database"""
        if not documents:
            return
            
        texts = [doc["content"] for doc in documents]
        
        # Embed using HuggingFace API
        try:
            headers = {"Authorization": f"Bearer {self.hf_api_key}"}
            response = requests.post(self.embed_url, headers=headers, json={"inputs": texts})
            response.raise_for_status()
            embeddings = response.json()

        except Exception as e:
            print("Failed to embed documents:", e)
            return

        metadatas = [{
            "source": doc.get("source", "unknown"),
            "scholarship_name": doc.get("scholarship_name", ""),
            "doc_type": doc.get("doc_type", "general")
        } for doc in documents]
        
        self.faiss_db.add(
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas
        )
    
    def query(self, query_text: str, n_results: int = 5) -> List[Dict]:
        """Query the vector database"""
        try:
            headers = {"Authorization": f"Bearer {self.hf_api_key}"}
            response = requests.post(self.embed_url, headers=headers, json={"inputs": [query_text]})
            response.raise_for_status()
            q_emb = response.json()[0]

        except Exception as e:
            print("Failed to embed query:", e)
            return {"documents": [[]], "metadatas": [[]], "distances": [[]]}
            
        return self.faiss_db.query([q_emb], n_results=n_results)
    
    def get_relevant_context(self, query: str, max_docs: int = 5) -> str:
        """Get relevant context from vector DB for a query"""
        results = self.query(query, n_results=max_docs)
        
        if not results or not results.get('documents') or not results['documents'][0]:
            return ""
        
        documents = results['documents'][0]
        metadatas = results.get('metadatas', [[]])[0]
        
        context_parts = []
        for doc, meta in zip(documents, metadatas):
            source = meta.get('source', 'Unknown')
            doc_type = meta.get('doc_type', 'general')
            context_parts.append(f"[Source: {source} ({doc_type})]\n{doc}")
        
        return "\n\n---\n\n".join(context_parts)
    
    def generate_response(self, query: str, context: str, conversation_history: List[Dict] = None) -> str:
        """Generate response using Gemini with RAG context"""
        if not settings.GOOGLE_API_KEY:
            return "Gemini API key not configured. Please set GOOGLE_API_KEY in environment."
        
        history_prompt = ""
        if conversation_history:
            for msg in conversation_history[-5:]:  # Last 5 messages
                role = "User" if msg.get("role") == "user" else "Assistant"
                history_prompt += f"{role}: {msg.get('content', '')}\n"
        
        prompt = f"""You are a helpful scholarship advisor assistant for a college. Use the following context to answer the user's question accurately.

Context from scholarship documents:
{context}

{history_prompt}
User: {query}

Format your response like this (use line breaks for readability, NOT paragraphs):

**Scholarship Name:** [name]
**Description:** [brief description]
**Eligibility Criteria:** [list each criterion on a new line with bullet points]
**Documents Required:** [list each document on a new line with bullet points]
**Application Procedure:** [step by step procedure]
**Amount:** [scholarship amount if available]
**Provider:** [who provides this scholarship]

If information is not available, write "Not specified" for that field."""

        try:
            if not self.hf_api_key:
                return "API key not found."
            
            API_URL = "https://api-inference.huggingface.co/models/mistralai/Mistral-7B-Instruct-v0.2"
            headers = {"Authorization": f"Bearer {self.hf_api_key}"}
            
            # Format prompt for Mistral Instruct
            formatted_prompt = f"<s>[INST] {prompt} [/INST]"
            payload = {
                "inputs": formatted_prompt,
                "parameters": {"max_new_tokens": 500, "temperature": 0.3}
            }
            response = requests.post(API_URL, headers=headers, json=payload)
            response.raise_for_status()
            res_json = response.json()
            generated_text = res_json[0].get("generated_text", "")
            if "[/INST]" in generated_text:
                return generated_text.split("[/INST]")[-1].strip()
            return generated_text
        except Exception as e:
            error_msg = str(e)
            if "image" in error_msg.lower() and "does not support" in error_msg.lower():
                return "I can only process text questions. Please type your question instead of uploading an image."
            return f"Sorry, I encountered an error. Please try again."

rag_service = RAGService()
